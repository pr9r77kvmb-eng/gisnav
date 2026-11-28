import Foundation

/// A toggle group in the layer sheet: every style layer whose metadata has the same `gisnav:group`.
struct LayerGroup: Identifiable, Equatable {
    var name: String
    var layerIDs: [String]
    var id: String { name }
}

/// Rewrites a pack style for local display and reads its layer groups (docs/pack-format.md section 3).
enum StyleResolver {
    static let placeholder = "{PACK}"
    static let defaultGroup = "other"

    /// `file:///.../packs/<id>` with no trailing slash, percent-encoded as MapLibre expects
    /// (its file source percent-decodes file:// URLs before opening them).
    static func packRootString(for directory: URL) -> String {
        var s = directory.standardizedFileURL.absoluteString
        while s.hasSuffix("/") { s.removeLast() }
        return s
    }

    /// Replaces every `{PACK}` with `packRoot`. The style is JSON text and the placeholder only occurs
    /// inside JSON strings, so the replacement is escaped for a JSON string.
    static func resolve(styleJSON: String, packRoot: String) -> String {
        styleJSON.replacingOccurrences(of: placeholder, with: jsonEscape(packRoot))
    }

    static func jsonEscape(_ s: String) -> String {
        s.replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")
    }

    /// Reads styles/<palette>.json of a pack, substitutes {PACK}, writes the result to `outputURL`.
    /// Returns the resolved JSON data.
    @discardableResult
    static func writeResolvedStyle(packDirectory: URL, styleFile: String, to outputURL: URL) throws -> Data {
        let src = try PackPaths.url(of: styleFile, in: packDirectory)
        let text = try String(contentsOf: src, encoding: .utf8)
        let resolved = resolve(styleJSON: text, packRoot: packRootString(for: packDirectory))
        guard let data = resolved.data(using: .utf8) else { throw CocoaError(.fileWriteInapplicableStringEncoding) }
        try FileManager.default.createDirectory(at: outputURL.deletingLastPathComponent(), withIntermediateDirectories: true)
        try data.write(to: outputURL, options: .atomic)
        return data
    }

    /// Groups in order of first appearance in the style (bottom to top). Layers without
    /// `metadata["gisnav:group"]` go to "other".
    static func layerGroups(styleData: Data) throws -> [LayerGroup] {
        guard let root = try JSONSerialization.jsonObject(with: styleData) as? [String: Any],
              let layers = root["layers"] as? [[String: Any]] else {
            throw CocoaError(.propertyListReadCorrupt)
        }
        var order: [String] = []
        var byName: [String: [String]] = [:]
        for layer in layers {
            guard let id = layer["id"] as? String else { continue }
            let meta = layer["metadata"] as? [String: Any]
            let group = (meta?["gisnav:group"] as? String).flatMap { $0.isEmpty ? nil : $0 } ?? defaultGroup
            if byName[group] == nil {
                order.append(group)
                byName[group] = []
            }
            byName[group]?.append(id)
        }
        return order.map { LayerGroup(name: $0, layerIDs: byName[$0] ?? []) }
    }

    /// Layer ids to hide for a set of hidden group names.
    static func hiddenLayerIDs(groups: [LayerGroup], hiddenGroups: Set<String>) -> Set<String> {
        var out = Set<String>()
        for g in groups where hiddenGroups.contains(g.name) {
            out.formUnion(g.layerIDs)
        }
        return out
    }
}

/// Safe mapping from manifest paths (relative, forward slashes) to file URLs inside a pack.
enum PackPaths {
    enum PathError: Error, Equatable, LocalizedError {
        case unsafe(String)
        var errorDescription: String? {
            switch self {
            case .unsafe(let p): return "Unsafe path in manifest: \(p)"
            }
        }
    }

    /// Relative, forward slashes only, no empty / "." / ".." components, no backslashes, not manifest.json.
    static func isSafeRelativePath(_ path: String) -> Bool {
        if path.isEmpty || path.hasPrefix("/") || path.contains("\\") || path.contains("\0") { return false }
        if path.contains(":") { return false }
        let parts = path.split(separator: "/", omittingEmptySubsequences: false)
        for p in parts where p.isEmpty || p == "." || p == ".." { return false }
        return true
    }

    static func url(of path: String, in directory: URL) throws -> URL {
        guard isSafeRelativePath(path) else { throw PathError.unsafe(path) }
        var url = directory
        for part in path.split(separator: "/") {
            url.appendPathComponent(String(part), isDirectory: false)
        }
        return url
    }
}
