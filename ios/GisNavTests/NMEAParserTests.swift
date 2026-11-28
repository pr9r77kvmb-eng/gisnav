import XCTest
@testable import GisNav

/// Classic RMC/GGA/VTG vectors are the widely published NMEA examples (checksums 6A, 47, 48);
/// the others were checksummed with a small Python XOR script (scratch, not shipped).
final class NMEAParserTests: XCTestCase {
    let rmc = "$GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W*6A"
    let gga = "$GPGGA,123519,4807.038,N,01131.000,E,1,08,0.9,545.4,M,46.9,M,,*47"
    let vtg = "$GPVTG,054.7,T,034.4,M,005.5,N,010.2,K*48"
    let hdt = "$HEHDT,274.07,T*19"
    let rmcMiami = "$GNRMC,201530.00,A,2534.5100,N,08012.3400,W,5.2,180.0,281126,,,A*5F"
    let rmcVoid = "$GPRMC,201530.00,V,,,,,,,281126,,,N*76"
    let ggaNoFix = "$GPGGA,201530.00,4434.1234,N,11035.5678,W,0,00,,,M,,M,,*6D"
    let ais = "!AIVDM,1,1,,A,13aEOK?P00PD2wVMdLDRhgvL289?,0*26"

    func testChecksum() {
        for s in [rmc, gga, vtg, hdt, rmcMiami, rmcVoid, ggaNoFix, ais] { XCTAssertTrue(NMEAParser.checksumOK(s), s) }
        XCTAssertFalse(NMEAParser.checksumOK("$GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W*6B"))
        XCTAssertFalse(NMEAParser.checksumOK("$GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W"))
        XCTAssertFalse(NMEAParser.checksumOK("GPRMC,123519*6A"))
        XCTAssertTrue(NMEAParser.checksumOK(rmc.replacingOccurrences(of: "*6A", with: "*6a")), "lower-case hex accepted")
        XCTAssertNil(NMEAParser.parse("$GPGGA,123519,4807.038,N,01131.000,E,1,08,0.9,545.4,M,46.9,M,,*48"))
    }

    func testRMC() throws {
        guard case .rmc(let r)? = NMEAParser.parse(rmc + "\r\n") else { return XCTFail("not RMC") }
        XCTAssertTrue(r.valid)
        XCTAssertEqual(try XCTUnwrap(r.latitude), 48.1173, accuracy: 1e-9)
        XCTAssertEqual(try XCTUnwrap(r.longitude), 11.0 + 31.0 / 60.0, accuracy: 1e-9)
        XCTAssertEqual(r.speedKnots, 22.4)
        XCTAssertEqual(r.courseTrue, 84.4)
    }

    func testRMCWestAndInvalid() throws {
        guard case .rmc(let r)? = NMEAParser.parse(rmcMiami) else { return XCTFail("not RMC") }
        XCTAssertTrue(r.valid)
        XCTAssertEqual(try XCTUnwrap(r.latitude), 25.0 + 34.51 / 60.0, accuracy: 1e-9)
        XCTAssertEqual(try XCTUnwrap(r.longitude), -(80.0 + 12.34 / 60.0), accuracy: 1e-9)
        guard case .rmc(let v)? = NMEAParser.parse(rmcVoid) else { return XCTFail("not RMC") }
        XCTAssertFalse(v.valid)
    }

    func testGGAVTGHDT() throws {
        guard case .gga(let g)? = NMEAParser.parse(gga) else { return XCTFail("not GGA") }
        XCTAssertTrue(g.valid)
        XCTAssertEqual(g.fixQuality, 1)
        XCTAssertEqual(g.satellites, 8)
        XCTAssertEqual(g.hdop, 0.9)
        XCTAssertEqual(g.altitudeM, 545.4)
        guard case .gga(let n)? = NMEAParser.parse(ggaNoFix) else { return XCTFail("not GGA") }
        XCTAssertFalse(n.valid)
        XCTAssertEqual(NMEAParser.parse(vtg), .vtg(.init(courseTrue: 54.7, speedKnots: 5.5)))
        XCTAssertEqual(NMEAParser.parse(hdt), .hdt(headingTrue: 274.07))
        XCTAssertEqual(NMEAParser.parse(ais), .ais)
    }

    func testCoordinateEdgeCases() {
        XCTAssertNil(NMEAParser.coordinate("", hemisphere: "N", degreeDigits: 2))
        XCTAssertNil(NMEAParser.coordinate("4807.038", hemisphere: "X", degreeDigits: 2))
        XCTAssertNil(NMEAParser.coordinate("4875.000", hemisphere: "N", degreeDigits: 2), "minutes >= 60")
        XCTAssertNil(NMEAParser.coordinate("9500.000", hemisphere: "N", degreeDigits: 2), "beyond 90")
    }

    func testLineBufferSplitsChunks() {
        var b = NMEALineBuffer()
        let all = Data((rmc + "\r\n" + gga + "\r\n" + vtg).utf8)
        let cut = 30
        XCTAssertEqual(b.append(all.prefix(cut)), [])
        XCTAssertEqual(b.append(all.dropFirst(cut)), [rmc, gga])
        XCTAssertEqual(b.append(Data("\r\n".utf8)), [vtg])
    }

    func testGLLAndHDG() throws {
        guard case .gll(let g)? = NMEAParser.parse("$GPGLL,4916.45,N,12311.12,W,225444,A,A*5C") else { return XCTFail("not GLL") }
        XCTAssertTrue(g.valid)
        XCTAssertEqual(try XCTUnwrap(g.latitude), 49.0 + 16.45 / 60.0, accuracy: 1e-9)
        XCTAssertEqual(try XCTUnwrap(g.longitude), -(123.0 + 11.12 / 60.0), accuracy: 1e-9)
        guard case .gll(let v)? = NMEAParser.parse("$GPGLL,4916.45,N,12311.12,W,225444,V,N*44") else { return XCTFail("not GLL") }
        XCTAssertFalse(v.valid)

        // HDG 101.1 magnetic, variation 7.1 W -> 94.0 true.
        guard case let .hdg(mag, tru)? = NMEAParser.parse("$HCHDG,101.1,,,7.1,W*3C") else { return XCTFail("not HDG") }
        XCTAssertEqual(mag, 101.1)
        XCTAssertEqual(try XCTUnwrap(tru), 94.0, accuracy: 1e-9)
        // Published example: 98.3 magnetic, deviation 0.0 E, variation 12.6 W -> 85.7 true.
        guard case let .hdg(_, t2)? = NMEAParser.parse("$HCHDG,98.3,0.0,E,12.6,W*57") else { return XCTFail("not HDG") }
        XCTAssertEqual(try XCTUnwrap(t2), 85.7, accuracy: 1e-9)
    }

    func testFixState() {
        var s = NMEAFixState()
        let t0 = Date(timeIntervalSince1970: 1_000_000)
        s.ingest(line: rmcVoid, at: t0)
        XCTAssertNil(s.latitude, "void RMC must not set a position")
        s.ingest(line: rmc, at: t0)
        s.ingest(line: hdt, at: t0)
        s.ingest(line: ais, at: t0)
        s.ingest(line: "$GPRMC,bad*01", at: t0) // XOR of "GPRMC,bad" is 0x00, so *01 is a bad checksum
        XCTAssertEqual(s.headingTrue, 274.07)
        XCTAssertEqual(s.aisSentences, 1)
        XCTAssertEqual(s.rejected, 1)
        XCTAssertEqual(s.sentences, 4)
        XCTAssertTrue(s.isFresh(at: t0.addingTimeInterval(5.0)))
        XCTAssertFalse(s.isFresh(at: t0.addingTimeInterval(5.1)))
        XCTAssertEqual(s.validSince, t0)

        s.ingest(line: ggaNoFix, at: t0.addingTimeInterval(2))
        XCTAssertEqual(s.positionTime, t0, "a no-fix GGA must not refresh the position time")
        XCTAssertNil(s.validSince, "a no-fix GGA breaks the run of valid fixes")
    }

    /// Feeds one valid RMC per second from t0 for `seconds` seconds and returns the arbiter's choices.
    private func run(_ arbiter: inout PositionArbiter, _ s: inout NMEAFixState, from t0: Date, seconds: Int,
                     feed: Bool = true) -> [PositionSourceKind] {
        (0..<seconds).map { i in
            let t = t0.addingTimeInterval(Double(i))
            if feed { s.ingest(line: rmcMiami, at: t) }
            return arbiter.update(nmeaEnabled: true, fix: s, now: t)
        }
    }

    func testArbiterHysteresis() {
        var a = PositionArbiter()
        var s = NMEAFixState()
        let t0 = Date(timeIntervalSince1970: 2_000_000)
        XCTAssertEqual(a.update(nmeaEnabled: false, fix: s, now: t0), .phone)
        XCTAssertEqual(a.update(nmeaEnabled: true, fix: s, now: t0), .phoneFallback)

        // Valid fixes every second: NMEA is used only once the run has lasted 10 s.
        let first = run(&a, &s, from: t0, seconds: 12)
        XCTAssertEqual(first[9], .phoneFallback)
        XCTAssertEqual(first[10], .nmea)
        XCTAssertEqual(first[11], .nmea)

        // Feed stops at t0+11: NMEA kept while the fix is <= 5 s old, then phone.
        XCTAssertEqual(a.update(nmeaEnabled: true, fix: s, now: t0.addingTimeInterval(16)), .nmea)
        XCTAssertEqual(a.update(nmeaEnabled: true, fix: s, now: t0.addingTimeInterval(16.5)), .phoneFallback)

        // Fixes resume at t0+20: not back to NMEA before 10 s of continuous valid fixes.
        let again = run(&a, &s, from: t0.addingTimeInterval(20), seconds: 11)
        XCTAssertEqual(again[0], .phoneFallback)
        XCTAssertEqual(again[9], .phoneFallback)
        XCTAssertEqual(again[10], .nmea)

        XCTAssertEqual(a.update(nmeaEnabled: false, fix: s, now: t0.addingTimeInterval(31)), .phone)
    }
}
