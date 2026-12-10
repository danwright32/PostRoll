import Foundation

/// The posting layout one event uses: one of the named presets, or Custom with
/// its own Sunday, Monday and Wednesday counts.
///
/// Every question about what a day posts goes through here: its format, how
/// many photos it posts, what kind of post it is, and how many photos its
/// collage takes. Mirrors `postroll/posting_preset.py`, and both are checked
/// against `tests/fixtures/posting_presets.json`.
///
/// A named layout is saved as its plain name, exactly as `PostingPreset` was,
/// so every event saved before Custom existed reads back unchanged. Custom is
/// saved as its three counts.
enum PostingLayout: Hashable, Codable, Sendable {
    case preset(PostingPreset)
    case custom(CustomPostingCounts)

    static let balanced = PostingLayout.preset(.balanced)
    static let classic = PostingLayout.preset(.classic)
    static let opening = PostingLayout.preset(.opening)

    /// The most photos a collage holds. No arrangement the collage renderer has
    /// fits more than 10 landscape photos inside its crop budget, so a day
    /// posting more collages its first 10. `COLLAGE_MAX_PHOTOS` in Python.
    static let collageMaxPhotos = 10

    /// What the manifest calls a Custom layout. Its counts travel beside it as
    /// `custom_counts`.
    static let customWireName = "custom"

    /// The manifest's `preset` value.
    var wireName: String {
        switch self {
        case .preset(let preset): return preset.rawValue
        case .custom: return Self.customWireName
        }
    }

    /// The manifest's `custom_counts` value, nil for a named layout.
    var customCountsWire: [String: Int]? {
        guard case .custom(let counts) = self else { return nil }
        return ["sunday": counts.sunday, "monday": counts.monday,
                "wednesday": counts.wednesday]
    }

    var displayName: String {
        switch self {
        case .preset(let preset): return preset.displayName
        case .custom(let c): return "Custom (\(c.sunday)·\(c.monday)·\(c.wednesday))"
        }
    }

    /// The Custom layout choosing Custom from here selects: this layout when it
    /// is already Custom, else Custom holding the counts it replaces, so the
    /// switch itself changes nothing.
    var customChoice: PostingLayout {
        switch self {
        case .custom: return self
        case .preset(let preset): return .custom(CustomPostingCounts(startingFrom: preset))
        }
    }

    /// One clause describing what this layout posts.
    var explanation: String {
        switch self {
        case .preset(let preset): return preset.explanation
        case .custom(let c):
            func photos(_ n: Int) -> String { n == 1 ? "a single photo" : "\(n) photos" }
            return "Custom posts \(photos(c.sunday)) on Sunday, \(photos(c.monday)) "
                + "on Monday and \(photos(c.wednesday)) on Wednesday"
        }
    }

    /// `(format, photoCount)` for a day the layout governs, nil for the days
    /// it does not (Tuesday, Thursday, Friday).
    func format(for day: DayName) -> (format: DayFormat, count: Int)? {
        switch self {
        case .preset(let preset):
            return preset.format(for: day)
        case .custom(let counts):
            guard let count = counts.count(for: day) else { return nil }
            return (count == 1 ? .single : .collageCarousel, count)
        }
    }

    func isCollageCarousel(_ day: DayName) -> Bool {
        format(for: day)?.format == .collageCarousel
    }

    /// How many of `day`'s assigned photos this layout actually posts (#1010).
    ///
    /// `min(assigned, count)`: a count above the assigned photos changes
    /// nothing. nil for a day no layout governs, meaning "this day's own
    /// handling decides" rather than "zero".
    func effectiveCount(for day: DayName, assigned: Int) -> Int? {
        guard let count = format(for: day)?.count else { return nil }
        return min(assigned, count)
    }

    /// The photos of `day` this layout actually posts, in order (#999).
    ///
    /// Everything that describes the post (alt text, photo tags, the exported
    /// carousel) is about these photos and no others. A day no layout governs
    /// posts everything assigned to it.
    func postedPhotos(_ photoPaths: [URL], on day: DayName) -> [URL] {
        guard let count = effectiveCount(for: day, assigned: photoPaths.count)
        else { return photoPaths }
        return Array(photoPaths.prefix(count))
    }

    /// How many photos `day`'s collage takes: the day's count capped at
    /// `collageMaxPhotos`, nil for a day that makes no collage.
    func collageCount(for day: DayName) -> Int? {
        guard let fmt = format(for: day), fmt.format == .collageCarousel else { return nil }
        return min(fmt.count, Self.collageMaxPhotos)
    }

    /// How many of `day`'s assigned photos its collage actually uses.
    func collageEffectiveCount(for day: DayName, assigned: Int) -> Int? {
        collageCount(for: day).map { min(assigned, $0) }
    }

    /// The photos `day`'s collage is made from: its first `collageCount`,
    /// empty for a day that makes no collage. Every collage control (the cell
    /// editor, the layout gallery, its cache key) works on these.
    func collagePhotos(_ photoPaths: [URL], on day: DayName) -> [URL] {
        guard let count = collageEffectiveCount(for: day, assigned: photoPaths.count)
        else { return [] }
        return Array(photoPaths.prefix(count))
    }

    /// What kind of post `day` is, given how many photos are assigned to it.
    ///
    /// The question that decides whether a layout change needs a PAID caption
    /// rebuild, deliberately not the same as the format: a collage day with
    /// ONE photo is a `feed_photo`, exactly like a single day. Strings because
    /// they are Python's wire values; mirrored by `posting_preset.post_type`.
    func postType(for day: DayName, assigned: Int) -> String {
        if isCollageCarousel(day) && assigned > 1 { return "carousel" }
        if day == .thursday && assigned > 1 { return "scroll_reel" }
        return "feed_photo"
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        if let name = try? container.decode(String.self) {
            guard let preset = PostingPreset(rawValue: name) else {
                throw DecodingError.dataCorruptedError(
                    in: container, debugDescription: "Unknown posting layout \(name)")
            }
            self = .preset(preset)
        } else {
            self = .custom(try container.decode(CustomPostingCounts.self))
        }
    }

    func encode(to encoder: Encoder) throws {
        var container = encoder.singleValueContainer()
        switch self {
        case .preset(let preset): try container.encode(preset.rawValue)
        case .custom(let counts): try container.encode(counts)
        }
    }
}

/// A Custom layout's three counts, each held between 1 and 20 however it was
/// entered or saved.
///
/// Held rather than refused, because a value outside the range can only come
/// from a hand edited file, and refusing it would leave the event unopenable.
/// The pipeline does refuse one, since the app never sends it.
struct CustomPostingCounts: Hashable, Codable, Sendable {
    /// From a single post up to Instagram's carousel limit.
    static let range = 1...20

    let sunday: Int
    let monday: Int
    let wednesday: Int

    init(sunday: Int, monday: Int, wednesday: Int) {
        self.sunday = Self.held(sunday)
        self.monday = Self.held(monday)
        self.wednesday = Self.held(wednesday)
    }

    /// The counts a named layout already posts, so switching an event to
    /// Custom changes nothing until a count is edited.
    init(startingFrom preset: PostingPreset) {
        self.init(sunday: preset.format(for: .sunday)?.count ?? 1,
                  monday: preset.format(for: .monday)?.count ?? 1,
                  wednesday: preset.format(for: .wednesday)?.count ?? 1)
    }

    private enum CodingKeys: String, CodingKey { case sunday, monday, wednesday }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        sunday = Self.held(try c.decode(Int.self, forKey: .sunday))
        monday = Self.held(try c.decode(Int.self, forKey: .monday))
        wednesday = Self.held(try c.decode(Int.self, forKey: .wednesday))
    }

    private static func held(_ value: Int) -> Int {
        min(max(value, range.lowerBound), range.upperBound)
    }

    func count(for day: DayName) -> Int? {
        switch day {
        case .sunday: return sunday
        case .monday: return monday
        case .wednesday: return wednesday
        default: return nil
        }
    }

    /// These counts with `day` set to `value`. A day Custom does not govern is
    /// left as it is.
    func setting(_ day: DayName, to value: Int) -> CustomPostingCounts {
        CustomPostingCounts(sunday: day == .sunday ? value : sunday,
                            monday: day == .monday ? value : monday,
                            wednesday: day == .wednesday ? value : wednesday)
    }
}

/// Custom counts being edited, before one Apply sends them through the layout
/// switch and its confirmation.
struct CustomCountsDraft: Equatable {
    /// The counts the event has now.
    let applied: CustomPostingCounts
    private(set) var counts: CustomPostingCounts

    init(applied: CustomPostingCounts) {
        self.applied = applied
        counts = applied
    }

    /// Held to 1 to 20 by `CustomPostingCounts`.
    mutating func set(_ day: DayName, to value: Int) {
        counts = counts.setting(day, to: value)
    }

    var canApply: Bool { counts != applied }
}

/// The Custom counts editor's state as the event's layout changes under it.
///
/// Any change to the layout drops an edit not yet applied. Matching the edit
/// to the counts alone is not enough: Custom, then Balanced, then Custom again
/// lands on the same counts, and an edit abandoned on the first visit would
/// come back as if it were what the event posts.
struct CustomCountsEditor: Equatable {
    private var edited: CustomCountsDraft?
    private var editedOn: PostingLayout?

    /// The counts to show for `layout`, or nil when it is a named layout.
    func draft(for layout: PostingLayout) -> CustomCountsDraft? {
        guard case .custom(let applied) = layout else { return nil }
        if let edited, editedOn == layout { return edited }
        return CustomCountsDraft(applied: applied)
    }

    mutating func set(_ day: DayName, to value: Int, on layout: PostingLayout) {
        guard var next = draft(for: layout) else { return }
        next.set(day, to: value)
        edited = next
        editedOn = layout
    }

    mutating func layoutChanged(to layout: PostingLayout) {
        guard layout != editedOn else { return }
        edited = nil
        editedOn = nil
    }
}
