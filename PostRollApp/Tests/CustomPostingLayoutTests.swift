import XCTest

/// The Custom posting layout: one event's own Sunday, Monday and Wednesday
/// counts, from 1 to 20 each, with the collage capped at 10.
///
/// What both languages must agree on is in tests/fixtures/posting_presets.json
/// and checked by PostingPresetSharedFixtureTests. This file holds what only
/// the app decides: how counts are kept in range, how a layout is saved, where
/// Custom starts, and which days a change to one count touches.
final class CustomPostingLayoutTests: XCTestCase {

    private let sixSixThirteen = CustomPostingCounts(sunday: 6, monday: 6, wednesday: 13)

    private func photos(_ n: Int, _ tag: String = "p") -> [URL] {
        (0..<n).map { URL(fileURLWithPath: "/shoot/\(tag)-\($0).jpg") }
    }

    private func event(_ counts: [DayName: Int], layout: PostingLayout? = nil) -> Event {
        var event = Event(name: "Custom Night", org: "Decoda", venue: "Merkin Hall",
                          date: Date(timeIntervalSince1970: 1_775_000_000),
                          shootType: .fullShow)
        event.postingPresetOverride = layout
        for (day, n) in counts {
            var posting = PostingDay(day: day)
            posting.photoPaths = photos(n, day.rawValue)
            event.days[day.rawValue] = posting
        }
        return event
    }

    // MARK: - R4: every count is between 1 and 20

    func testCountsOutsideOneToTwentyAreHeldToTheNearestEnd() {
        let counts = CustomPostingCounts(sunday: 0, monday: 21, wednesday: 13)
        XCTAssertEqual(counts.sunday, 1)
        XCTAssertEqual(counts.monday, 20)
        XCTAssertEqual(counts.wednesday, 13)
    }

    func testASavedCountOutsideTheRangeIsHeldToItOnLoad() throws {
        let json = Data(#"{"sunday": -3, "monday": 40, "wednesday": 13}"#.utf8)
        let counts = try JSONDecoder().decode(CustomPostingCounts.self, from: json)
        XCTAssertEqual(counts, CustomPostingCounts(sunday: 1, monday: 20, wednesday: 13))
    }

    func testTheRangeIsInstagramsCarouselLimit() {
        XCTAssertEqual(CustomPostingCounts.range, 1...20)
        XCTAssertEqual(PostingLayout.collageMaxPhotos, 10)
    }

    // MARK: - R1 and R2: what a day posts, and what its collage holds

    func testAThirteenPhotoWednesdayPostsThirteenAndCollagesItsFirstTen() {
        let layout = PostingLayout.custom(sixSixThirteen)
        let wednesday = photos(13)
        XCTAssertEqual(layout.postedPhotos(wednesday, on: .wednesday), wednesday)
        XCTAssertEqual(layout.collagePhotos(wednesday, on: .wednesday),
                       Array(wednesday.prefix(10)))
        XCTAssertEqual(layout.postType(for: .wednesday, assigned: 13), "carousel")
    }

    func testEveryEnterableCountPostsThatManyAndNeverCollagesMoreThanTen() {
        for day in [DayName.sunday, .monday, .wednesday] {
            for count in CustomPostingCounts.range {
                var counts = CustomPostingCounts(sunday: 4, monday: 4, wednesday: 4)
                counts = counts.setting(day, to: count)
                let layout = PostingLayout.custom(counts)
                let assigned = photos(20)

                XCTAssertEqual(layout.postedPhotos(assigned, on: day).count, count,
                               "\(day) at \(count)")
                let collage = layout.collagePhotos(assigned, on: day)
                XCTAssertLessThanOrEqual(collage.count, 10, "\(day) at \(count)")
                XCTAssertEqual(collage, Array(assigned.prefix(collage.count)),
                               "the collage takes the first photos, in order")
                if count == 1 {
                    XCTAssertEqual(layout.format(for: day)?.format, .single)
                    XCTAssertTrue(collage.isEmpty, "a single post makes no collage")
                } else {
                    XCTAssertEqual(layout.format(for: day)?.format, .collageCarousel)
                    XCTAssertEqual(collage.count, min(count, 10))
                }
            }
        }
    }

    func testCustomLeavesTheReelDaysToTheirOwnHandling() {
        let layout = PostingLayout.custom(sixSixThirteen)
        for day in [DayName.tuesday, .thursday, .friday] {
            XCTAssertNil(layout.format(for: day))
            XCTAssertEqual(layout.postedPhotos(photos(40), on: day).count, 40)
        }
    }

    // MARK: - R7: a layout saved before Custom existed opens as it was

    func testANamedLayoutIsStillSavedAsItsPlainName() throws {
        let data = try JSONEncoder().encode(PostingLayout.opening)
        XCTAssertEqual(String(decoding: data, as: UTF8.self), #""opening""#)
    }

    func testAnEventSavedBeforeCustomOpensWithItsLayout() throws {
        var saved = event([.sunday: 7], layout: nil)
        saved.postingPresetOverride = .classic
        saved.days[DayName.sunday.rawValue]?.renderedPostingPreset = .opening
        let data = try JSONEncoder().encode(saved)
        let text = String(decoding: data, as: UTF8.self)
        XCTAssertTrue(text.contains(#""postingPresetOverride":"classic""#), text)

        let reloaded = try JSONDecoder().decode(Event.self, from: data)
        XCTAssertEqual(reloaded.postingPresetOverride, .classic)
        XCTAssertEqual(reloaded.days[DayName.sunday.rawValue]?.renderedPostingPreset, .opening)
    }

    func testACustomLayoutSurvivesASaveAndReload() throws {
        var saved = event([.wednesday: 13], layout: .custom(sixSixThirteen))
        saved.days[DayName.wednesday.rawValue]?.renderedPostingPreset = .custom(sixSixThirteen)

        let reloaded = try JSONDecoder().decode(Event.self, from: JSONEncoder().encode(saved))

        XCTAssertEqual(reloaded.postingPresetOverride, .custom(sixSixThirteen))
        XCTAssertEqual(reloaded.days[DayName.wednesday.rawValue]?.renderedPostingPreset,
                       .custom(sixSixThirteen))
    }

    // MARK: - R6: switching to Custom changes nothing by itself

    func testCustomStartsFromTheLayoutItReplaces() {
        XCTAssertEqual(CustomPostingCounts(startingFrom: .balanced),
                       CustomPostingCounts(sunday: 4, monday: 4, wednesday: 4))
        XCTAssertEqual(CustomPostingCounts(startingFrom: .classic),
                       CustomPostingCounts(sunday: 1, monday: 1, wednesday: 10))
        XCTAssertEqual(CustomPostingCounts(startingFrom: .opening),
                       CustomPostingCounts(sunday: 7, monday: 4, wednesday: 4))
    }

    func testSwitchingAnyNamedLayoutToCustomPlansNoWork() {
        let busy = event([.sunday: 12, .monday: 12, .tuesday: 30, .wednesday: 15,
                          .thursday: 60, .friday: 8])
        for preset in PostingPreset.allCases {
            let custom = PostingLayout.custom(CustomPostingCounts(startingFrom: preset))
            XCTAssertEqual(PostingLayoutSwitch.plan(from: .preset(preset), to: custom, in: busy),
                           [:], "\(preset) to its own counts")
        }
    }

    func testTheCustomChoiceCopiesANamedLayoutAndKeepsACustomOne() {
        XCTAssertEqual(PostingLayout.opening.customChoice,
                       .custom(CustomPostingCounts(sunday: 7, monday: 4, wednesday: 4)))
        XCTAssertEqual(PostingLayout.custom(sixSixThirteen).customChoice,
                       .custom(sixSixThirteen))
    }

    // MARK: - Editing counts: a draft, then one Apply

    func testANewDraftHasNothingToApply() {
        XCTAssertFalse(CustomCountsDraft(applied: sixSixThirteen).canApply)
    }

    func testAnEditedDraftCanBeAppliedAndAnEditUndoneCannot() {
        var draft = CustomCountsDraft(applied: sixSixThirteen)
        draft.set(.monday, to: 9)
        XCTAssertTrue(draft.canApply)
        XCTAssertEqual(draft.counts, sixSixThirteen.setting(.monday, to: 9))
        draft.set(.monday, to: 6)
        XCTAssertFalse(draft.canApply, "back where it started, so Apply has nothing to do")
    }

    func testADraftCountIsHeldToOneToTwenty() {
        var draft = CustomCountsDraft(applied: sixSixThirteen)
        draft.set(.wednesday, to: 25)
        draft.set(.sunday, to: 0)
        XCTAssertEqual(draft.counts, CustomPostingCounts(sunday: 1, monday: 6, wednesday: 20))
    }

    func testAnEditIsDroppedWhenTheLayoutLeavesCustomAndComesBackToTheSameCounts() {
        let fours = PostingLayout.custom(CustomPostingCounts(sunday: 4, monday: 4, wednesday: 4))
        var editor = CustomCountsEditor()
        editor.layoutChanged(to: fours)
        editor.set(.sunday, to: 7, on: fours)
        XCTAssertEqual(editor.draft(for: fours)?.canApply, true)

        editor.layoutChanged(to: .preset(.balanced))
        XCTAssertNil(editor.draft(for: .preset(.balanced)), "a named layout has no counts to edit")
        editor.layoutChanged(to: fours)

        XCTAssertEqual(editor.draft(for: fours)?.counts, CustomPostingCounts(sunday: 4, monday: 4, wednesday: 4),
                       "the counts shown are the ones the event posts, not an edit abandoned earlier")
        XCTAssertEqual(editor.draft(for: fours)?.canApply, false)
    }

    func testAnEditIsKeptWhileTheLayoutStaysTheSame() {
        let layout = PostingLayout.custom(sixSixThirteen)
        var editor = CustomCountsEditor()
        editor.layoutChanged(to: layout)
        editor.set(.monday, to: 9, on: layout)
        editor.layoutChanged(to: layout)
        editor.set(.wednesday, to: 12, on: layout)
        XCTAssertEqual(editor.draft(for: layout)?.counts,
                       CustomPostingCounts(sunday: 6, monday: 9, wednesday: 12))
    }

    func testAnEditIsDroppedWhenItIsApplied() {
        let before = PostingLayout.custom(sixSixThirteen)
        let after = PostingLayout.custom(sixSixThirteen.setting(.monday, to: 9))
        var editor = CustomCountsEditor()
        editor.layoutChanged(to: before)
        editor.set(.monday, to: 9, on: before)
        editor.layoutChanged(to: after)
        XCTAssertEqual(editor.draft(for: after)?.applied, sixSixThirteen.setting(.monday, to: 9))
        XCTAssertEqual(editor.draft(for: after)?.canApply, false)
    }

    func testTheAppliedCountsAreSaidOnlyWhileAnEditWaits() {
        let layout = PostingLayout.custom(sixSixThirteen)
        var draft = CustomCountsDraft(applied: sixSixThirteen)
        XCTAssertNil(PostingLayoutCopy.appliedWhileEditing(draft, layout: layout),
                     "the steppers already show the counts in use")
        draft.set(.sunday, to: 7)
        XCTAssertEqual(PostingLayoutCopy.appliedWhileEditing(draft, layout: layout),
                       PostingLayoutCopy.thisEvent(layout))
    }

    // MARK: - R5: one changed count touches one day

    func testChangingOneCountRedrawsOnlyThatDay() {
        let ev = event([.sunday: 8, .monday: 8, .wednesday: 13])
        let plan = PostingLayoutSwitch.plan(
            from: .custom(sixSixThirteen),
            to: .custom(sixSixThirteen.setting(.sunday, to: 7)),
            in: ev)
        XCTAssertEqual(plan, [.sunday: .redrawImages])
    }

    func testAChangeAboveTheCollageCapRedrawsNothing() {
        // Wednesday's collage is its first 10 photos at 13 and at 15, and the
        // carousel is the photos themselves, so there is no image to redraw.
        let ev = event([.sunday: 8, .monday: 8, .wednesday: 15])
        let plan = PostingLayoutSwitch.plan(
            from: .custom(sixSixThirteen),
            to: .custom(sixSixThirteen.setting(.wednesday, to: 15)),
            in: ev)
        XCTAssertEqual(plan, [:])
    }

    func testAChangeAcrossTheCollageCapRedrawsTheCollage() {
        let ev = event([.sunday: 8, .monday: 8, .wednesday: 15])
        let plan = PostingLayoutSwitch.plan(
            from: .custom(sixSixThirteen.setting(.wednesday, to: 8)),
            to: .custom(sixSixThirteen),
            in: ev)
        XCTAssertEqual(plan, [.wednesday: .redrawImages])
    }

    func testChangingACountToOneRebuildsThatDaysPost() {
        let ev = event([.sunday: 8, .monday: 8, .wednesday: 13])
        let plan = PostingLayoutSwitch.plan(
            from: .custom(sixSixThirteen),
            to: .custom(sixSixThirteen.setting(.monday, to: 1)),
            in: ev)
        XCTAssertEqual(plan, [.monday: .rebuildPost])
    }

    func testADayDrawnUnderOtherCountsIsStale() {
        var ev = event([.sunday: 8, .monday: 8, .wednesday: 13],
                       layout: .custom(sixSixThirteen.setting(.sunday, to: 7)))
        ev.recordRenderedLayout(.custom(sixSixThirteen),
                                forDays: ["sunday", "monday", "wednesday"])
        XCTAssertEqual(PostingLayoutSwitch.staleDays(
            in: ev, preset: .custom(sixSixThirteen.setting(.sunday, to: 7))), [.sunday])
    }

    // MARK: - R3: what the pipeline is told

    func testTheCaptionManifestCarriesTheCustomCounts() async throws {
        var ev = event([.wednesday: 13], layout: .custom(sixSixThirteen))
        ev.ocrResult = OCRResult(performers: [])
        let manifest = try await PythonBridge.shared.buildManifest(event: ev)
        XCTAssertEqual(manifest["preset"] as? String, "custom")
        XCTAssertEqual(manifest["custom_counts"] as? [String: Int],
                       ["sunday": 6, "monday": 6, "wednesday": 13])
    }

    func testTheMediaManifestCarriesTheCustomCounts() {
        let ev = event([.wednesday: 13], layout: .custom(sixSixThirteen))
        let manifest = PythonBridge.shared.buildMediaManifest(event: ev)
        XCTAssertEqual(manifest["preset"] as? String, "custom")
        XCTAssertEqual(manifest["custom_counts"] as? [String: Int],
                       ["sunday": 6, "monday": 6, "wednesday": 13])
    }

    func testANamedLayoutsManifestCarriesNoCounts() {
        let ev = event([.wednesday: 4], layout: .balanced)
        let manifest = PythonBridge.shared.buildMediaManifest(event: ev)
        XCTAssertEqual(manifest["preset"] as? String, "balanced")
        XCTAssertNil(manifest["custom_counts"])
    }

    // MARK: - What the collage controls count against

    func testTheCollagePickerTargetsTheCappedCount() {
        let layout = PostingLayout.custom(sixSixThirteen)
        XCTAssertEqual(CollagePhotoSelection.target(preset: layout, day: .wednesday), 10)
        XCTAssertEqual(CollagePhotoSelection.target(preset: layout, day: .sunday), 6)
    }

    func testTheNoteSaysTheCarouselPostsWhatTheCollageLeavesOut() {
        let note = CollagePhotoSelection.extraPhotosNote(
            photoCount: 13, preset: .custom(sixSixThirteen), day: .wednesday)
        XCTAssertEqual(note, "Collage uses the first 10 of 13; the carousel posts all 13. "
                       + "Drag to reorder.")
    }

    func testTheNoteNamesBothCutsWhenMorePhotosAreAssignedThanPosted() {
        let note = CollagePhotoSelection.extraPhotosNote(
            photoCount: 15, preset: .custom(sixSixThirteen), day: .wednesday)
        XCTAssertEqual(note, "Collage uses the first 10 and the carousel the first 13 "
                       + "(15 assigned). Drag to reorder.")
    }

    func testTheLayoutControlsCountTheCollagedPhotos() {
        let thirteen = CollagePhotoSelection.collagedCount(
            assigned: 13, preset: .custom(sixSixThirteen), day: .wednesday)
        XCTAssertEqual(thirteen, 10)
        XCTAssertTrue(CollagePhotoSelection.offersAlternativeLayouts(photoCount: thirteen),
                      "a thirteen photo Wednesday still gets New layout for its collage")
        XCTAssertEqual(CollagePhotoSelection.collagedCount(
            assigned: 12, preset: .classic, day: .wednesday), 10)
        XCTAssertEqual(CollagePhotoSelection.collagedCount(
            assigned: 3, preset: .balanced, day: .sunday), 3)
    }

    @MainActor
    func testTheCaptionReviewEditsTheCollagesPhotosAndPicturesThePostedOnes() {
        var wednesday = PostingDay(day: .wednesday)
        wednesday.photoPaths = photos(13)
        let section = CaptionSection(day: .wednesday, postingDay: wednesday,
                                     postingLayout: .custom(sixSixThirteen),
                                     caption: .constant(DayCaption()),
                                     isExpanded: false, onToggle: {},
                                     onRevise: { _, _ in })
        XCTAssertEqual(section.collagePhotoURLs, Array(photos(13).prefix(10)),
                       "a dragged layout has one cell per collaged photo")
        XCTAssertEqual(section.postedPhotoURLs, photos(13))
    }

    func testTheAltTextLineCountsThePostedPhotosNotEveryAssignedOne() {
        var wednesday = PostingDay(day: .wednesday)
        wednesday.photoPaths = photos(15)
        var caption = DayCaption()
        caption.altTexts = (1...15).map { "Photo \($0)" }
        let section = CaptionSection(day: .wednesday, postingDay: wednesday,
                                     postingLayout: .custom(sixSixThirteen),
                                     caption: .constant(caption),
                                     isExpanded: false, onToggle: {},
                                     onRevise: { _, _ in })
        XCTAssertEqual(section.altTextScope?.contains("there are 15 for 13 photographs"), true,
                       "two of the fifteen descriptions are for photos the carousel does not post: \(section.altTextScope ?? "nil")")
    }

    @MainActor
    func testTheExportDrawsTheLayoutDraggedForTheCollagedPhotos() {
        // The editor saves one cell per collaged photo, so a thirteen photo
        // Wednesday has ten cells, and judged against all thirteen the export
        // would drop the drag and draw a different collage.
        var ev = event([.wednesday: 13], layout: .custom(sixSixThirteen))
        var wednesday = ev.days[DayName.wednesday.rawValue]!
        let dragged = photos(13, DayName.wednesday.rawValue).prefix(10).enumerated().map {
            CollageCell(photoPath: $1.path, x: 0, y: $0 * 180, w: 1080, h: 170)
        }
        wednesday.collageCellOverride = dragged
        ev.days[DayName.wednesday.rawValue] = wednesday

        let noRenderedLayout = URL(fileURLWithPath: "/shoot/no-preview-here.png")
        let cells = ExportManager.collageCells(for: .wednesday, in: ev, previewAt: noRenderedLayout)
        XCTAssertEqual(cells?.map(\.photoPath), dragged.map(\.photoPath))
    }

    func testTheExportRecordNamesACustomLayoutWithItsCounts() throws {
        let folder = FileManager.default.temporaryDirectory
            .appendingPathComponent("custom-manifest-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }

        XCTAssertEqual(ExportManifest.build(folder: folder, preset: .custom(sixSixThirteen),
                                            event: "E").preset, "Custom (6·6·13)")
        XCTAssertEqual(ExportManifest.build(folder: folder, preset: .classic,
                                            event: "E").preset, "classic",
                       "a named layout is recorded as it was before Custom existed")
    }

    @MainActor
    func testTheCollageFingerprintCoversOnlyTheCollagedPhotos() {
        let ev = event([.wednesday: 13], layout: .custom(sixSixThirteen))
        let parts = CollageLayoutLoader.fingerprint(event: ev, day: .wednesday)
            .split(separator: "~")
        XCTAssertEqual(parts.count, 1 + 10, "the day plus one entry per collaged photo")
    }
}

extension PostingLayout {
    /// Every named layout plus Custom layouts that reach a single post, the
    /// collage cap and the carousel limit, for tests that must hold for any
    /// layout an event can have.
    static let examples: [PostingLayout] = PostingPreset.allCases.map(PostingLayout.preset) + [
        .custom(CustomPostingCounts(sunday: 6, monday: 6, wednesday: 13)),
        .custom(CustomPostingCounts(sunday: 1, monday: 20, wednesday: 2)),
    ]
}
