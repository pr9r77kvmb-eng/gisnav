import Foundation

/// One legend line from layer metadata `gisnav:legend`: a swatch with a label, or a text note (no colour).
struct LegendItem: Equatable, Hashable {
    var label: String
    var color: String?
}

/// A toggle group in the layer sheet: every style layer whose metadata has the same `gisnav:group`.
struct LayerGroup: Identifiable, Equatable {
    var name: String
    var layerIDs: [String]
    /// On in the pack's own style: at least one of its layers is not `"visibility": "none"`.
    var defaultOn: Bool = true
    var legend: [LegendItem] = []
    var id: String { name }
}

/// A layer preset from style metadata `gisnav:presets` (docs/pack-format.md section 3): exactly these groups on.
struct LayerPreset: Identifiable, Equatable {
    var id: String
    var name: String
    var groups: [String]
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
        var byName: [String: LayerGroup] = [:]
        for layer in layers {
            guard let id = layer["id"] as? String else { continue }
            let meta = layer["metadata"] as? [String: Any]
            let group = (meta?["gisnav:group"] as? String).flatMap { $0.isEmpty ? nil : $0 } ?? defaultGroup
            let visible = ((layer["layout"] as? [String: Any])?["visibility"] as? String) != "none"
            if byName[group] == nil {
                order.append(group)
                byName[group] = LayerGroup(name: group, layerIDs: [], defaultOn: false, legend: [])
            }
            byName[group]?.layerIDs.append(id)
            if visible { byName[group]?.defaultOn = true }
            for item in legendItems(meta?["gisnav:legend"]) where !(byName[group]?.legend.contains(item) ?? false) {
                byName[group]?.legend.append(item)
            }
        }
        return order.compactMap { byName[$0] }
    }

    /// `gisnav:legend`: swatches [{"label", "color"}] or one text note.
    static func legendItems(_ value: Any?) -> [LegendItem] {
        if let note = value as? String, !note.isEmpty { return [LegendItem(label: note, color: nil)] }
        guard let items = value as? [[String: Any]] else { return [] }
        return items.compactMap { d in
            guard let label = d["label"] as? String, !label.isEmpty else { return nil }
            return LegendItem(label: label, color: d["color"] as? String)
        }
    }

    /// Presets from the style metadata, in style order; entries without an id or groups are skipped.
    static func presets(styleData: Data) throws -> [LayerPreset] {
        guard let root = try JSONSerialization.jsonObject(with: styleData) as? [String: Any] else {
            throw CocoaError(.propertyListReadCorrupt)
        }
        let list = (root["metadata"] as? [String: Any])?["gisnav:presets"] as? [[String: Any]] ?? []
        return list.compactMap { d in
            guard let id = d["id"] as? String, !id.isEmpty, let groups = d["groups"] as? [String] else { return nil }
            return LayerPreset(id: id, name: (d["name"] as? String) ?? id, groups: groups)
        }
    }

    /// A group is on when the user said so (overrides), else as the pack's style ships it.
    static func isOn(_ group: LayerGroup, overrides: [String: Bool]) -> Bool {
        overrides[group.name] ?? group.defaultOn
    }

    /// Layer ids of groups that are off.
    static func hiddenLayerIDs(groups: [LayerGroup], overrides: [String: Bool]) -> Set<String> {
        var out = Set<String>()
        for g in groups where !isOn(g, overrides: overrides) { out.formUnion(g.layerIDs) }
        return out
    }

    /// Layer ids to force visible: groups the style ships entirely hidden (slope, imagery) that are turned on.
    /// A group the style ships on keeps its own per-layer visibility.
    static func shownLayerIDs(groups: [LayerGroup], overrides: [String: Bool]) -> Set<String> {
        var out = Set<String>()
        for g in groups where !g.defaultOn && isOn(g, overrides: overrides) { out.formUnion(g.layerIDs) }
        return out
    }

    /// Overrides that apply a preset: exactly its groups on, every other group off.
    static func overrides(for preset: LayerPreset, groups: [LayerGroup]) -> [String: Bool] {
        var out: [String: Bool] = [:]
        for g in groups { out[g.name] = preset.groups.contains(g.name) }
        return out
    }

    /// "#rrggbb" -> components 0...1, nil for anything else.
    static func rgb(_ hex: String) -> (Double, Double, Double)? {
        let h = hex.hasPrefix("#") ? String(hex.dropFirst()) : hex
        guard h.count == 6, let v = UInt32(h, radix: 16) else { return nil }
        return (Double((v >> 16) & 0xff) / 255, Double((v >> 8) & 0xff) / 255, Double(v & 0xff) / 255)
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
