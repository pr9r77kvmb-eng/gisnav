import Foundation

/// Minimal NMEA 0183 parser: RMC, GGA, GLL, VTG, HDT, HDG with checksum check. Any talker id (GP, GN, II, HE, ...).
/// AIS (!AIVDM / !AIVDO) is recognised and counted but not decoded (Phase 3 scope).
enum NMEASentence: Equatable {
    struct RMC: Equatable {
        var valid: Bool
        var latitude: Double?
        var longitude: Double?
        var speedKnots: Double?
        var courseTrue: Double?
    }

    struct GGA: Equatable {
        var fixQuality: Int
        var latitude: Double?
        var longitude: Double?
        var satellites: Int?
        var hdop: Double?
        var altitudeM: Double?
        var valid: Bool { fixQuality > 0 && latitude != nil && longitude != nil }
    }

    struct VTG: Equatable {
        var courseTrue: Double?
        var speedKnots: Double?
    }

    struct GLL: Equatable {
        var valid: Bool
        var latitude: Double?
        var longitude: Double?
    }

    case rmc(RMC)
    case gga(GGA)
    case gll(GLL)
    case vtg(VTG)
    case hdt(headingTrue: Double)
    /// HDG: magnetic heading; `headingTrue` is set when the variation field is present.
    case hdg(headingMagnetic: Double, headingTrue: Double?)
    case ais
    case other(String)
}

enum NMEAParser {
    /// XOR of the characters between the leading '$' or '!' and '*' must equal the two hex digits after '*'.
    /// Sentences without a checksum are rejected.
    static func checksumOK(_ line: String) -> Bool {
        let bytes = Array(line.utf8)
        guard let first = bytes.first, first == UInt8(ascii: "$") || first == UInt8(ascii: "!"),
              let star = bytes.lastIndex(of: UInt8(ascii: "*")), star >= 1, star + 3 == bytes.count else {
            return false
        }
        var x: UInt8 = 0
        for b in bytes[1..<star] { x ^= b }
        guard let given = UInt8(String(decoding: bytes[(star + 1)...], as: UTF8.self), radix: 16) else { return false }
        return x == given
    }

    /// Parses one line (with or without trailing CR/LF). Returns nil for a bad checksum or malformed line.
    static func parse(_ rawLine: String) -> NMEASentence? {
        let line = rawLine.trimmingCharacters(in: .whitespacesAndNewlines)
        guard checksumOK(line), let star = line.lastIndex(of: "*") else { return nil }
        let body = line[line.index(after: line.startIndex)..<star]
        let f = body.split(separator: ",", omittingEmptySubsequences: false).map(String.init)
        guard let address = f.first, address.count >= 5 else { return nil }
        if line.hasPrefix("!") {
            return address.hasSuffix("VDM") || address.hasSuffix("VDO") ? .ais : .other(address)
        }
        let type = String(address.suffix(3))
        func field(_ i: Int) -> String { i < f.count ? f[i] : "" }
        func num(_ i: Int) -> Double? { Double(field(i)) }

        switch type {
        case "RMC":
            let lat = coordinate(field(3), hemisphere: field(4), degreeDigits: 2)
            let lon = coordinate(field(5), hemisphere: field(6), degreeDigits: 3)
            let mode = field(12)
            let valid = field(2) == "A" && lat != nil && lon != nil && mode != "N"
            return .rmc(.init(valid: valid, latitude: lat, longitude: lon, speedKnots: num(7), courseTrue: num(8)))
        case "GGA":
            return .gga(.init(fixQuality: Int(field(6)) ?? 0,
                              latitude: coordinate(field(2), hemisphere: field(3), degreeDigits: 2),
                              longitude: coordinate(field(4), hemisphere: field(5), degreeDigits: 3),
                              satellites: Int(field(7)), hdop: num(8), altitudeM: num(9)))
        case "GLL":
            let lat = coordinate(field(1), hemisphere: field(2), degreeDigits: 2)
            let lon = coordinate(field(3), hemisphere: field(4), degreeDigits: 3)
            let mode = field(7)
            let valid = field(6) == "A" && lat != nil && lon != nil && mode != "N"
            return .gll(.init(valid: valid, latitude: lat, longitude: lon))
        case "VTG":
            return .vtg(.init(courseTrue: num(1), speedKnots: num(5)))
        case "HDT":
            guard let h = num(1) else { return nil }
            return .hdt(headingTrue: h)
        case "HDG":
            // HDG,<heading mag>,<deviation>,<E/W>,<variation>,<E/W>; true = magnetic + deviation + variation (E positive).
            guard let mag = num(1) else { return nil }
            let dev = num(2).map { field(3) == "W" ? -$0 : $0 } ?? 0
            let trueHeading = num(4).map { v -> Double in
                let t = mag + dev + (field(5) == "W" ? -v : v)
                return (t.truncatingRemainder(dividingBy: 360) + 360).truncatingRemainder(dividingBy: 360)
            }
            return .hdg(headingMagnetic: mag, headingTrue: trueHeading)
        default:
            return .other(type)
        }
    }

    /// "4807.038","N" -> 48.1173 ; "01131.000","E" -> 11.516666 ; S and W are negative.
    static func coordinate(_ value: String, hemisphere: String, degreeDigits: Int) -> Double? {
        guard value.count > degreeDigits + 1 else { return nil }
        let degStr = value.prefix(degreeDigits)
        let minStr = value.dropFirst(degreeDigits)
        guard let deg = Double(degStr), let min = Double(minStr), min >= 0, min < 60 else { return nil }
        var v = deg + min / 60
        switch hemisphere {
        case "N", "E": break
        case "S", "W": v = -v
        default: return nil
        }
        let limit: Double = degreeDigits == 2 ? 90 : 180
        return abs(v) <= limit ? v : nil
    }
}

/// Splits a byte stream (TCP) into lines; keeps a partial line until the next chunk.
struct NMEALineBuffer {
    private var pending = Data()
    private let maxPending = 4096

    mutating func append(_ data: Data) -> [String] {
        pending.append(data)
        var lines: [String] = []
        while let nl = pending.firstIndex(of: 0x0A) {
            let lineData = pending[pending.startIndex..<nl]
            pending = Data(pending[pending.index(after: nl)...])
            let s = String(decoding: lineData, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
            if !s.isEmpty { lines.append(s) }
        }
        if pending.count > maxPending { pending.removeAll() } // garbage without newlines
        return lines
    }
}

/// Latest values from the NMEA stream.
struct NMEAFixState: Equatable {
    var latitude: Double?
    var longitude: Double?
    var positionTime: Date?
    var speedKnots: Double?
    var courseTrue: Double?
    var headingTrue: Double?
    var sentences = 0
    var rejected = 0
    var aisSentences = 0

    mutating func ingest(line: String, at now: Date) {
        guard let s = NMEAParser.parse(line) else {
            rejected += 1
            return
        }
        sentences += 1
        ingest(s, at: now)
    }

    /// Start of the current run of valid fixes with no gap longer than the stale limit (for hysteresis).
    var validSince: Date?

    private mutating func acceptFix(lat: Double, lon: Double, at now: Date) {
        if validSince == nil || !isFresh(at: now) { validSince = now }
        latitude = lat; longitude = lon; positionTime = now
    }

    mutating func ingest(_ s: NMEASentence, at now: Date) {
        switch s {
        case .rmc(let r):
            if r.valid, let lat = r.latitude, let lon = r.longitude {
                acceptFix(lat: lat, lon: lon, at: now)
                speedKnots = r.speedKnots ?? speedKnots
                courseTrue = r.courseTrue ?? courseTrue
            } else {
                validSince = nil // RMC status V breaks the run of valid fixes
            }
        case .gga(let g):
            if g.valid, let lat = g.latitude, let lon = g.longitude {
                acceptFix(lat: lat, lon: lon, at: now)
            } else {
                validSince = nil // GGA quality 0
            }
        case .gll(let g):
            if g.valid, let lat = g.latitude, let lon = g.longitude {
                acceptFix(lat: lat, lon: lon, at: now)
            } else {
                validSince = nil
            }
        case .vtg(let v):
            speedKnots = v.speedKnots ?? speedKnots
            courseTrue = v.courseTrue ?? courseTrue
        case .hdt(let h):
            headingTrue = h
        case let .hdg(_, t):
            if let t { headingTrue = t }
        case .ais:
            aisSentences += 1
        case .other:
            break
        }
    }

    func isFresh(at now: Date, maxAge: TimeInterval = PositionArbiter.staleAfter) -> Bool {
        guard let t = positionTime, latitude != nil, longitude != nil else { return false }
        return now.timeIntervalSince(t) <= maxAge
    }

    func age(at now: Date) -> TimeInterval? { positionTime.map { now.timeIntervalSince($0) } }
}

enum PositionSourceKind: Equatable {
    case phone            // NMEA off
    case nmea             // NMEA fix not older than 5 s
    case phoneFallback    // NMEA on but stale, absent, or not yet valid for 10 s

    var label: String {
        switch self {
        case .phone: return "Position: phone GPS"
        case .nmea: return "Position: NMEA (Wi-Fi)"
        case .phoneFallback: return "Position: phone GPS (NMEA stale or not ready)"
        }
    }
}

/// Source choice per docs/decisions/0010-position-source-priority.md: NMEA over phone GPS; leave NMEA once its fix
/// is older than 5 s; switch (back) to NMEA only after 10 s of continuous valid fixes. Bluetooth GNSS: not yet.
struct PositionArbiter {
    static let staleAfter: TimeInterval = 5
    static let returnAfter: TimeInterval = 10

    private(set) var current: PositionSourceKind = .phone

    mutating func update(nmeaEnabled: Bool, fix: NMEAFixState, now: Date) -> PositionSourceKind {
        guard nmeaEnabled else {
            current = .phone
            return current
        }
        let fresh = fix.isFresh(at: now)
        if current == .nmea {
            if !fresh { current = .phoneFallback }
        } else if fresh, let since = fix.validSince, now.timeIntervalSince(since) >= Self.returnAfter {
            current = .nmea
        } else {
            current = .phoneFallback
        }
        return current
    }
}

/// AIS targets: Phase 3. The app only counts !AIVDM sentences today.
protocol AISTargetSource: AnyObject {
    var aisSentenceCount: Int { get }
}
