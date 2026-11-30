import Foundation

/// Tap-to-inspect (owner item O3), a port of the web viewer's tap popup and src/gisnav/viewer/padus.js.
enum Inspect {
    /// One feature in the inspect sheet: PAD-US areas lead with a plain-language summary.
    struct Item: Identifiable {
        let id: Int
        let title: String
        let layerID: String
        let summary: [(String, String)]
        let rows: [(String, String)]
    }

    /// style layer id -> source-layer, for the layers the inspect sheet may list (not background, not raster).
    static func sourceLayers(styleData: Data) -> [String: String] {
        guard let root = try? JSONSerialization.jsonObject(with: styleData) as? [String: Any],
              let layers = root["layers"] as? [[String: Any]] else { return [:] }
        var out: [String: String] = [:]
        for l in layers {
            guard let id = l["id"] as? String, let type = l["type"] as? String,
                  !["background", "raster", "hillshade"].contains(type) else { continue }
            out[id] = (l["source-layer"] as? String) ?? (l["source"] as? String) ?? ""
        }
        return out
    }

    /// Features found under a tap, as (style layer id, attributes), in query order -> sheet items: duplicates dropped,
    /// PAD-US summaries first, at most `limit` entries (as the web popup).
    static func items(_ found: [(layerID: String, attributes: [String: Any])], sourceLayers: [String: String],
                      limit: Int = 12) -> [Item] {
        var seen = Set<String>()
        var head: [Item] = []
        var tail: [Item] = []
        for (layerID, attrs) in found {
            let sl = sourceLayers[layerID] ?? ""
            let rows = attrs.keys.sorted().map { ($0, text(attrs[$0])) }
            let key = sl + "|" + rows.map { "\($0.0)=\($0.1)" }.joined(separator: "|")
            if seen.contains(key) { continue }
            seen.insert(key)
            if let sum = padusSummary(sourceLayer: sl, attrs) {
                let name = text(attrs["name"])
                head.append(Item(id: 0, title: name.isEmpty ? "Protected area" : name, layerID: layerID, summary: sum,
                                 rows: []))
            }
            tail.append(Item(id: 0, title: sl.isEmpty ? layerID : sl, layerID: layerID, summary: [], rows: rows))
            if head.count + tail.count >= limit { break }
        }
        return (head + tail).enumerated().map { n, i in
            Item(id: n, title: i.title, layerID: i.layerID, summary: i.summary, rows: i.rows)
        }
    }

    static func text(_ v: Any?) -> String {
        switch v {
        case nil: return ""
        case let s as String: return s
        case let n as NSNumber:
            if CFGetTypeID(n) == CFBooleanGetTypeID() { return n.boolValue ? "true" : "false" }
            let d = n.doubleValue
            return d == d.rounded() && abs(d) < 1e15 ? String(Int64(d)) : String(d)
        default: return "\(v!)"
        }
    }

    // MARK: PAD-US (codes from the PAD-US data dictionary, USGS GAP; a code not listed is shown as it is)

    static let agency: [String: String] = [
        "NPS": "National Park Service", "USFS": "Forest Service", "BLM": "Bureau of Land Management",
        "FWS": "Fish and Wildlife Service", "USBR": "Bureau of Reclamation", "DOD": "Department of Defense",
        "NRCS": "Natural Resources Conservation Service", "NOAA": "NOAA", "BOEM": "Bureau of Ocean Energy Management",
        "USACE": "Army Corps of Engineers", "TVA": "Tennessee Valley Authority", "DOE": "Department of Energy",
        "ARS": "Agricultural Research Service", "OTHF": "Other federal",
        "SDOL": "State land department", "SFW": "State fish and wildlife", "SPR": "State parks and recreation",
        "SDC": "State conservation department", "SDNR": "State natural resources department", "SLB": "State land board",
        "OTHS": "Other state", "CNTY": "County", "CITY": "City", "RWD": "Regional water district", "REG": "Regional agency",
        "UNKL": "Other local government", "NGO": "Non-profit", "PVT": "Private", "TRIB": "Tribal", "JNT": "Joint",
        "UNK": "Unknown", "DESG": "Designation only (ownership not given)",
    ]
    static let ownType: [String: String] = [
        "FED": "federal", "STAT": "state", "LOC": "local", "DIST": "district", "JNT": "joint", "NGO": "non-profit",
        "PVT": "private", "TRIB": "tribal", "UNK": "unknown", "DESG": "designation",
    ]
    static let access: [String: String] = [
        "OA": "Open to the public", "RA": "Restricted access (permit, season or hours)", "XA": "Closed to the public",
        "UK": "Access unknown",
    ]
    static let designation: [String: String] = [
        "NP": "National Park", "NM": "National Monument", "NF": "National Forest", "NG": "National Grassland",
        "NWR": "National Wildlife Refuge", "NRA": "National Recreation Area", "WA": "Wilderness Area",
        "WSA": "Wilderness Study Area", "MPA": "Marine Protected Area", "SP": "State Park", "SREC": "State Recreation Area",
        "SCA": "State Conservation Area", "LP": "Local Park", "LREC": "Local Recreation Area",
        "LCA": "Local Conservation Area", "REA": "Research or Educational Area", "HCA": "Historic or Cultural Area",
        "ACC": "Access Area", "FOTH": "Other federal designation", "SOTH": "Other state designation",
        "LOTH": "Other local designation",
    ]

    static func who(_ code: String, _ type: String?) -> String {
        let name = agency[code] ?? code
        if let t = type.flatMap({ ownType[$0] }), !name.isEmpty, !name.lowercased().contains(t) { return "\(name) (\(t))" }
        return name
    }

    /// [(label, value)] for a feature of source-layer "protected", or nil for anything else.
    static func padusSummary(sourceLayer: String, _ p: [String: Any]) -> [(String, String)]? {
        guard sourceLayer == "protected" else { return nil }
        func s(_ k: String) -> String? { let v = text(p[k]); return v.isEmpty ? nil : v }
        var rows: [(String, String)] = []
        if let d = s("designation") { rows.append(("Type", designation[d] ?? d)) }
        if let o = s("owner") { rows.append(("Owner", who(o, s("own_type")))) }
        if let m = s("manager") { rows.append(("Manager", who(m, s("mang_type")))) }
        if let a = s("access") { rows.append(("Access", access[a] ?? a)) }
        if s("feat_class") == "easement" {
            rows.append(("Note", "Conservation easement: usually private land, no public access implied"))
        }
        return rows
    }
}
