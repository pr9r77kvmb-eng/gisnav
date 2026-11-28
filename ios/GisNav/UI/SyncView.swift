import SwiftUI
import UniformTypeIdentifiers

/// Pending trust approval: the server certificate failed system and pinned-CA checks.
struct TrustPrompt: Identifiable, Equatable {
    var host: String
    var port: Int
    var sha256: String
    var summary: String?
    var id: String { "\(host):\(port):\(sha256)" }
}

@MainActor
final class SyncController: ObservableObject {
    @Published var index: PackIndex?
    @Published var status: String?
    @Published var errorText: String?
    @Published var progress: SyncProgress?
    @Published var trustPrompt: TrustPrompt? { didSet { showTrust = trustPrompt != nil } }
    @Published var showTrust = false
    @Published var syncingID: String?

    private var task: Task<Void, Never>?

    private func client(_ settings: AppSettings) throws -> SyncClient {
        try SyncClient(baseURLString: settings.serverURL)
    }

    private func handle(_ error: Error) {
        if let syncError = error as? SyncClient.SyncError,
           case let .untrusted(host, port, shaOrNil, summary) = syncError, let sha = shaOrNil {
            trustPrompt = TrustPrompt(host: host, port: port, sha256: sha, summary: summary)
            errorText = "Certificate not trusted. Compare the fingerprint, then trust it or import the mkcert root CA."
        } else if (error as? URLError)?.code == .cancelled || error is CancellationError {
            errorText = "Cancelled."
        } else {
            errorText = error.localizedDescription
                + "\nIf iOS just asked for Local Network access, tap Allow and try again."
        }
    }

    func loadIndex(settings: AppSettings) {
        errorText = nil
        status = "Contacting \(settings.serverURL)…"
        task = Task {
            do {
                let c = try client(settings)
                defer { c.invalidate() }
                let idx = try await c.fetchIndex()
                index = idx
                status = "\(idx.packs.count) pack(s) on the laptop."
            } catch {
                status = nil
                handle(error)
            }
        }
    }

    func sync(entry: PackIndex.Entry, settings: AppSettings, store: PackStore) {
        errorText = nil
        syncingID = entry.id
        progress = nil
        status = "Syncing \(entry.name)…"
        task = Task {
            do {
                let c = try client(settings)
                defer { c.invalidate() }
                let installed = store.installed(id: entry.id)
                let manifest = try await c.sync(entry: entry, installed: installed) { p in
                    Task { @MainActor in self.progress = p }
                }
                status = "Installed \(manifest.region.name) v\(manifest.packVersion)."
            } catch {
                status = nil
                handle(error)
            }
            syncingID = nil
            store.reload()
        }
    }

    func cancel() { task?.cancel() }

    func approve(_ prompt: TrustPrompt) {
        TrustStore.shared.approve(leafSHA256: prompt.sha256, host: prompt.host, port: prompt.port)
        trustPrompt = nil
        errorText = "Certificate trusted for \(prompt.host):\(prompt.port). Load the list again."
    }
}

struct SyncView: View {
    @EnvironmentObject private var settings: AppSettings
    @EnvironmentObject private var store: PackStore
    @StateObject private var controller = SyncController()
    @State private var showCAImporter = false
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        Form {
            Section(header: Text("Laptop server"),
                    footer: Text("HTTPS only, for example https://192.168.1.20:8443 (the address `python -m gisnav serve` prints). Same Wi-Fi as the laptop.")) {
                TextField("https://<laptop-ip>:8443", text: $settings.serverURL)
                    .keyboardType(.URL)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                Button("Load packs") { controller.loadIndex(settings: settings) }
                    .disabled(controller.syncingID != nil)
            }

            if let s = controller.status { Section { Text(s) } }
            if let e = controller.errorText { Section { Text(e).foregroundColor(.red).font(.footnote) } }

            if let p = controller.progress, controller.syncingID != nil {
                Section("Progress") {
                    ProgressView(value: Double(p.bytesDone), total: Double(max(p.bytesTotal, 1)))
                    Text("\(p.filesDone)/\(p.filesTotal) files · \(ByteFormat.string(p.bytesDone)) of \(ByteFormat.string(p.bytesTotal))")
                        .font(.caption)
                    if let path = p.currentPath { Text(path).font(.caption2).foregroundColor(.secondary) }
                    Button("Cancel", role: .destructive) { controller.cancel() }
                }
            }

            if let idx = controller.index {
                Section("Packs on the laptop") {
                    ForEach(idx.packs) { entry in
                        let local = store.installed(id: entry.id)
                        Button {
                            controller.sync(entry: entry, settings: settings, store: store)
                        } label: {
                            VStack(alignment: .leading, spacing: 2) {
                                Text(entry.name).font(.headline)
                                Text("v\(entry.packVersion) · \(ByteFormat.string(entry.totalBytes))").font(.caption)
                                Text(statusText(entry: entry, local: local)).font(.caption2).foregroundColor(.secondary)
                            }
                        }
                        .disabled(controller.syncingID != nil)
                    }
                }
            }

            Section(header: Text("Certificate trust"),
                    footer: Text("Best: install and fully trust the mkcert root CA profile on the iPhone (see docs/iphone-setup.md); then no prompt appears. Or import rootCA.pem here. Or approve the server certificate's fingerprint once.")) {
                Button("Import mkcert root CA (rootCA.pem)…") { showCAImporter = true }
                ForEach(TrustStore.shared.pinnedCASummaries(), id: \.self) { Text($0).font(.caption) }
            }
        }
        .navigationTitle("Sync from laptop")
        .toolbar { Button("Done") { dismiss() } }
        .fileImporter(isPresented: $showCAImporter, allowedContentTypes: [.x509Certificate, .data, .text]) { result in
            guard case .success(let url) = result else { return }
            let scoped = url.startAccessingSecurityScopedResource()
            defer { if scoped { url.stopAccessingSecurityScopedResource() } }
            do {
                let fps = try TrustStore.shared.importCACertificates(from: Data(contentsOf: url))
                controller.errorText = "Imported \(fps.count) CA certificate(s). Load the list again."
            } catch {
                controller.errorText = "No certificate found in \(url.lastPathComponent)."
            }
        }
        .alert("Trust this server?", isPresented: $controller.showTrust,
               presenting: controller.trustPrompt) { prompt in
            Button("Trust \(prompt.host):\(prompt.port)") { controller.approve(prompt) }
            Button("Cancel", role: .cancel) { controller.trustPrompt = nil }
        } message: { prompt in
            Text("\(prompt.summary ?? "Server certificate")\nSHA-256:\n\(CertificateParsing.colonHex(prompt.sha256))\n\nTrust only if this matches the fingerprint shown on the laptop.")
        }
        .onDisappear { controller.cancel() }
    }

    private func statusText(entry: PackIndex.Entry, local: InstalledPack?) -> String {
        guard let local else { return "Not on this iPhone. Tap to download." }
        if local.manifest.packVersion == entry.packVersion {
            return "Installed v\(local.manifest.packVersion). Tap to check files and repair."
        }
        return "Installed v\(local.manifest.packVersion). Tap to update (only changed files download)."
    }
}
