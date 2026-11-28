import Foundation
import ZIPFoundation

/// Where packs live: Documents/packs/<pack_id>/ (visible in the Files app under "On My iPhone > GisNav").
/// Work folders start with "." so the Files app hides them and the pack list skips them.
enum PackLocations {
    static var documents: URL {
        FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
    }

    static var packsRoot: URL { documents.appendingPathComponent("packs", isDirectory: true) }

    /// Staging lives next to the packs so the final move is a same-volume rename.
    static var stagingRoot: URL { packsRoot.appendingPathComponent(".staging", isDirectory: true) }

    /// Resolved styles ({PACK} replaced) are derived data and go to Caches.
    static var resolvedStyles: URL {
        FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("resolved-styles", isDirectory: true)
    }

    static func newStagingDirectory(root: URL? = nil) throws -> URL {
        let base = root.map { $0.appendingPathComponent(".staging", isDirectory: true) } ?? stagingRoot
        let dir = base.appendingPathComponent(UUID().uuidString, isDirectory: true)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        return dir
    }

    /// Removes leftovers of an interrupted import, sync or swap.
    static func cleanUpLeftovers() {
        let fm = FileManager.default
        try? fm.removeItem(at: stagingRoot)
        guard let items = try? fm.contentsOfDirectory(at: packsRoot, includingPropertiesForKeys: nil) else { return }
        for item in items where item.lastPathComponent.hasPrefix(".old-") {
            try? fm.removeItem(at: item)
        }
    }
}

enum PackValidator {
    enum ValidationError: Error, LocalizedError {
        case noManifest
        case unsupportedFormat(String)
        case notLabelled
        case badPackID(String)
        case missingStyle(String)

        var errorDescription: String? {
            switch self {
            case .noManifest: return "No manifest.json found in the pack."
            case .unsupportedFormat(let v): return "Pack format \(v) is not supported by this app (needs \(PackManifest.supportedFormatPrefix)x)."
            case .notLabelled: return "Pack manifest lacks not_for_navigation: true."
            case .badPackID(let id): return "Invalid pack_id: \(id)"
            case .missingStyle(let s): return "Style not listed in files[]: \(s)"
            }
        }
    }

    /// Checks the manifest and every listed file (size always, SHA-256 when `verifyHashes`).
    @discardableResult
    static func validate(directory: URL, verifyHashes: Bool) throws -> PackManifest {
        let manifestURL = directory.appendingPathComponent("manifest.json")
        guard let data = try? Data(contentsOf: manifestURL) else { throw ValidationError.noManifest }
        let manifest = try PackManifest.decode(data)
        guard manifest.isSupportedFormat else { throw ValidationError.unsupportedFormat(manifest.formatVersion) }
        guard manifest.notForNavigation else { throw ValidationError.notLabelled }
        guard PackID.isValid(manifest.packId) else { throw ValidationError.badPackID(manifest.packId) }
        _ = try SyncPlanner.plan(remote: manifest.files, local: nil) // path safety, duplicates, hash syntax
        let listed = Set(manifest.files.map(\.path))
        for s in manifest.styles where !listed.contains(s.file) {
            throw ValidationError.missingStyle(s.file)
        }
        for f in manifest.files {
            try FileHasher.verify(fileAt: try PackPaths.url(of: f.path, in: directory), entry: f, checkHash: verifyHashes)
        }
        return manifest
    }
}

enum PackInstaller {
    /// Moves a validated staging folder into packs/<id>. The old copy (if any) is renamed aside first
    /// and deleted after the new one is in place; if the second rename fails the old copy is restored.
    @discardableResult
    static func swapIn(staging: URL, packID: String, packsRoot: URL = PackLocations.packsRoot) throws -> URL {
        guard PackID.isValid(packID) else { throw PackValidator.ValidationError.badPackID(packID) }
        let fm = FileManager.default
        try fm.createDirectory(at: packsRoot, withIntermediateDirectories: true)
        let dest = packsRoot.appendingPathComponent(packID, isDirectory: true)
        if fm.fileExists(atPath: dest.path) {
            let old = packsRoot.appendingPathComponent(".old-\(packID)-\(UUID().uuidString)", isDirectory: true)
            try fm.moveItem(at: dest, to: old)
            do {
                try fm.moveItem(at: staging, to: dest)
            } catch {
                try? fm.moveItem(at: old, to: dest)
                throw error
            }
            try? fm.removeItem(at: old)
        } else {
            try fm.moveItem(at: staging, to: dest)
        }
        return dest
    }
}

enum PackImporter {
    enum ImportError: Error, LocalizedError {
        case unsupportedItem(String)
        var errorDescription: String? {
            switch self {
            case .unsupportedItem(let n): return "\(n) is neither a pack folder nor a .zip file."
            }
        }
    }

    /// Imports a pack folder or .zip picked in the Files app (or opened in place from another app).
    /// Copies or unzips to staging, validates every file hash, then swaps the pack in.
    static func importPack(from url: URL, packsRoot: URL = PackLocations.packsRoot) throws -> PackManifest {
        let fm = FileManager.default
        let scoped = url.startAccessingSecurityScopedResource()
        defer { if scoped { url.stopAccessingSecurityScopedResource() } }

        let work = try PackLocations.newStagingDirectory(root: packsRoot)
        defer { try? fm.removeItem(at: work) }
        let content = work.appendingPathComponent("content", isDirectory: true)

        var isDir: ObjCBool = false
        guard fm.fileExists(atPath: url.path, isDirectory: &isDir) else {
            throw CocoaError(.fileNoSuchFile)
        }
        if isDir.boolValue {
            try fm.copyItem(at: url, to: content)
        } else if url.pathExtension.lowercased() == "zip" {
            try fm.createDirectory(at: content, withIntermediateDirectories: true)
            try fm.unzipItem(at: url, to: content)
        } else {
            throw ImportError.unsupportedItem(url.lastPathComponent)
        }

        let packDir = try locatePackRoot(in: content)
        let manifest = try PackValidator.validate(directory: packDir, verifyHashes: true)
        try PackInstaller.swapIn(staging: packDir, packID: manifest.packId, packsRoot: packsRoot)
        return manifest
    }

    /// manifest.json at the top, or inside the single top-level folder (a zipped "south-florida/" folder).
    static func locatePackRoot(in dir: URL) throws -> URL {
        let fm = FileManager.default
        if fm.fileExists(atPath: dir.appendingPathComponent("manifest.json").path) { return dir }
        let children = (try? fm.contentsOfDirectory(at: dir, includingPropertiesForKeys: [.isDirectoryKey]))?
            .filter { !$0.lastPathComponent.hasPrefix(".") && $0.lastPathComponent != "__MACOSX" } ?? []
        if children.count == 1,
           fm.fileExists(atPath: children[0].appendingPathComponent("manifest.json").path) {
            return children[0]
        }
        throw PackValidator.ValidationError.noManifest
    }
}
