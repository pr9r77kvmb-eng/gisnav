import XCTest
@testable import GisNav

final class HashTests: XCTestCase {
    private var dir: URL!

    override func setUpWithError() throws {
        dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString, isDirectory: true)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
    }

    override func tearDownWithError() throws {
        try? FileManager.default.removeItem(at: dir)
    }

    // Reference values computed with Python hashlib (FIPS 180-2 "abc" and empty-string vectors).
    func testKnownVectors() throws {
        XCTAssertEqual(FileHasher.sha256Hex(of: Data("abc".utf8)),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
        let empty = dir.appendingPathComponent("empty")
        try Data().write(to: empty)
        XCTAssertEqual(try FileHasher.sha256Hex(of: empty),
                       "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")
    }

    func testStreamingAcrossChunks() throws {
        let f = dir.appendingPathComponent("big")
        try Data(repeating: UInt8(ascii: "x"), count: 3 * 1024 * 1024 + 17).write(to: f)
        let expected = "6f82050b9ee115847382cbdec71f9269e2f842af979d1af5de548c572436c5de"
        XCTAssertEqual(try FileHasher.sha256Hex(of: f), expected)
        XCTAssertEqual(try FileHasher.sha256Hex(of: f, chunkSize: 1000), expected)
    }

    func testVerify() throws {
        let f = dir.appendingPathComponent("a.txt")
        try Data("hello pack\n".utf8).write(to: f)
        let good = PackManifest.FileEntry(path: "a.txt", sizeBytes: 11,
                                          sha256: "bc19be3e397bffdfbe172483d3a4b587e0a4d9402092632004f4eeda3165b1ce")
        XCTAssertNoThrow(try FileHasher.verify(fileAt: f, entry: good))
        var wrongHash = good; wrongHash.sha256 = String(repeating: "0", count: 64)
        XCTAssertThrowsError(try FileHasher.verify(fileAt: f, entry: wrongHash))
        XCTAssertNoThrow(try FileHasher.verify(fileAt: f, entry: wrongHash, checkHash: false), "size-only check")
        var wrongSize = good; wrongSize.sizeBytes = 12
        XCTAssertThrowsError(try FileHasher.verify(fileAt: f, entry: wrongSize))
        XCTAssertThrowsError(try FileHasher.verify(fileAt: dir.appendingPathComponent("missing"), entry: good))
    }
}

final class InstallTests: XCTestCase {
    private var root: URL!

    override func setUpWithError() throws {
        root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString, isDirectory: true)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
    }

    override func tearDownWithError() throws {
        try? FileManager.default.removeItem(at: root)
    }

    /// Writes a small valid pack (two styles, one tile file) and its manifest into `dir`.
    private func writePack(at dir: URL, version: String, tileContent: String) throws {
        let fm = FileManager.default
        try fm.createDirectory(at: dir.appendingPathComponent("styles"), withIntermediateDirectories: true)
        try fm.createDirectory(at: dir.appendingPathComponent("tiles"), withIntermediateDirectories: true)
        let contents: [(String, Data)] = [
            ("styles/day.json", Data(#"{"version":8,"sources":{},"layers":[]}"#.utf8)),
            ("styles/night.json", Data(#"{"version":8,"sources":{},"layers":[]}"#.utf8)),
            ("tiles/marine.pmtiles", Data(tileContent.utf8)),
        ]
        var files: [(String, Int, String)] = []
        for (p, d) in contents {
            try d.write(to: dir.appendingPathComponent(p))
            files.append((p, d.count, FileHasher.sha256Hex(of: d)))
        }
        try Data(Fixtures.manifestJSON(version: version, files: files).utf8).write(to: dir.appendingPathComponent("manifest.json"))
    }

    func testValidateAcceptsGoodPackAndRejectsCorruption() throws {
        let p = root.appendingPathComponent("p", isDirectory: true)
        try writePack(at: p, version: "1.0.0", tileContent: "tiles v1")
        XCTAssertEqual(try PackValidator.validate(directory: p, verifyHashes: true).packVersion, "1.0.0")
        // Same size, different bytes: only the hash check catches it.
        try Data("tiles v2".utf8).write(to: p.appendingPathComponent("tiles/marine.pmtiles"))
        XCTAssertNoThrow(try PackValidator.validate(directory: p, verifyHashes: false))
        XCTAssertThrowsError(try PackValidator.validate(directory: p, verifyHashes: true))
    }

    func testSwapInReplacesOldPack() throws {
        let packs = root.appendingPathComponent("packs", isDirectory: true)
        let s1 = root.appendingPathComponent("s1", isDirectory: true)
        try writePack(at: s1, version: "1.0.0", tileContent: "one")
        let dest = try PackInstaller.swapIn(staging: s1, packID: "south-florida", packsRoot: packs)
        XCTAssertEqual(try PackValidator.validate(directory: dest, verifyHashes: true).packVersion, "1.0.0")

        let s2 = root.appendingPathComponent("s2", isDirectory: true)
        try writePack(at: s2, version: "1.1.0", tileContent: "two!")
        try PackInstaller.swapIn(staging: s2, packID: "south-florida", packsRoot: packs)
        XCTAssertEqual(try PackValidator.validate(directory: dest, verifyHashes: true).packVersion, "1.1.0")
        let leftovers = try FileManager.default.contentsOfDirectory(atPath: packs.path).filter { $0.hasPrefix(".old-") }
        XCTAssertEqual(leftovers, [])
        XCTAssertFalse(FileManager.default.fileExists(atPath: s2.path))
        XCTAssertThrowsError(try PackInstaller.swapIn(staging: s1, packID: "../evil", packsRoot: packs))
    }

    func testLocatePackRootInsideSingleFolder() throws {
        let content = root.appendingPathComponent("content", isDirectory: true)
        let inner = content.appendingPathComponent("south-florida", isDirectory: true)
        try writePack(at: inner, version: "1.0.0", tileContent: "x")
        try FileManager.default.createDirectory(at: content.appendingPathComponent("__MACOSX"), withIntermediateDirectories: true)
        XCTAssertEqual(try PackImporter.locatePackRoot(in: content).lastPathComponent, "south-florida")
    }

    func testCertificatePEMParsing() {
        let der = Data([0x30, 0x82, 0x01, 0x0a, 0x02, 0x82])
        let pem = "-----BEGIN CERTIFICATE-----\n\(der.base64EncodedString())\n-----END CERTIFICATE-----\n"
        XCTAssertEqual(CertificateParsing.derBlocks(from: Data(pem.utf8)), [der])
        XCTAssertEqual(CertificateParsing.derBlocks(from: der), [der])
        XCTAssertEqual(CertificateParsing.colonHex("ab01ff"), "AB:01:FF")
    }
}
