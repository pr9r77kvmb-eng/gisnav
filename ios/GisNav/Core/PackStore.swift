import Foundation

struct InstalledPack: Identifiable, Equatable {
    var manifest: PackManifest
    var directory: URL
    var id: String { manifest.packId }
}

/// Installed packs (Documents/packs/*/manifest.json). UI-facing; all methods run on the main actor.
@MainActor
final class PackStore: ObservableObject {
    @Published private(set) var packs: [InstalledPack] = []
    @Published var lastError: String?
    @Published private(set) var busyMessage: String?

    init() {
        try? FileManager.default.createDirectory(at: PackLocations.packsRoot, withIntermediateDirectories: true)
        PackLocations.cleanUpLeftovers()
        reload()
    }

    func reload() {
        let fm = FileManager.default
        let dirs = (try? fm.contentsOfDirectory(at: PackLocations.packsRoot, includingPropertiesForKeys: [.isDirectoryKey])) ?? []
        var found: [InstalledPack] = []
        for dir in dirs where !dir.lastPathComponent.hasPrefix(".") {
            let m = dir.appendingPathComponent("manifest.json")
            guard let data = try? Data(contentsOf: m), let manifest = try? PackManifest.decode(data) else { continue }
            found.append(InstalledPack(manifest: manifest, directory: dir))
        }
        packs = found.sorted { $0.manifest.region.name < $1.manifest.region.name }
    }

    func installed(id: String) -> InstalledPack? { packs.first { $0.id == id } }

    func importPack(from url: URL) {
        busyMessage = "Importing \(url.lastPathComponent)…"
        lastError = nil
        Task {
            do {
                let root = PackLocations.packsRoot
                _ = try await Task.detached(priority: .userInitiated) {
                    try PackImporter.importPack(from: url, packsRoot: root)
                }.value
            } catch {
                self.lastError = "Import failed: \(error.localizedDescription)"
            }
            self.busyMessage = nil
            self.reload()
        }
    }

    func delete(_ pack: InstalledPack) {
        do {
            try FileManager.default.removeItem(at: pack.directory)
        } catch {
            lastError = "Delete failed: \(error.localizedDescription)"
        }
        reload()
    }
}
