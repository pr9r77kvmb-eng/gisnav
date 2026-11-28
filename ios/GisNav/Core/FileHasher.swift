import CryptoKit
import Foundation

/// SHA-256 of files and data, lower-case hex, as in manifest.json `sha256` fields.
enum FileHasher {
    static func hex(_ digest: SHA256.Digest) -> String {
        digest.map { String(format: "%02x", $0) }.joined()
    }

    static func sha256Hex(of data: Data) -> String {
        hex(SHA256.hash(data: data))
    }

    /// Streams the file in chunks so multi-GB tile archives do not load into memory.
    static func sha256Hex(of url: URL, chunkSize: Int = 1 << 20) throws -> String {
        let handle = try FileHandle(forReadingFrom: url)
        defer { try? handle.close() }
        var hasher = SHA256()
        while true {
            let chunk: Data = try autoreleasepool {
                try handle.read(upToCount: chunkSize) ?? Data()
            }
            if chunk.isEmpty { break }
            hasher.update(data: chunk)
        }
        return hex(hasher.finalize())
    }

    static func fileSize(_ url: URL) -> Int64? {
        guard let attrs = try? FileManager.default.attributesOfItem(atPath: url.path),
              let n = attrs[.size] as? NSNumber else { return nil }
        return n.int64Value
    }

    enum VerifyError: Error, Equatable, LocalizedError {
        case missing(String)
        case sizeMismatch(path: String, expected: Int64, actual: Int64)
        case hashMismatch(path: String, expected: String, actual: String)

        var errorDescription: String? {
            switch self {
            case .missing(let p): return "Missing file: \(p)"
            case let .sizeMismatch(p, e, a): return "Size mismatch for \(p): expected \(e) bytes, got \(a)"
            case let .hashMismatch(p, e, a): return "SHA-256 mismatch for \(p): expected \(e.prefix(12))…, got \(a.prefix(12))…"
            }
        }
    }

    /// Throws unless the file exists with the expected size and (when `checkHash`) SHA-256.
    static func verify(fileAt url: URL, entry: PackManifest.FileEntry, checkHash: Bool = true) throws {
        guard let size = fileSize(url) else { throw VerifyError.missing(entry.path) }
        guard size == entry.sizeBytes else {
            throw VerifyError.sizeMismatch(path: entry.path, expected: entry.sizeBytes, actual: size)
        }
        if checkHash {
            let actual = try sha256Hex(of: url)
            guard actual == entry.sha256.lowercased() else {
                throw VerifyError.hashMismatch(path: entry.path, expected: entry.sha256, actual: actual)
            }
        }
    }
}
