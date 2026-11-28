import Foundation

struct SyncProgress: Equatable {
    var filesDone: Int
    var filesTotal: Int
    var bytesDone: Int64
    var bytesTotal: Int64
    var currentPath: String?
}

/// Client for the laptop LAN server (docs/pack-format.md section 5): GET /packs, GET /packs/<id>/manifest.json,
/// GET /packs/<id>/<path>. Diff-sync downloads changed files into staging, verifies size and SHA-256,
/// then swaps the pack in. Server trust: see TrustStore.
final class SyncClient: NSObject, URLSessionDelegate {
    enum SyncError: Error, LocalizedError {
        case notHTTPS
        case badURL(String)
        case http(Int, String)
        case untrusted(host: String, port: Int, sha256: String?, summary: String?)
        case manifestHashMismatch
        case packIDMismatch(expected: String, got: String)
        case unsupportedFormat(String)

        var errorDescription: String? {
            switch self {
            case .notHTTPS: return "The server URL must start with https:// (for example https://192.168.1.20:8443)."
            case .badURL(let s): return "Not a valid URL: \(s)"
            case let .http(code, url): return "HTTP \(code) for \(url)"
            case let .untrusted(host, port, _, _): return "The certificate of \(host):\(port) is not trusted."
            case .manifestHashMismatch: return "manifest.json does not match the sha256 in the /packs index."
            case let .packIDMismatch(e, g): return "Expected pack \(e), server sent \(g)."
            case .unsupportedFormat(let v): return "Server format \(v) is not supported by this app."
            }
        }
    }

    let baseURL: URL
    private let trustStore: TrustStore
    private let lock = NSLock()
    private var _lastRejection: SyncError?

    private lazy var session: URLSession = {
        let cfg = URLSessionConfiguration.ephemeral
        cfg.timeoutIntervalForRequest = 30
        cfg.timeoutIntervalForResource = 6 * 3600
        cfg.waitsForConnectivity = false
        cfg.requestCachePolicy = .reloadIgnoringLocalCacheData
        return URLSession(configuration: cfg, delegate: self, delegateQueue: nil)
    }()

    init(baseURLString: String, trustStore: TrustStore = .shared) throws {
        let trimmed = baseURLString.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let url = URL(string: trimmed), let scheme = url.scheme?.lowercased(), url.host != nil else {
            throw SyncError.badURL(trimmed)
        }
        guard scheme == "https" else { throw SyncError.notHTTPS }
        self.baseURL = url
        self.trustStore = trustStore
    }

    func invalidate() { session.invalidateAndCancel() }

    // MARK: TLS

    @objc(URLSession:didReceiveChallenge:completionHandler:)
    func urlSession(_ session: URLSession, didReceive challenge: URLAuthenticationChallenge,
                    completionHandler: @escaping @Sendable (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        let space = challenge.protectionSpace
        guard space.authenticationMethod == NSURLAuthenticationMethodServerTrust, let trust = space.serverTrust else {
            completionHandler(.performDefaultHandling, nil)
            return
        }
        switch trustStore.evaluate(trust: trust, host: space.host, port: space.port) {
        case .systemTrusted:
            completionHandler(.performDefaultHandling, nil)
        case .pinnedCA, .approvedException:
            completionHandler(.useCredential, URLCredential(trust: trust))
        case let .rejected(fp, summary):
            lock.lock()
            _lastRejection = .untrusted(host: space.host, port: space.port, sha256: fp, summary: summary)
            lock.unlock()
            completionHandler(.cancelAuthenticationChallenge, nil)
        }
    }

    /// Turns a cancelled TLS handshake into a SyncError.untrusted with the fingerprint for the approval prompt.
    private func mapError(_ error: Error) -> Error {
        lock.lock()
        let rejection = _lastRejection
        _lastRejection = nil
        lock.unlock()
        if let r = rejection { return r }
        return error
    }

    // MARK: Requests

    private func get(_ url: URL) async throws -> Data {
        do {
            let (data, response) = try await session.data(from: url)
            try check(response, url)
            return data
        } catch {
            throw mapError(error)
        }
    }

    private func check(_ response: URLResponse, _ url: URL) throws {
        if let http = response as? HTTPURLResponse, !(200...299).contains(http.statusCode) {
            throw SyncError.http(http.statusCode, url.absoluteString)
        }
    }

    func packsURL() -> URL { baseURL.appendingPathComponent("packs", isDirectory: false) }

    func fileURL(packID: String, path: String) throws -> URL {
        guard PackID.isValid(packID) else { throw PackValidator.ValidationError.badPackID(packID) }
        var url = baseURL.appendingPathComponent("packs").appendingPathComponent(packID)
        guard PackPaths.isSafeRelativePath(path) else { throw PackPaths.PathError.unsafe(path) }
        for part in path.split(separator: "/") { url.appendPathComponent(String(part)) }
        return url
    }

    func fetchIndex() async throws -> PackIndex {
        try PackIndex.decode(try await get(packsURL()))
    }

    func fetchManifest(entry: PackIndex.Entry) async throws -> (PackManifest, Data) {
        let url: URL
        if !entry.manifestUrl.isEmpty, let u = URL(string: entry.manifestUrl, relativeTo: baseURL)?.absoluteURL,
           u.scheme?.lowercased() == "https" {
            url = u
        } else {
            url = try fileURL(packID: entry.id, path: "manifest.json")
        }
        let data = try await get(url)
        if !entry.manifestSha256.isEmpty, FileHasher.sha256Hex(of: data) != entry.manifestSha256.lowercased() {
            throw SyncError.manifestHashMismatch
        }
        let manifest = try PackManifest.decode(data)
        guard manifest.packId == entry.id else { throw SyncError.packIDMismatch(expected: entry.id, got: manifest.packId) }
        guard manifest.isSupportedFormat else { throw SyncError.unsupportedFormat(manifest.formatVersion) }
        return (manifest, data)
    }

    private func download(_ url: URL, to destination: URL) async throws {
        do {
            let (tmp, response) = try await session.download(from: url)
            try check(response, url)
            let fm = FileManager.default
            try fm.createDirectory(at: destination.deletingLastPathComponent(), withIntermediateDirectories: true)
            if fm.fileExists(atPath: destination.path) { try fm.removeItem(at: destination) }
            try fm.moveItem(at: tmp, to: destination)
        } catch {
            throw mapError(error)
        }
    }

    // MARK: Diff-sync

    /// Syncs one pack. `installed` is the local copy (nil if not installed). `progress` is called on an
    /// arbitrary thread. Returns the new manifest after the swap.
    func sync(entry: PackIndex.Entry, installed: InstalledPack?, packsRoot: URL = PackLocations.packsRoot,
              progress: @escaping (SyncProgress) -> Void) async throws -> PackManifest {
        let (manifest, manifestData) = try await fetchManifest(entry: entry)
        let localDir = installed?.directory
        let plan = try SyncPlanner.plan(remote: manifest, local: installed?.manifest) { localFile in
            guard let dir = localDir, let url = try? PackPaths.url(of: localFile.path, in: dir) else { return false }
            return FileHasher.fileSize(url) == localFile.sizeBytes
        }

        let fm = FileManager.default
        let work = try PackLocations.newStagingDirectory(root: packsRoot)
        defer { try? fm.removeItem(at: work) }
        let staged = work.appendingPathComponent("pack", isDirectory: true)
        try fm.createDirectory(at: staged, withIntermediateDirectories: true)

        // Unchanged files: hard link (no extra space, survives deletion of the old folder), else copy.
        if let dir = localDir {
            for f in plan.reuse {
                let src = try PackPaths.url(of: f.path, in: dir)
                let dst = try PackPaths.url(of: f.path, in: staged)
                try fm.createDirectory(at: dst.deletingLastPathComponent(), withIntermediateDirectories: true)
                do { try fm.linkItem(at: src, to: dst) } catch { try fm.copyItem(at: src, to: dst) }
            }
        }

        var p = SyncProgress(filesDone: 0, filesTotal: plan.download.count, bytesDone: 0,
                             bytesTotal: plan.downloadBytes, currentPath: nil)
        progress(p)
        for f in plan.download {
            try Task.checkCancellation()
            p.currentPath = f.path
            progress(p)
            let dst = try PackPaths.url(of: f.path, in: staged)
            try await download(try fileURL(packID: manifest.packId, path: f.path), to: dst)
            try FileHasher.verify(fileAt: dst, entry: f, checkHash: true)
            p.filesDone += 1
            p.bytesDone += f.sizeBytes
            progress(p)
        }

        try manifestData.write(to: staged.appendingPathComponent("manifest.json"), options: .atomic)
        // Downloaded files were hash-checked above; reused files get a size check here.
        try PackValidator.validate(directory: staged, verifyHashes: false)
        try Task.checkCancellation()
        try PackInstaller.swapIn(staging: staged, packID: manifest.packId, packsRoot: packsRoot)
        return manifest
    }
}
