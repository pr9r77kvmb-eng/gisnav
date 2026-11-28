import XCTest
@testable import GisNav

final class StyleResolverTests: XCTestCase {
    let style = """
    {"version":8,"name":"t",
     "sources":{"marine":{"type":"vector","url":"pmtiles://{PACK}/tiles/marine.pmtiles"},
                "hillshade":{"type":"raster","url":"pmtiles://{PACK}/tiles/hillshade.pmtiles","tileSize":256}},
     "glyphs":"{PACK}/assets/glyphs/{fontstack}/{range}.pbf",
     "sprite":"{PACK}/assets/sprites/sprite",
     "layers":[
       {"id":"background","type":"background","metadata":{"gisnav:order":100,"gisnav:group":"base","gisnav:display":"base"}},
       {"id":"depare","type":"fill","source":"marine","source-layer":"depare","metadata":{"gisnav:group":"marine","gisnav:display":"base"}},
       {"id":"hillshade","type":"raster","source":"hillshade","metadata":{"gisnav:group":"terrain"}},
       {"id":"soundg","type":"symbol","source":"marine","source-layer":"soundg","metadata":{"gisnav:group":"marine"}},
       {"id":"nogroup","type":"line","source":"marine","source-layer":"coalne"}
     ]}
    """

    func testPackRootHasNoTrailingSlashAndIsFileURL() {
        let dir = URL(fileURLWithPath: "/var/mobile/Containers/Data/Application/ABC/Documents/packs/south-florida", isDirectory: true)
        let root = StyleResolver.packRootString(for: dir)
        XCTAssertEqual(root, "file:///var/mobile/Containers/Data/Application/ABC/Documents/packs/south-florida")
    }

    func testPackRootPercentEncodesSpaces() {
        let dir = URL(fileURLWithPath: "/tmp/my packs/gy", isDirectory: true)
        XCTAssertEqual(StyleResolver.packRootString(for: dir), "file:///tmp/my%20packs/gy")
    }

    func testSubstitutesEveryPlaceholder() throws {
        let root = "file:///var/x/packs/south-florida"
        let out = StyleResolver.resolve(styleJSON: style, packRoot: root)
        XCTAssertFalse(out.contains("{PACK}"))
        XCTAssertTrue(out.contains("{fontstack}"), "MapLibre tokens must survive")
        XCTAssertTrue(out.contains("{range}"))

        let obj = try XCTUnwrap(JSONSerialization.jsonObject(with: Data(out.utf8)) as? [String: Any])
        let sources = try XCTUnwrap(obj["sources"] as? [String: [String: Any]])
        XCTAssertEqual(sources["marine"]?["url"] as? String, "pmtiles://file:///var/x/packs/south-florida/tiles/marine.pmtiles")
        XCTAssertEqual(sources["hillshade"]?["url"] as? String, "pmtiles://file:///var/x/packs/south-florida/tiles/hillshade.pmtiles")
        XCTAssertEqual(obj["glyphs"] as? String, "file:///var/x/packs/south-florida/assets/glyphs/{fontstack}/{range}.pbf")
        XCTAssertEqual(obj["sprite"] as? String, "file:///var/x/packs/south-florida/assets/sprites/sprite")
    }

    func testReplacementIsJSONEscaped() throws {
        let out = StyleResolver.resolve(styleJSON: #"{"a":"{PACK}/x"}"#, packRoot: #"file:///q"uo\te"#)
        let obj = try XCTUnwrap(JSONSerialization.jsonObject(with: Data(out.utf8)) as? [String: String])
        XCTAssertEqual(obj["a"], #"file:///q"uo\te/x"#)
    }

    func testLayerGroupsInOrderWithDefault() throws {
        let groups = try StyleResolver.layerGroups(styleData: Data(style.utf8))
        XCTAssertEqual(groups.map(\.name), ["base", "marine", "terrain", "other"])
        XCTAssertEqual(groups.first { $0.name == "marine" }?.layerIDs, ["depare", "soundg"])
        XCTAssertEqual(groups.last?.layerIDs, ["nogroup"])
    }

    func testHiddenLayerIDs() throws {
        let groups = try StyleResolver.layerGroups(styleData: Data(style.utf8))
        XCTAssertEqual(StyleResolver.hiddenLayerIDs(groups: groups, hiddenGroups: ["marine", "nope"]), ["depare", "soundg"])
        XCTAssertEqual(StyleResolver.hiddenLayerIDs(groups: groups, hiddenGroups: []), [])
    }

    func testWriteResolvedStyleFromPackFolder() throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString, isDirectory: true)
        defer { try? FileManager.default.removeItem(at: dir) }
        try FileManager.default.createDirectory(at: dir.appendingPathComponent("styles"), withIntermediateDirectories: true)
        try Data(style.utf8).write(to: dir.appendingPathComponent("styles/day.json"))
        let out = dir.appendingPathComponent("resolved/day.json")
        let data = try StyleResolver.writeResolvedStyle(packDirectory: dir, styleFile: "styles/day.json", to: out)
        let text = try String(contentsOf: out, encoding: .utf8)
        XCTAssertEqual(Data(text.utf8), data)
        XCTAssertTrue(text.contains(StyleResolver.packRootString(for: dir) + "/tiles/marine.pmtiles"))
    }

    func testSafePaths() {
        XCTAssertTrue(PackPaths.isSafeRelativePath("tiles/marine.pmtiles"))
        XCTAssertTrue(PackPaths.isSafeRelativePath("assets/glyphs/Open Sans Regular/0-255.pbf"))
        for bad in ["", "/etc/passwd", "../x", "tiles/../../x", "a//b", "a\\b", "./a", "C:/x", "a/"] {
            XCTAssertFalse(PackPaths.isSafeRelativePath(bad), bad)
        }
        XCTAssertThrowsError(try PackPaths.url(of: "../x", in: URL(fileURLWithPath: "/tmp")))
    }
}
