import Foundation

/// Offline name search (owner item O2), a port of the web viewer's src/gisnav/viewer/search.js. Reads the pack's
/// search/names.json (docs/pack-format.md section 1) and matches on the device, no network.
///
/// Matching, best first: whole name; name starts with the query; every query word starts a word of the name (any
/// order); the same allowing one typo per word (two in words of 8+ letters). Common abbreviations are expanded
/// (mt, st, ft, pt, ...). Ties: kind (places and peaks before markers), then distance from the map centre.
enum NameSearch {
    static let abbreviations: [String: String] = [
        "mt": "mount", "mtn": "mountain", "st": "saint", "ste": "sainte", "ft": "fort", "pt": "point", "pk": "peak",
        "lk": "lake", "is": "island", "isl": "island", "cr": "creek", "ck": "creek", "r": "river", "chan": "channel",
        "hbr": "harbor", "nwr": "national wildlife refuge", "np": "national park", "nf": "national forest",
        "n": "north", "s": "south", "e": "east", "w": "west", "daybcn": "daybeacon", "lt": "light",
    ]
    static let marineKinds: Set<String> = ["sea", "island", "aid", "wreck", "access"]

    struct Entry {
        let name: String
        let norm: String
        let words: [String]
        let kind: Int
        let kindID: String
        let kindLabel: String
        let lon: Double
        let lat: Double
        /// [W, S, E, N] for lines and areas.
        let bbox: [Double]?
    }

    struct Index {
        let entries: [Entry]
    }

    struct Hit {
        let entry: Entry
        /// 0 whole name, 1 name prefix, 2 every word a prefix, 3 with typos.
        let score: Int
        /// Metres from the centre to the point, or to the nearest point of the bbox.
        let distance: Double
        /// (lat, lon) the distance was measured to.
        let to: (Double, Double)
    }

    // MARK: index

    static func makeIndex(json data: Data) throws -> Index {
        guard let root = try JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            throw CocoaError(.fileReadCorruptFile)
        }
        let kinds = (root["kinds"] as? [[Any]]) ?? []
        let rows = (root["names"] as? [[Any]]) ?? []
        var out: [Entry] = []
        out.reserveCapacity(rows.count)
        for r in rows {
            guard r.count >= 4, let name = r[0] as? String, let kind = (r[1] as? NSNumber)?.intValue,
                  let lon = (r[2] as? NSNumber)?.doubleValue, let lat = (r[3] as? NSNumber)?.doubleValue else { continue }
            let k = kind >= 0 && kind < kinds.count ? kinds[kind] : []
            let norm = normalize(name)
            let bbox = r.count >= 8 ? r[4..<8].compactMap { ($0 as? NSNumber)?.doubleValue } : nil
            out.append(Entry(name: name, norm: norm, words: norm.split(separator: " ").map(String.init), kind: kind,
                             kindID: (k.first as? String) ?? "", kindLabel: (k.count > 1 ? k[1] as? String : nil) ?? "",
                             lon: lon, lat: lat, bbox: bbox?.count == 4 ? bbox : nil))
        }
        return Index(entries: out)
    }

    static func loadIndex(packDirectory: URL) -> Index? {
        let f = packDirectory.appendingPathComponent("search/names.json")
        guard let data = try? Data(contentsOf: f) else { return nil }
        return try? makeIndex(json: data)
    }

    // MARK: matching

    /// Accents stripped, lower case, apostrophes dropped, every other run of non [a-z0-9] -> one space.
    static func normalize(_ s: String) -> String {
        var scalars = String.UnicodeScalarView()
        for u in s.decomposedStringWithCanonicalMapping.unicodeScalars where !(0x300...0x36F).contains(u.value) {
            scalars.append(u)
        }
        var out = ""
        var space = false
        for ch in String(scalars).lowercased().unicodeScalars {
            if ch == "\u{2019}" || ch == "'" || ch == "`" { continue }
            let v = ch.value
            if (0x61...0x7A).contains(v) || (0x30...0x39).contains(v) {
                if space && !out.isEmpty { out.append(" ") }
                space = false
                out.unicodeScalars.append(ch)
            } else {
                space = true
            }
        }
        return out
    }

    /// Edit distance <= max, with adjacent swaps counted as one edit ("rokc" -> "rock").
    static func within(_ a: String, _ b: String, _ max: Int) -> Bool {
        let a = Array(a.utf8), b = Array(b.utf8)
        if abs(a.count - b.count) > max { return false }
        if a.isEmpty { return b.count <= max }
        var pp: [Int]? = nil
        var prev = Array(0...b.count)
        for i in 1...a.count {
            var cur = [Int](repeating: 0, count: b.count + 1)
            cur[0] = i
            var best = i
            if b.count > 0 {
                for j in 1...b.count {
                    cur[j] = Swift.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] == b[j - 1] ? 0 : 1))
                    if let pp = pp, i > 1, j > 1, a[i - 1] == b[j - 2], a[i - 2] == b[j - 1] {
                        cur[j] = Swift.min(cur[j], pp[j - 2] + 1)
                    }
                    if cur[j] < best { best = cur[j] }
                }
            }
            if best > max { return false }
            pp = prev
            prev = cur
        }
        return prev[b.count] <= max
    }

    static func typos(_ w: String) -> Int { w.count >= 8 ? 2 : w.count >= 4 ? 1 : 0 }

    static func score(_ e: Entry, _ q: String, _ qwords: [[String]]) -> Int {
        if e.norm == q { return 0 }
        if e.norm.hasPrefix(q) { return 1 }
        var fuzzy = false
        for alts in qwords {
            if e.words.contains(where: { w in alts.contains { w.hasPrefix($0) } }) { continue }
            let hit = e.words.contains { w in
                alts.contains { a in
                    let t = typos(a)
                    return t > 0 && (within(a, w, t) || within(a, String(w.prefix(a.count)), t))
                }
            }
            if !hit { return -1 }
            fuzzy = true
        }
        return fuzzy ? 3 : 2
    }

    static func query(_ index: Index?, _ text: String, center: (lat: Double, lon: Double)?, limit: Int = 40) -> [Hit] {
        let q = normalize(text)
        guard !q.isEmpty, let index = index else { return [] }
        let qwords: [[String]] = q.split(separator: " ").map { w in
            let w = String(w)
            if let full = abbreviations[w], let first = normalize(full).split(separator: " ").first {
                return [w, String(first)]
            }
            return [w]
        }
        var out: [(Hit, Int)] = []
        for (n, e) in index.entries.enumerated() {
            let s = score(e, q, qwords)
            if s < 0 { continue }
            var to = (e.lat, e.lon)
            if let c = center, let b = e.bbox {
                to = (Swift.min(Swift.max(c.lat, b[1]), b[3]), Swift.min(Swift.max(c.lon, b[0]), b[2]))
            }
            let d = center.map { distanceM($0.lat, $0.lon, to.0, to.1) } ?? 0
            out.append((Hit(entry: e, score: s, distance: d, to: to), n))
        }
        out.sort { x, y in
            let (a, b) = (x.0, y.0)
            if a.score != b.score { return a.score < b.score }
            if a.entry.kind != b.entry.kind { return a.entry.kind < b.entry.kind }
            if a.distance != b.distance { return a.distance < b.distance }
            return x.1 < y.1   // stable, as the JS sort
        }
        return out.prefix(limit).map { $0.0 }
    }

    // MARK: display

    static func distanceM(_ lat1: Double, _ lon1: Double, _ lat2: Double, _ lon2: Double) -> Double {
        let r = Double.pi / 180
        let a = pow(sin((lat2 - lat1) * r / 2), 2) + cos(lat1 * r) * cos(lat2 * r) * pow(sin((lon2 - lon1) * r / 2), 2)
        return 2 * 6371008.8 * asin(Swift.min(1, a.squareRoot()))
    }

    static func bearing(_ lat1: Double, _ lon1: Double, _ lat2: Double, _ lon2: Double) -> String {
        let r = Double.pi / 180
        let y = sin((lon2 - lon1) * r) * cos(lat2 * r)
        let x = cos(lat1 * r) * sin(lat2 * r) - sin(lat1 * r) * cos(lat2 * r) * cos((lon2 - lon1) * r)
        let deg = (atan2(y, x) / r + 360).truncatingRemainder(dividingBy: 360)
        return ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][Int((deg / 45).rounded()) % 8]
    }

    /// "Lake · 3.2 mi NE"; marine kinds in nautical miles.
    static func describe(_ hit: Hit, center: (lat: Double, lon: Double)?) -> String {
        guard let c = center else { return hit.entry.kindLabel }
        let marine = marineKinds.contains(hit.entry.kindID)
        let v = marine ? hit.distance / 1852 : hit.distance / 1609.344
        let dist = v < 0.1 ? "here"
            : "\(v < 10 ? String(format: "%.1f", v) : String(Int(v.rounded()))) \(marine ? "nm" : "mi") "
              + bearing(c.lat, c.lon, hit.to.0, hit.to.1)
        return "\(hit.entry.kindLabel) · \(dist)"
    }

    /// Map zoom for a point result, by kind.
    static func zoomFor(_ kindID: String) -> Double {
        ["place": 12, "peak": 13, "lake": 13, "protected": 11, "trailhead": 14, "campsite": 15, "aid": 15, "wreck": 15,
         "access": 15, "structure": 15, "bridge": 15][kindID] ?? 14
    }
}
