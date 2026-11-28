import Foundation

/// What a diff-sync must do (docs/pack-format.md section 5): download changed or new files,
/// reuse unchanged ones from the installed copy, drop files the new manifest no longer lists.
struct SyncPlan: Equatable {
    var download: [PackManifest.FileEntry]
    var reuse: [PackManifest.FileEntry]
    var remove: [String]

    var downloadBytes: Int64 { download.reduce(0) { $0 + $1.sizeBytes } }
    var reuseBytes: Int64 { reuse.reduce(0) { $0 + $1.sizeBytes } }
    var isUpToDate: Bool { download.isEmpty && remove.isEmpty }
}

enum SyncPlanner {
    enum PlanError: Error, Equatable, LocalizedError {
        case unsafePath(String)
        case duplicatePath(String)
        case badHash(String)

        var errorDescription: String? {
            switch self {
            case .unsafePath(let p): return "Unsafe path in manifest: \(p)"
            case .duplicatePath(let p): return "Path listed twice in manifest: \(p)"
            case .badHash(let p): return "Malformed sha256 for \(p)"
            }
        }
    }

    /// - Parameters:
    ///   - remote: files[] of the server manifest.
    ///   - local: files[] of the installed manifest, or nil when the pack is not installed.
    ///   - localFileOK: extra check that a local file is really there (exists, right size). Files that
    ///     fail it are downloaded again even if the manifest hash matches.
    static func plan(remote: [PackManifest.FileEntry],
                     local: [PackManifest.FileEntry]?,
                     localFileOK: (PackManifest.FileEntry) -> Bool = { _ in true }) throws -> SyncPlan {
        var seen = Set<String>()
        for f in remote {
            guard PackPaths.isSafeRelativePath(f.path), f.path != "manifest.json" else { throw PlanError.unsafePath(f.path) }
            guard seen.insert(f.path).inserted else { throw PlanError.duplicatePath(f.path) }
            guard isHexSHA256(f.sha256) else { throw PlanError.badHash(f.path) }
        }
        var localByPath: [String: PackManifest.FileEntry] = [:]
        for f in local ?? [] { localByPath[f.path] = f }

        var download: [PackManifest.FileEntry] = []
        var reuse: [PackManifest.FileEntry] = []
        for f in remote {
            if let l = localByPath[f.path],
               l.sha256.lowercased() == f.sha256.lowercased(),
               l.sizeBytes == f.sizeBytes,
               localFileOK(l) {
                reuse.append(f)
            } else {
                download.append(f)
            }
        }
        let remove = localByPath.keys.filter { !seen.contains($0) }.sorted()
        return SyncPlan(download: download, reuse: reuse, remove: remove)
    }

    static func plan(remote: PackManifest, local: PackManifest?,
                     localFileOK: (PackManifest.FileEntry) -> Bool = { _ in true }) throws -> SyncPlan {
        try plan(remote: remote.files, local: local?.files, localFileOK: localFileOK)
    }

    static func isHexSHA256(_ s: String) -> Bool {
        s.count == 64 && s.unicodeScalars.allSatisfy { c in
            let v = c.value
            return (48...57).contains(v) || (97...102).contains(v) || (65...70).contains(v)
        }
    }
}
