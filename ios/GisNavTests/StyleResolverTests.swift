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
        XCTAssertEqual(StyleResolver.hiddenLayerIDs(groups: groups, overrides: ["marine": false, "nope": false]), ["depare", "soundg"])
        XCTAssertEqual(StyleResolver.hiddenLayerIDs(groups: groups, overrides: [:]), [])
    }

    /// A pack style with presets, legends and a group the style ships hidden (as compose() writes them).
    let presetStyle = """
    {"version":8,"name":"t",
     "metadata":{"gisnav:palette":"day","gisnav:presets":[
        {"id":"boating","name":"Boating","groups":["base","Depths"]},
        {"id":"imagery","name":"Imagery","groups":["base","Imagery"]},
        {"name":"no id","groups":["base"]}]},
     "sources":{},
     "layers":[
       {"id":"background","type":"background","metadata":{"gisnav:group":"base"}},
       {"id":"imagery-shallow","type":"raster","source":"i","layout":{"visibility":"none"},"metadata":{"gisnav:group":"Imagery"}},
       {"id":"depare","type":"fill","source":"m","metadata":{"gisnav:group":"Depths",
          "gisnav:legend":[{"label":"0-3 ft","color":"#a0c8f0"},{"label":"","color":"#000000"},{"label":"30+ ft","color":"#ffffff"}]}},
       {"id":"lake-depare","type":"fill","source":"m","metadata":{"gisnav:group":"Depths","gisnav:legend":"Blank is not deep."}},
       {"id":"own","type":"fill","source":"l","metadata":{"gisnav:group":"ownership"}}
     ]}
    """

    func testPresetsParsedAndApplied() throws {
        let data = Data(presetStyle.utf8)
        let presets = try StyleResolver.presets(styleData: data)
        XCTAssertEqual(presets.map(\.id), ["boating", "imagery"])                 // the entry with no id is skipped
        let groups = try StyleResolver.layerGroups(styleData: data)
        let imagery = try XCTUnwrap(groups.first { $0.name == "Imagery" })
        XCTAssertFalse(imagery.defaultOn)                                         // shipped hidden
        XCTAssertTrue(try XCTUnwrap(groups.first { $0.name == "Depths" }).defaultOn)

        // Pack default: the hidden group stays hidden, nothing is forced on beyond the style.
        XCTAssertEqual(StyleResolver.hiddenLayerIDs(groups: groups, overrides: [:]), ["imagery-shallow"])

        // Imagery preset: imagery forced on, everything else but base off.
        let o = StyleResolver.overrides(for: presets[1], groups: groups)
        XCTAssertEqual(o, ["base": true, "Imagery": true, "Depths": false, "ownership": false])
        XCTAssertEqual(StyleResolver.shownLayerIDs(groups: groups, overrides: o), ["imagery-shallow"])
        XCTAssertEqual(StyleResolver.shownLayerIDs(groups: groups, overrides: [:]), [])
        XCTAssertEqual(StyleResolver.hiddenLayerIDs(groups: groups, overrides: o), ["depare", "lake-depare", "own"])
        XCTAssertTrue(try StyleResolver.presets(styleData: Data(style.utf8)).isEmpty) // older packs: no presets
    }

    func testLegendSwatchesAndNotes() throws {
        let groups = try StyleResolver.layerGroups(styleData: Data(presetStyle.utf8))
        let depths = try XCTUnwrap(groups.first { $0.name == "Depths" })
        XCTAssertEqual(depths.legend, [LegendItem(label: "0-3 ft", color: "#a0c8f0"),
                                       LegendItem(label: "30+ ft", color: "#ffffff"),
                                       LegendItem(label: "Blank is not deep.", color: nil)])
        let c = try XCTUnwrap(StyleResolver.rgb("#4f9a3a"))
        XCTAssertEqual(c.0, 0x4f / 255.0, accuracy: 1e-9)
        XCTAssertEqual(c.1, 0x9a / 255.0, accuracy: 1e-9)
        XCTAssertEqual(c.2, 0x3a / 255.0, accuracy: 1e-9)
        XCTAssertNil(StyleResolver.rgb("red"))
        XCTAssertNil(StyleResolver.rgb("#12345"))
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
