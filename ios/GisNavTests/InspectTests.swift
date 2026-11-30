import XCTest
@testable import GisNav

/// Same cases as the web viewer's padus.js test (tests/test_viewer.py) plus the sheet's ordering and de-duplication.
final class InspectTests: XCTestCase {
    func testPadusCodesInWords() throws {
        let p: [String: Any] = ["name": "Grand Teton National Park", "owner": "NPS", "own_type": "FED", "manager": "NPS",
                                "mang_type": "FED", "designation": "NP", "access": "OA", "feat_class": "fee"]
        let rows = try XCTUnwrap(Inspect.padusSummary(sourceLayer: "protected", p))
        XCTAssertEqual(rows.map { $0.0 }, ["Type", "Owner", "Manager", "Access"])
        XCTAssertEqual(rows.map { $0.1 }, ["National Park", "National Park Service (federal)",
                                           "National Park Service (federal)", "Open to the public"])
        XCTAssertNil(Inspect.padusSummary(sourceLayer: "poi", ["name": "x"]))
        let e = try XCTUnwrap(Inspect.padusSummary(sourceLayer: "protected",
                                                   ["owner": "PVT", "own_type": "PVT", "feat_class": "easement", "access": "ZZ"]))
        XCTAssertEqual(e.map { $0.1 }, ["Private", "ZZ", "Conservation easement: usually private land, no public access implied"])
    }

    func testItemsSummaryFirstAndDeduplicated() {
        let style = Data("""
        {"layers":[{"id":"background","type":"background"},{"id":"own-fill","type":"fill","source":"land","source-layer":"protected"},
                   {"id":"own-line","type":"line","source":"land","source-layer":"protected"},
                   {"id":"trail","type":"line","source":"land","source-layer":"trails"},
                   {"id":"img","type":"raster","source":"imagery-lakes"}]}
        """.utf8)
        let sl = Inspect.sourceLayers(styleData: style)
        XCTAssertEqual(sl, ["own-fill": "protected", "own-line": "protected", "trail": "trails"])
        let park: [String: Any] = ["name": "Grand Teton National Park", "owner": "NPS", "own_type": "FED"]
        let items = Inspect.items([("trail", ["name": "Cascade Canyon", "length_m": 7200.0]),
                                   ("own-fill", park), ("own-line", park)], sourceLayers: sl)
        XCTAssertEqual(items.map { $0.title }, ["Grand Teton National Park", "trails", "protected"])
        XCTAssertEqual(items[0].summary.first?.1, "National Park Service (federal)")
        XCTAssertEqual(items[1].rows.map { $0.1 }, ["7200", "Cascade Canyon"])
        XCTAssertEqual(items.map { $0.id }, [0, 1, 2])
    }
}
