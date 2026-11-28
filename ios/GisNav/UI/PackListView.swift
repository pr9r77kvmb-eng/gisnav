import SwiftUI
import UniformTypeIdentifiers

struct PackListView: View {
    @EnvironmentObject private var store: PackStore
    @EnvironmentObject private var settings: AppSettings
    @EnvironmentObject private var nmea: NMEAService
    @State private var showImporter = false
    @State private var showSync = false
    @State private var showSettings = false
    @State private var pendingDelete: InstalledPack?
    @State private var showDelete = false

    var body: some View {
        List {
            if let msg = store.busyMessage {
                HStack { ProgressView(); Text(msg) }
            }
            if let err = store.lastError {
                Text(err).foregroundColor(.red).font(.footnote)
            }
            if store.packs.isEmpty {
                Section {
                    Text("No packs yet. Import a pack folder or .zip from the Files app, or sync from the laptop.")
                        .foregroundColor(.secondary)
                }
            }
            Section("Installed packs") {
                ForEach(store.packs) { pack in
                    NavigationLink {
                        MapScreen(pack: pack)
                    } label: {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(pack.manifest.region.name).font(.headline)
                            Text("\(pack.id) · v\(pack.manifest.packVersion) · \(ByteFormat.string(pack.manifest.totalBytes))")
                                .font(.caption).foregroundColor(.secondary)
                            Text("\(pack.manifest.layers.count) layers · built \(String(pack.manifest.created.prefix(10)))")
                                .font(.caption2).foregroundColor(.secondary)
                        }
                    }
                    .swipeActions {
                        Button(role: .destructive) {
                            pendingDelete = pack
                            showDelete = true
                        } label: { Label("Delete", systemImage: "trash") }
                    }
                }
            }
            Section {
                Text("Not for navigation. Packs are for planning only.")
                    .font(.footnote).foregroundColor(.secondary)
            }
        }
        .navigationTitle("GisNav packs")
        .toolbar {
            ToolbarItemGroup(placement: .navigationBarTrailing) {
                Button { showImporter = true } label: { Label("Import", systemImage: "square.and.arrow.down") }
                Button { showSync = true } label: { Label("Sync from laptop", systemImage: "arrow.triangle.2.circlepath") }
                Button { showSettings = true } label: { Label("Settings", systemImage: "gearshape") }
            }
        }
        .refreshable { await store.reload() }
        .fileImporter(isPresented: $showImporter, allowedContentTypes: [.folder, .zip]) { result in
            switch result {
            case .success(let url): store.importPack(from: url)
            case .failure(let e): store.lastError = "Import cancelled: \(e.localizedDescription)"
            }
        }
        .sheet(isPresented: $showSync) {
            NavigationStack { SyncView() }
                .environmentObject(store).environmentObject(settings).environmentObject(nmea)
        }
        .sheet(isPresented: $showSettings) {
            NavigationStack { SettingsView() }
                .environmentObject(store).environmentObject(settings).environmentObject(nmea)
        }
        .confirmationDialog("Delete this pack from the iPhone?",
                            isPresented: $showDelete,
                            titleVisibility: .visible, presenting: pendingDelete) { p in
            Button("Delete \(p.manifest.region.name)", role: .destructive) { store.delete(p) }
            Button("Cancel", role: .cancel) {}
        }
    }
}

enum ByteFormat {
    static func string(_ bytes: Int64) -> String {
        ByteCountFormatter.string(fromByteCount: bytes, countStyle: .file)
    }
}
