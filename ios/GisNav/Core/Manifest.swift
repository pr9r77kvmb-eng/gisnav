import Foundation

/// manifest.json of a region pack (docs/pack-format.md section 4, schemas/manifest.schema.json).
/// Only the keys the app uses are decoded; unknown keys are ignored so newer packs still load.
struct PackManifest: Codable, Equatable {
    struct Generator: Codable, Equatable {
        var name: String
        var version: String
        var gitCommit: String
    }

    struct Region: Codable, Equatable {
        var id: String
        var name: String
        /// [W, S, E, N] in degrees.
        var bbox: [Double]
    }

    struct Layer: Codable, Equatable {
        var id: String
        var file: String
        var kind: String
        var encoding: String
        var minzoom: Int
        var maxzoom: Int
        var bounds: [Double]
        var sizeBytes: Int64
        var sha256: String
        var sources: [String]
        var description: String?
        var optional: Bool?
    }

    struct Source: Codable, Equatable {
        var id: String
        var name: String?
        var url: String?
        var licence: String?
        var edition: String?
        var editionDate: String?
        var retrieved: String?
    }

    struct Style: Codable, Equatable {
        var id: String
        var file: String
        /// "day" or "night".
        var palette: String
    }

    struct FileEntry: Codable, Equatable, Hashable {
        var path: String
        var sizeBytes: Int64
        var sha256: String
    }

    var formatVersion: String
    var packId: String
    var packVersion: String
    var created: String
    var generator: Generator
    var region: Region
    var layers: [Layer]
    var sources: [Source]
    var styles: [Style]
    var files: [FileEntry]
    var totalBytes: Int64

    /// The app reads formats 0.1.x and 0.2.x (docs/pack-format.md). 0.2.0 only dropped the 0.1.0
    /// `not_for_navigation` key, which the app ignores. A later bump may change the layout.
    static let supportedFormatPrefixes = ["0.1.", "0.2."]

    static var supportedFormatsText: String { supportedFormatPrefixes.map { $0 + "x" }.joined(separator: ", ") }

    var isSupportedFormat: Bool { Self.supportedFormatPrefixes.contains { formatVersion.hasPrefix($0) } }

    func style(palette: String) -> Style? { styles.first { $0.palette == palette } }

    static func decode(_ data: Data) throws -> PackManifest {
        try PackJSON.decoder().decode(PackManifest.self, from: data)
    }
}

/// GET /packs (docs/pack-format.md section 5).
struct PackIndex: Codable, Equatable {
    struct Entry: Codable, Equatable, Identifiable {
        var id: String
        var name: String
        var packVersion: String
        var created: String
        var totalBytes: Int64
        var manifestSha256: String
        var manifestUrl: String
    }

    var formatVersion: String
    var packs: [Entry]

    static func decode(_ data: Data) throws -> PackIndex {
        try PackJSON.decoder().decode(PackIndex.self, from: data)
    }
}

enum PackJSON {
    /// snake_case keys in the files map to camelCase properties (size_bytes -> sizeBytes, manifest_url -> manifestUrl).
    static func decoder() -> JSONDecoder {
        let d = JSONDecoder()
        d.keyDecodingStrategy = .convertFromSnakeCase
        return d
    }
}

/// pack_id pattern from the schema: ^[a-z0-9]+(-[a-z0-9]+)*$ . Used before a pack id becomes a folder name.
enum PackID {
    static func isValid(_ id: String) -> Bool {
        guard !id.isEmpty, !id.hasPrefix("-"), !id.hasSuffix("-"), !id.contains("--") else { return false }
        return id.unicodeScalars.allSatisfy { s in
            let v = s.value
            return (97...122).contains(v) || (48...57).contains(v) || v == 45 // a-z, 0-9, '-'
        }
    }
}
