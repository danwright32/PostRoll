import XCTest

/// How one tag on one photo is read (#1668).
///
/// Mirrors `tests/test_photo_tag_reading.py`. Both read
/// `tests/fixtures/photo_tag_reading.json`, which states every case once.
final class PhotoTagReadingTests: XCTestCase {

    private struct Fixture: Decodable {
        struct Case: Decodable {
            let value: String
            let reads: String
            let credit: String
            let why: String
        }
        let cases: [Case]
    }

    private func loadCases() throws -> [Fixture.Case] {
        try JSONDecoder().decode(
            Fixture.self,
            from: try RepoFixture.data("tests/fixtures/photo_tag_reading.json")).cases
    }

    private func described(_ credit: TypedCredit) -> (reads: String, credit: String) {
        switch credit {
        case .mention(let handle): return ("mention", handle)
        case .name(let words):     return ("name", words)
        case .nothing:             return ("nothing", "")
        }
    }

    func testTheSharedCasesCarryEveryAnswer() throws {
        let answers = Set(try loadCases().map(\.reads))
        XCTAssertEqual(answers, ["mention", "name", "nothing"],
                       "the shared cases only ever answer \(answers.sorted()), so a reading "
                       + "that never gives one of the three would still satisfy them")
    }

    func testEverySharedCase() throws {
        for shared in try loadCases() {
            let got = described(TypedCredit.read(shared.value, typedInto: .photoTag))
            XCTAssertEqual(got.reads, shared.reads,
                           "'\(shared.value)' on a photo: \(shared.why)")
            XCTAssertEqual(got.credit, shared.credit,
                           "'\(shared.value)' on a photo is credited as the wrong text")
        }
    }

    func testABareWordInAHandleListIsStillAHandle() {
        // The day's handle list is a different field with a different
        // spelling: it is written the way the event's own is, as bare names.
        XCTAssertEqual(TypedCredit.read("dciny", typedInto: .handleList), .mention("@dciny"))
    }

    func testAProfileLinkInAHandleListIsMentionedByItsUsername() {
        XCTAssertEqual(TypedCredit.read("instagram.com/someone", typedInto: .handleList),
                       .mention("@someone"),
                       "the caption was handed the whole link with an @ in front of it")
    }

    func testAOneWordNameTaggedOnAPhotoIsCreditedByNameAndNeverMentioned() {
        var day = PostingDay(day: .wednesday)
        let photo = URL(fileURLWithPath: "/photos/a.jpg")
        day.photoPaths = [photo]
        day.photoTags = [photo.absoluteString: ["Examplaholics", "@asinger"]]
        var event = Event(name: "Test Show", org: "Org", venue: "Hall",
                          date: Date(timeIntervalSince1970: 0), shootType: .fullShow)
        event.days["wednesday"] = day

        let credits = CaptionCreditInputs.forDay(day, event: event)

        XCTAssertEqual(credits.names, ["Examplaholics"])
        XCTAssertEqual(credits.handles, ["@asinger"],
                       "a name with no @ was handed to the caption as an account to mention")
    }
}
