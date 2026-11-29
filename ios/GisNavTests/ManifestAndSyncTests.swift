import XCTest
@testable import GisNav

/// A manifest shaped like schemas/manifest.schema.json 0.2.0, with extra keys the app ignores.
enum Fixtures {
    static let hashA = String(repeating: "a", count: 64)
    static let hashB = String(repeating: "b", count: 64)
    static let hashC = String(repeating: "c", count: 64)
    static let hashD = String(repeating: "d", count: 64)

    static func manifestJSON(version: String = "1.0.0", files: [(String, Int, String)]) -> String {
        let fileList = files.map { #"{"path":"\#($0.0)","size_bytes":\#($0.1),"sha256":"\#($0.2)"}"# }.joined(separator: ",")
        return """
        {"format_version":"0.2.0","pack_id":"south-florida","pack_version":"\(version)",
         "created":"2026-11-28T12:00:00Z",
         "generator":{"name":"gisnav","version":"0.1.0","git_commit":"abc123","tools":{"gdal":"3.13.3"}},
         "region":{"id":"south-florida","name":"South Florida","bbox":[-83.2,24.3,-79.8,27.3],
                   "sub_boxes":{"biscayne-bay":[-80.4,25.3,-80.1,25.8]},"land_rule":"x"},
         "units":{"internal":"m","display":{"depth":"ft","contours":"ft"},"depth_bands_ft":[0,3,6,12,30]},
         "layers":[{"id":"marine","file":"tiles/marine.pmtiles","kind":"vector","encoding":"mvt","minzoom":0,"maxzoom":16,
                    "bounds":[-83.2,24.3,-79.8,27.3],"size_bytes":1234,"sha256":"\(hashA)","sources":["noaa-enc"],
                    "vector_layers":["depare","soundg"]}],
         "sources":[{"id":"noaa-enc","name":"NOAA ENC","url":"https://charts.noaa.gov/","licence":"public domain",
                     "edition":"2026-11","edition_date":null,"retrieved":"2026-11-28",
                     "cells":[{"name":"US5FL14M","band":5,"cscale":20000,"edition":"12","update":"3","issue_date":"2026-10-01"}]}],
         "styles":[{"id":"day","file":"styles/day.json","palette":"day"},{"id":"night","file":"styles/night.json","palette":"night"}],
         "files":[\(fileList)],
         "total_bytes":\(files.reduce(0) { $0 + $1.1 })}
        """
    }
}

final class ManifestTests: XCTestCase {
    func testDecodeManifest() throws {
        let json = Fixtures.manifestJSON(files: [("tiles/marine.pmtiles", 1234, Fixtures.hashA),
                                                 ("styles/day.json", 10, Fixtures.hashB)])
        let m = try PackManifest.decode(Data(json.utf8))
        XCTAssertEqual(m.packId, "south-florida")
        XCTAssertEqual(m.generator.gitCommit, "abc123")
        XCTAssertEqual(m.region.bbox, [-83.2, 24.3, -79.8, 27.3])
        XCTAssertEqual(m.layers.first?.sizeBytes, 1234)
        XCTAssertEqual(m.sources.first?.editionDate, nil)
        XCTAssertEqual(m.files.count, 2)
        XCTAssertEqual(m.files[1], .init(path: "styles/day.json", sizeBytes: 10, sha256: Fixtures.hashB))
        XCTAssertEqual(m.totalBytes, 1244)
        XCTAssertTrue(m.isSupportedFormat)
        XCTAssertEqual(m.style(palette: "night")?.file, "styles/night.json")
    }

    func testUnsupportedFormat() throws {
        let json = Fixtures.manifestJSON(files: []).replacingOccurrences(of: #""format_version":"0.2.0""#, with: #""format_version":"0.9.0""#)
        XCTAssertFalse(try PackManifest.decode(Data(json.utf8)).isSupportedFormat)
    }

    /// Packs built before 2026-11-29 (format 0.1.0, with "not_for_navigation": true) still load.
    func testFormat010StillSupported() throws {
        let json = Fixtures.manifestJSON(files: [])
            .replacingOccurrences(of: #""format_version":"0.2.0""#, with: #""format_version":"0.1.0""#)
            .replacingOccurrences(of: #""total_bytes":0}"#, with: #""total_bytes":0,"not_for_navigation":true}"#)
        XCTAssertTrue(json.contains("not_for_navigation"))
        XCTAssertTrue(try PackManifest.decode(Data(json.utf8)).isSupportedFormat)
    }

    func testDecodePackIndex() throws {
        let json = """
        {"format_version":"0.1.0","packs":[{"id":"greater-yellowstone","name":"Greater Yellowstone","pack_version":"0.3.1",
         "created":"2026-11-28T10:00:00Z","total_bytes":987654321,"manifest_sha256":"\(Fixtures.hashC)",
         "manifest_url":"/packs/greater-yellowstone/manifest.json"}]}
        """
        let idx = try PackIndex.decode(Data(json.utf8))
        XCTAssertEqual(idx.packs.count, 1)
        XCTAssertEqual(idx.packs[0].id, "greater-yellowstone")
        XCTAssertEqual(idx.packs[0].manifestSha256, Fixtures.hashC)
        XCTAssertEqual(idx.packs[0].manifestUrl, "/packs/greater-yellowstone/manifest.json")
        XCTAssertEqual(idx.packs[0].totalBytes, 987_654_321)
    }

    func testPackIDPattern() {
        XCTAssertTrue(PackID.isValid("south-florida"))
        XCTAssertTrue(PackID.isValid("gy2"))
        for bad in ["", "-a", "a-", "a--b", "South", "a_b", "a/b", "..", "a b"] {
            XCTAssertFalse(PackID.isValid(bad), bad)
        }
    }

    func testSyncClientURLs() throws {
        XCTAssertThrowsError(try SyncClient(baseURLString: "http://192.168.1.20:8443"))
        let c = try SyncClient(baseURLString: " https://192.168.1.20:8443 ")
        XCTAssertEqual(c.packsURL().absoluteString, "https://192.168.1.20:8443/packs")
        XCTAssertEqual(try c.fileURL(packID: "south-florida", path: "assets/glyphs/Open Sans Regular/0-255.pbf").absoluteString,
                       "https://192.168.1.20:8443/packs/south-florida/assets/glyphs/Open%20Sans%20Regular/0-255.pbf")
        XCTAssertThrowsError(try c.fileURL(packID: "south-florida", path: "../secret"))
        XCTAssertThrowsError(try c.fileURL(packID: "../x", path: "a"))
        c.invalidate()
    }
}

final class SyncPlannerTests: XCTestCase {
    typealias F = PackManifest.FileEntry

    func testFreshInstallDownloadsEverything() throws {
        let remote = [F(path: "manifest-less/a.json", sizeBytes: 1, sha256: Fixtures.hashA),
                      F(path: "tiles/b.pmtiles", sizeBytes: 2, sha256: Fixtures.hashB)]
        let plan = try SyncPlanner.plan(remote: remote, local: nil)
        XCTAssertEqual(plan.download, remote)
        XCTAssertEqual(plan.reuse, [])
        XCTAssertEqual(plan.remove, [])
        XCTAssertEqual(plan.downloadBytes, 3)
    }

    func testDiff() throws {
        let local = [F(path: "styles/day.json", sizeBytes: 10, sha256: Fixtures.hashA),
                     F(path: "tiles/marine.pmtiles", sizeBytes: 100, sha256: Fixtures.hashB),
                     F(path: "tiles/old.pmtiles", sizeBytes: 5, sha256: Fixtures.hashC)]
        let remote = [F(path: "styles/day.json", sizeBytes: 10, sha256: Fixtures.hashA),        // unchanged
                      F(path: "tiles/marine.pmtiles", sizeBytes: 120, sha256: Fixtures.hashD),  // changed
                      F(path: "tiles/new.pmtiles", sizeBytes: 7, sha256: Fixtures.hashC)]       // new (same hash as a removed file, other path)
        let plan = try SyncPlanner.plan(remote: remote, local: local)
        XCTAssertEqual(plan.reuse.map(\.path), ["styles/day.json"])
        XCTAssertEqual(plan.download.map(\.path), ["tiles/marine.pmtiles", "tiles/new.pmtiles"])
        XCTAssertEqual(plan.remove, ["tiles/old.pmtiles"])
        XCTAssertEqual(plan.downloadBytes, 127)
        XCTAssertFalse(plan.isUpToDate)
    }

    func testUpToDateAndCaseInsensitiveHash() throws {
        let local = [F(path: "a", sizeBytes: 1, sha256: Fixtures.hashA.uppercased())]
        let remote = [F(path: "a", sizeBytes: 1, sha256: Fixtures.hashA)]
        XCTAssertTrue(try SyncPlanner.plan(remote: remote, local: local).isUpToDate)
    }

    func testMissingLocalFileIsDownloadedAgain() throws {
        let files = [F(path: "a", sizeBytes: 1, sha256: Fixtures.hashA), F(path: "b", sizeBytes: 1, sha256: Fixtures.hashB)]
        let plan = try SyncPlanner.plan(remote: files, local: files) { $0.path != "b" }
        XCTAssertEqual(plan.reuse.map(\.path), ["a"])
        XCTAssertEqual(plan.download.map(\.path), ["b"])
    }

    func testRejectsUnsafeDuplicateAndBadHash() {
        XCTAssertThrowsError(try SyncPlanner.plan(remote: [F(path: "../x", sizeBytes: 1, sha256: Fixtures.hashA)], local: nil))
        XCTAssertThrowsError(try SyncPlanner.plan(remote: [F(path: "manifest.json", sizeBytes: 1, sha256: Fixtures.hashA)], local: nil))
        XCTAssertThrowsError(try SyncPlanner.plan(remote: [F(path: "a", sizeBytes: 1, sha256: Fixtures.hashA),
                                                           F(path: "a", sizeBytes: 1, sha256: Fixtures.hashA)], local: nil))
        XCTAssertThrowsError(try SyncPlanner.plan(remote: [F(path: "a", sizeBytes: 1, sha256: "xyz")], local: nil))
    }
}
