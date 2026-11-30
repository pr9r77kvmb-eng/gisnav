import XCTest
@testable import GisNav

/// Expected values were produced by running the web viewer's search.js (the original) in Chromium on the same index,
/// so these tests check the Swift port against the JS implementation, not against a re-reading of it.
final class NameSearchTests: XCTestCase {
    let json = """
    {"version": 1, "kinds": [["place", "Place"], ["peak", "Peak"], ["sea", "Bay, sound, channel"], ["aid", "Marker, light"]],
     "names": [["Rock A", 3, -80.27, 25.53], ["Rockchuck Peak", 1, -80.21, 25.59],
               ["Test Channel", 2, -80.26, 25.56, -80.29, 25.52, -80.21, 25.57],
               ["Mount Centre", 1, -80.25, 25.55], ["Caf\\u00e9 \\u00d1and\\u00fa\\u2019s Point", 0, -80.3, 25.6],
               ["Jenny Lake", 0, -110.73, 43.76]]}
    """
    let center = (lat: 25.55, lon: -80.25)

    func rows(_ q: String) throws -> [[String]] {
        let idx = try NameSearch.makeIndex(json: Data(json.utf8))
        return NameSearch.query(idx, q, center: center).map {
            [$0.entry.name, String($0.score), NameSearch.describe($0, center: center)]
        }
    }

    func testQueriesMatchTheWebViewer() throws {
        let cafe = "Caf\u{e9} \u{d1}and\u{fa}\u{2019}s Point"
        let expected: [(String, [[String]])] = [
            ("rokc", [["Rockchuck Peak", "3", "Peak · 3.7 mi NE"], ["Rock A", "3", "Marker, light · 1.6 nm SW"]]),
            ("mt centre", [["Mount Centre", "2", "Peak · here"]]),
            ("channel", [["Test Channel", "2", "Bay, sound, channel · here"]]),
            ("cafe nandus", [[cafe, "1", "Place · 4.7 mi NW"]]),
            ("pt", [[cafe, "2", "Place · 4.7 mi NW"]]),
            ("test channel", [["Test Channel", "0", "Bay, sound, channel · here"]]),
            ("zzzz", []),
            ("jeny lake", [["Jenny Lake", "3", "Place · 2121 mi NW"]]),
            ("rock", [["Rockchuck Peak", "1", "Peak · 3.7 mi NE"], ["Rock A", "1", "Marker, light · 1.6 nm SW"]]),
        ]
        for (q, want) in expected {
            XCTAssertEqual(try rows(q), want, q)
        }
    }

    func testNormalize() {
        XCTAssertEqual(NameSearch.normalize("Caf\u{e9} \u{d1}and\u{fa}\u{2019}s  Point!"), "cafe nandus point")
        XCTAssertEqual(NameSearch.normalize("O'Brien-Smith"), "obrien smith")
        XCTAssertEqual(NameSearch.normalize("  Mt. St. Helens "), "mt st helens")
    }

    func testWithin() {
        XCTAssertTrue(NameSearch.within("rokc", "rock", 1))          // adjacent swap = one edit
        XCTAssertFalse(NameSearch.within("kitten", "sitting", 2))
        XCTAssertTrue(NameSearch.within("abc", "", 3))
        XCTAssertFalse(NameSearch.within("", "ab", 1))
        XCTAssertTrue(NameSearch.within("yellowstne", "yellowstone", 1))
        XCTAssertFalse(NameSearch.within("abcd", "badc", 1))
    }

    func testMissingIndexIsNil() {
        XCTAssertNil(NameSearch.loadIndex(packDirectory: URL(fileURLWithPath: "/nonexistent-pack")))
        XCTAssertTrue(NameSearch.query(nil, "rock", center: nil).isEmpty)
    }
}
