import XCTest

/// #107: the presets are stated once in `tests/fixtures/posting_presets.json`,
/// and both implementations assert against that same file.
///
/// Before this, `postroll/posting_preset.py` was the declared source of truth
/// with no direct tests, while only this Swift mirror was pinned. The source
/// could therefore change and only the copy would complain, which is backwards.
/// Sharing the fixture means neither side can drift without somebody editing
/// the fixture deliberately.
final class PostingPresetSharedFixtureTests: XCTestCase {

    private struct Fixture: Decodable {
        struct Case: Decodable {
            let preset: String
            let custom_counts: [String: Int]?
            let day: String
            let format: String?
            let count: Int?
            /// Present on Custom cases: how many photos the collage takes,
            /// which above 10 is fewer than the day posts.
            let collage: Int?
        }
        /// One row of the effective count table (#1010): how many of a day's
        /// assigned photos this preset actually posts.
        struct EffectiveCount: Decodable {
            let preset: String
            let custom_counts: [String: Int]?
            let day: String
            let assigned: Int
            let effective: Int?
        }
        /// One row of the post type table (#1010).
        struct PostType: Decodable {
            let preset: String
            let custom_counts: [String: Int]?
            let day: String
            let assigned: Int
            let post_type: String
        }
        /// How many of a day's assigned photos its collage uses.
        struct CollageEffective: Decodable {
            let preset: String
            let custom_counts: [String: Int]?
            let day: String
            let assigned: Int
            let collage_effective: Int?
        }
        let default_preset: String
        let cases: [Case]
        let unknown_preset_falls_back_to_default: [Case]
        let effective_counts: [EffectiveCount]
        let post_types: [PostType]
        let collage_effective_counts: [CollageEffective]
    }

    /// Located from this file, not a bundle resource: the test target has no
    /// resource phase, and a copied fixture would be a second copy able to
    /// drift from the one Python reads, which is the whole thing being fixed.
    private func loadFixture() throws -> Fixture {
        return try JSONDecoder().decode(
            Fixture.self, from: try RepoFixture.data("tests/fixtures/posting_presets.json"))
    }

    private func day(named name: String) -> DayName? {
        DayName.allCases.first { $0.rawValue.lowercased() == name.lowercased() }
    }

    /// The wire strings Python uses. Mapped here rather than added to the enum
    /// as a rawValue: DayFormat is never serialised, so a rawValue would exist
    /// only for the test and could then be wrong without anything noticing.
    private func wireName(_ format: DayFormat) -> String {
        switch format {
        case .single:          return "single"
        case .collageCarousel: return "collage_carousel"
        }
    }

    /// The layout a fixture row names, the way the manifest names it: a
    /// preset's wire name, or "custom" with the counts beside it.
    private func preset(named name: String, counts: [String: Int]? = nil) -> PostingLayout {
        if name == PostingLayout.customWireName {
            guard let counts, let sunday = counts["sunday"], let monday = counts["monday"],
                  let wednesday = counts["wednesday"] else {
                XCTFail("a custom fixture row without its three counts")
                return .balanced
            }
            return .custom(CustomPostingCounts(sunday: sunday, monday: monday,
                                               wednesday: wednesday))
        }
        return .preset(PostingPreset(rawValue: name) ?? .balanced)
    }

    func testTheFixtureIsReadable() throws {
        let fixture = try loadFixture()
        XCTAssertFalse(fixture.cases.isEmpty, "an empty fixture would assert nothing")
    }

    /// Each new table gets its OWN emptiness assertion (#1010).
    ///
    /// The one above only ever covered `cases`, so an array that came back
    /// empty would be iterated zero times and every test over it would pass
    /// while proving nothing (L98).
    func testTheEffectiveCountTableIsNotEmpty() throws {
        XCTAssertFalse(try loadFixture().effective_counts.isEmpty,
                       "an empty table would assert nothing")
    }

    func testThePostTypeTableIsNotEmpty() throws {
        XCTAssertFalse(try loadFixture().post_types.isEmpty,
                       "an empty table would assert nothing")
    }

    func testEveryEffectiveCountMatchesTheSwiftMirror() throws {
        for row in try loadFixture().effective_counts {
            guard let d = day(named: row.day) else {
                XCTFail("fixture names a day Swift does not have: \(row.day)"); continue
            }
            XCTAssertEqual(preset(named: row.preset, counts: row.custom_counts)
                            .effectiveCount(for: d, assigned: row.assigned),
                           row.effective,
                           "\(row.preset)/\(row.day) with \(row.assigned) assigned")
        }
    }

    func testEveryPostTypeMatchesTheSwiftMirror() throws {
        for row in try loadFixture().post_types {
            guard let d = day(named: row.day) else {
                XCTFail("fixture names a day Swift does not have: \(row.day)"); continue
            }
            XCTAssertEqual(preset(named: row.preset, counts: row.custom_counts)
                            .postType(for: d, assigned: row.assigned),
                           row.post_type,
                           "\(row.preset)/\(row.day) with \(row.assigned) assigned")
        }
    }

    func testTheCollageEffectiveTableIsNotEmpty() throws {
        XCTAssertFalse(try loadFixture().collage_effective_counts.isEmpty,
                       "an empty table would assert nothing")
    }

    func testEveryCollageEffectiveCountMatchesTheSwiftMirror() throws {
        for row in try loadFixture().collage_effective_counts {
            guard let d = day(named: row.day) else {
                XCTFail("fixture names a day Swift does not have: \(row.day)"); continue
            }
            XCTAssertEqual(preset(named: row.preset, counts: row.custom_counts)
                            .collageEffectiveCount(for: d, assigned: row.assigned),
                           row.collage_effective,
                           "\(row.preset)/\(row.day) with \(row.assigned) assigned")
        }
    }

    func testTheCustomWireNameMatchesTheFixture() throws {
        XCTAssertTrue(try loadFixture().cases.contains { $0.preset == PostingLayout.customWireName },
                      "the fixture has no custom rows under the name Swift sends")
    }

    func testTheDefaultPresetMatchesTheFixture() throws {
        XCTAssertEqual(PostingPreset.balanced.rawValue, try loadFixture().default_preset)
    }

    func testEveryFixtureCaseMatchesTheSwiftMirror() throws {
        let fixture = try loadFixture()
        for c in fixture.cases {
            guard let day = day(named: c.day) else {
                return XCTFail("fixture names a day Swift does not have: \(c.day)")
            }
            let layout = preset(named: c.preset, counts: c.custom_counts)
            let result = layout.format(for: day)
            let expectedCollage = c.collage ?? (c.format == "collage_carousel" ? c.count : nil)
            XCTAssertEqual(layout.collageCount(for: day), expectedCollage,
                           "\(c.preset)/\(c.day) collage")
            if let expectedFormat = c.format, let expectedCount = c.count {
                XCTAssertEqual(result.map { wireName($0.format) }, expectedFormat,
                               "\(c.preset)/\(c.day)")
                XCTAssertEqual(result?.count, expectedCount, "\(c.preset)/\(c.day)")
            } else {
                XCTAssertNil(result,
                             "\(c.day) is not governed by the preset, so it must be nil")
            }
        }
    }

    func testIsCollageCarouselAgreesWithTheFixture() throws {
        for c in try loadFixture().cases {
            guard let day = day(named: c.day) else { continue }
            XCTAssertEqual(preset(named: c.preset, counts: c.custom_counts).isCollageCarousel(day),
                           c.format == "collage_carousel",
                           "\(c.preset)/\(c.day)")
        }
    }

    func testAnUnknownPresetFallsBackTheSameWayPythonDoes() throws {
        for c in try loadFixture().unknown_preset_falls_back_to_default {
            guard let day = day(named: c.day) else { continue }
            let result = preset(named: c.preset).format(for: day)
            XCTAssertEqual(result.map { wireName($0.format) }, c.format, c.preset)
            XCTAssertEqual(result?.count, c.count, c.preset)
        }
    }
}
