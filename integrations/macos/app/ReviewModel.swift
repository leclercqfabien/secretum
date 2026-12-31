// SPDX-License-Identifier: EUPL-1.2
// Copyright (c) Fabien Leclercq
//
// The review of one document: its text, the values found and the decisions (FR-87, FR-88).
// Nothing is replaced here: `secretum window` finds the values, keeps the decisions in
// review.xlsx, then replaces, checks and exports once macOS has authenticated the person.

import AppKit

// MARK: - Answers of `secretum window`

struct ReviewSection: Decodable {
    let start: Int
    let part: String
}

struct ReviewMark: Decodable {
    let start: Int
    let length: Int
    let code: String
}

struct ReviewValue: Decodable {
    let id: Int
    let category: String
    let code: String
    let value: String
    let occurrences: Int
    let locked: Bool
    let to_decide: Bool
    let decision: String
    let moved: Bool
}

struct ReviewAddition: Decodable {
    let term: String
    let category: String
    let places: [[Int]]
}

struct ReviewContent: Decodable {
    let run: String
    let study: String
    let document: String
    let text: String
    let sections: [ReviewSection]
    let marks: [ReviewMark]
    /// Places of values that a longer one covers.
    let inside: [ReviewMark]
    let items: [ReviewValue]
    let additions: [ReviewAddition]
    // Given by the first step only.
    let in_icloud: Bool?
    let no_pattern: Bool?
    let list_warnings: Int?
}

struct LocatedTerm: Decodable {
    let term: String
    let places: [[Int]]
}

struct KeptDecisions: Decodable {
    let undecided: Int
}

struct GivenUp: Decodable {
    let run: String
}

struct CheckFinding: Decodable, Hashable {
    let category: String
    let part: String
}

struct ReviewTerm: Decodable {
    let category: String
    let forms: [String]
    let ticked: Bool
    let known: String
}

struct ClearTerm: Decodable {
    let category: String
    let term: String
}

struct ReviewResult: Decodable {
    let run: String
    let study: String
    let exported: Bool
    let shown: String
    let findings: [CheckFinding]
    let near_codes: Int
    let list_warnings: Int
    let version: String
    let terms: [ReviewTerm]
    let kept: [ClearTerm]
    let empty: [String]
}

// MARK: - What the person sees and decides

/// One value of the list, beside the text.
struct ReviewLine: Identifiable, Equatable {
    enum State { case undecided, neutralised, clear }

    let id: String
    /// Row of review.xlsx; 0 for a term added by the person.
    let row: Int
    var category: String
    var code: String
    let value: String
    let occurrences: Int
    let locked: Bool
    let toDecide: Bool
    /// The person gave it another family: an added term stands for it in the list.
    var moved = false
    /// What the person decided: "accept", "reject", or nothing.
    var decision: String
    /// Places of an added term, in the text of the document.
    var places: [NSRange] = []

    var isAdded: Bool { row == 0 }

    var state: State {
        if locked || isAdded || decision == "accept" { return .neutralised }
        if decision == "reject" { return .clear }
        return toDecide ? .undecided : .neutralised
    }
}

/// The text to show, with the places of the lines in it.
struct ShownText {
    struct Place {
        let range: NSRange
        let line: String
        let state: ReviewLine.State
    }

    var text = ""
    var headings: [NSRange] = []
    var places: [Place] = []
    /// Places of values that a longer one covers.
    var inside: [Place] = []
}

/// A term proposed for a list of the study, on the last screen.
struct ProposedLine: Identifiable {
    let id = UUID()
    let category: String
    let forms: [String]
    let known: String
    var ticked: Bool
}

@MainActor
final class ReviewModel: ObservableObject {
    @Published private(set) var run = ""
    @Published private(set) var study = ""
    @Published private(set) var document = ""
    @Published private(set) var lines: [ReviewLine] = []
    @Published private(set) var notes: [String] = []
    @Published var selection = Set<String>()
    /// What is selected in the text, to add a term that was not found.
    @Published var selectedText = ""
    @Published var neutralisedView = false
    @Published var problem: String?

    // The result.
    @Published private(set) var result: ReviewResult?
    @Published var terms: [ProposedLine] = []
    @Published var kept: [ProposedLine] = []
    @Published var notApplicable = Set<String>()
    @Published var listsCompleted = false

    private var text: NSString = ""
    private var sections: [ReviewSection] = []
    private var marks: [ReviewMark] = []
    private var inside: [ReviewMark] = []
    @Published private var history: [[ReviewLine]] = []
    private var saving: Task<Void, Never>?
    /// Decisions that review.xlsx does not hold yet.
    private var unsaved = false
    /// The person was told that they could not be kept, and may leave without them.
    private var warned = false

    var undecided: Int { lines.filter { $0.state == .undecided }.count }
    var toDecide: Int { lines.filter(\.toDecide).count }
    var selectedLines: [ReviewLine] { lines.filter { selection.contains($0.id) } }
    var canDecide: Bool { selectedLines.contains { !$0.locked } }
    var listed: [ReviewLine] { lines.filter { !$0.moved } }
    var canUndo: Bool { !history.isEmpty }

    func show(_ content: ReviewContent) {
        saving?.cancel()
        saving = nil
        run = content.run
        study = content.study
        document = content.document
        text = content.text as NSString
        sections = content.sections
        marks = content.marks
        inside = content.inside
        unsaved = false
        warned = false
        let found = content.items.map {
            ReviewLine(
                id: "row-\($0.id)", row: $0.id, category: $0.category, code: $0.code,
                value: $0.value, occurrences: $0.occurrences, locked: $0.locked,
                toDecide: $0.to_decide, moved: $0.moved, decision: $0.decision)
        }
        lines = Self.byFamily(found.filter(\.toDecide)) + Self.byFamily(found.filter { !$0.toDecide })
        lines += content.additions.map { Self.added($0.term, $0.category, $0.places) }
        notes = Self.notes(content)
        history = []
        selection = []
        selectedText = ""
        neutralisedView = false
        problem = nil
        result = nil
        selectNext()
    }

    /// In the order of the families, so that the next decision is the next line of the list.
    /// Inside a family, in the order of the document.
    private static func byFamily(_ lines: [ReviewLine]) -> [ReviewLine] {
        lines.enumerated().sorted { first, second in
            if first.element.category == second.element.category { return first.offset < second.offset }
            return Family.comesBefore(first.element.category, second.element.category)
        }.map(\.element)
    }

    private static func added(_ term: String, _ category: String, _ places: [[Int]]) -> ReviewLine {
        let ranges = places.filter { $0.count == 2 }.map { NSRange(location: $0[0], length: $0[1]) }
        return ReviewLine(
            id: "added-" + StudyModel.key(term), row: 0, category: category, code: "{\(category)}",
            value: term, occurrences: ranges.count, locked: false, toDecide: false,
            decision: "accept", places: ranges)
    }

    private static func notes(_ content: ReviewContent) -> [String] {
        var notes: [String] = []
        if content.no_pattern == true {
            notes.append(tr("This study has no format of participant numbers: they are not detected.",
                            "Cette étude n'a pas de format de numéros de participants : ils ne sont pas détectés."))
        }
        if content.in_icloud == true {
            notes.append(tr("This document is in iCloud: a copy of it is outside your Mac.",
                            "Ce document est dans iCloud : une copie se trouve hors de votre Mac."))
        }
        if let count = content.list_warnings, count > 0 {
            notes.append(tr("\(count) term(s) are both in a denylist and in an allowlist: they are neutralised.",
                            "\(count) terme(s) figurent à la fois dans une liste noire et une liste blanche : ils sont neutralisés."))
        }
        return notes
    }

    // MARK: Decisions

    /// The lines selected are neutralised, or kept in clear text. A term that the person
    /// added and keeps in clear text is simply taken off.
    func decide(neutralise: Bool) {
        guard canDecide else { return }
        history.append(lines)
        let chosen = selection
        for index in lines.indices where chosen.contains(lines[index].id) && !lines[index].locked {
            lines[index].decision = neutralise ? "accept" : "reject"
        }
        if !neutralise {
            let dropped = Set(lines.filter { $0.isAdded && chosen.contains($0.id) }.map { StudyModel.key($0.value) })
            lines.removeAll { $0.isAdded && chosen.contains($0.id) }
            // A value found by Secretum comes back in its own line, in clear text.
            for index in lines.indices where dropped.contains(StudyModel.key(lines[index].value)) {
                lines[index].moved = false
            }
        }
        let last = lines.lastIndex { chosen.contains($0.id) } ?? -1
        selectNext(after: last)
        save()
    }

    func undo() {
        guard let before = history.popLast() else { return }
        lines = before
        save()
    }

    /// The next line without a decision; the selection stays where it is if there is none.
    private func selectNext(after index: Int = -1) {
        let later = lines.indices.filter { $0 > index } + lines.indices.filter { $0 <= index }
        if let next = later.first(where: { lines[$0].state == .undecided }) {
            selection = [lines[next].id]
        }
    }

    /// The term selected in the text is neutralised too, wherever it stands.
    func add(_ category: String) {
        let term = selectedText
        let sent = run
        Task { @MainActor in
            do {
                let found = try await Engine.ask(
                    "locate", ["term": term, "text": self.text as String], as: LocatedTerm.self)
                guard self.run == sent else { return }
                let line = Self.added(found.term, category, found.places)
                guard !self.lines.contains(where: { $0.id == line.id }) else {
                    self.problem = tr("This term is already added.", "Ce terme est déjà ajouté.")
                    return
                }
                self.history.append(self.lines)
                self.lines.append(line)
                self.selection = [line.id]
                self.save()
            } catch let error as EngineError {
                if !error.cancelled { self.problem = error.message }
            } catch {
                self.problem = error.localizedDescription
            }
        }
    }

    /// The lines selected belong to another family. A value found by Secretum is refused in
    /// its family and added in the other one: review.xlsx keeps both (FR-40, FR-87).
    func move(to category: String) {
        let chosen = selectedLines.filter { !$0.locked && $0.category != category }
        guard !chosen.isEmpty else { return }
        let sent = run
        Task { @MainActor in
            do {
                var places: [String: [[Int]]] = [:]
                for line in chosen where !line.isAdded {
                    places[line.id] = try await Engine.ask(
                        "locate", ["term": line.value, "text": self.text as String], as: LocatedTerm.self).places
                }
                guard self.run == sent else { return }
                var changed = self.lines
                var selected = Set<String>()
                for line in chosen {
                    guard let index = changed.firstIndex(where: { $0.id == line.id }) else { continue }
                    if line.isAdded {
                        changed[index].category = category
                        changed[index].code = "{\(category)}"
                        selected.insert(line.id)
                        continue
                    }
                    let added = Self.added(line.value, category, places[line.id] ?? [])
                    changed[index].decision = "reject"
                    changed[index].moved = true
                    changed.removeAll { $0.id == added.id }
                    changed.append(added)
                    selected.insert(added.id)
                }
                self.history.append(self.lines)
                self.lines = changed
                self.selection = selected
                self.save()
            } catch let error as EngineError {
                if !error.cancelled { self.problem = error.message }
            } catch {
                self.problem = error.localizedDescription
            }
        }
    }

    /// What `decide` and `apply` need: every decision, as the window shows it.
    var request: [String: Any] {
        var decisions: [String: String] = [:]
        for line in lines where !line.isAdded && !line.locked {
            decisions[String(line.row)] = line.decision
        }
        let additions = lines.filter(\.isAdded).map { ["term": $0.value, "category": $0.category] }
        return ["run": run, "decisions": decisions, "additions": additions]
    }

    /// Keeps the decisions in review.xlsx a moment after the last one, one request at a time.
    private func save() {
        let previous = saving
        previous?.cancel()
        unsaved = true
        warned = false
        let request = self.request
        saving = Task { @MainActor in
            await previous?.value
            try? await Task.sleep(nanoseconds: 400_000_000)
            guard !Task.isCancelled else { return }
            await self.keep(request)
        }
    }

    private func keep(_ request: [String: Any]) async {
        do {
            _ = try await Engine.ask("decide", request, as: KeptDecisions.self)
            // A decision taken in the meantime has its own request.
            if NSDictionary(dictionary: request).isEqual(to: self.request) { unsaved = false }
        } catch let error as EngineError {
            problem = error.message
        } catch {
            problem = error.localizedDescription
        }
    }

    /// Waits for the request in progress; what was not sent yet is dropped.
    func stopSaving() async {
        saving?.cancel()
        await saving?.value
        saving = nil
    }

    /// Before the review is left: the last decisions are kept. False if they could not be:
    /// the person is told, and leaves without them only by asking again.
    func finishSaving() async -> Bool {
        await stopSaving()
        guard unsaved, !warned else { return true }
        await keep(request)
        guard unsaved else { return true }
        warned = true
        problem = (problem ?? "") + "\n\n" + tr(
            "Your last decisions are not kept. Choose Finish later again to leave without them.",
            "Vos dernières décisions ne sont pas enregistrées. Choisissez de nouveau Terminer plus tard pour quitter sans elles.")
        return false
    }

    // MARK: Text

    /// The text of the document, or the text with the codes. The result is made by
    /// Secretum on the document itself: this view only helps to decide.
    func shownText() -> ShownText {
        var found: [(range: NSRange, line: ReviewLine)] = []
        let byCode = Dictionary(
            lines.filter { !$0.isAdded && !$0.moved }.map { ($0.code, $0) }, uniquingKeysWith: { first, _ in first })
        let added = lines.filter(\.isAdded).flatMap { line in line.places.map { (range: $0, line: line) } }
        found += added
        let taken = IndexSet(added.compactMap { Range<Int>($0.range) }.flatMap { Array($0) })
        for mark in marks {
            guard let line = byCode[mark.code], mark.length > 0 else { continue }
            let range = mark.start..<(mark.start + mark.length)
            if !taken.intersects(integersIn: range) { found.append((NSRange(range), line)) }
        }
        found.sort { $0.range.location < $1.range.location }
        let covered: [Found] = inside.compactMap { mark in
            byCode[mark.code].map { (range: NSRange(location: mark.start, length: mark.length), line: $0) }
        }
        found = ReviewModel.opened(found, covered)

        let shown = NSMutableString()
        var answer = ShownText()
        var position = 0
        var waiting = sections[...]
        func copy(to end: Int) {
            while let section = waiting.first, section.start <= end {
                waiting.removeFirst()
                shown.append(text.substring(with: NSRange(location: position, length: section.start - position)))
                position = section.start
                guard sections.count > 1 else { continue }
                if shown.length > 0 { shown.append("\n") }
                let title = ReviewModel.name(ofPart: section.part)
                answer.headings.append(NSRange(location: shown.length, length: (title as NSString).length))
                shown.append(title + "\n")
            }
            shown.append(text.substring(with: NSRange(location: position, length: end - position)))
            position = end
        }
        for (range, line) in found where range.location >= position && NSMaxRange(range) <= text.length {
            copy(to: range.location)
            let replaced = neutralisedView && line.state == .neutralised
            let piece = replaced ? line.code : text.substring(with: range)
            answer.places.append(
                .init(range: NSRange(location: shown.length, length: (piece as NSString).length),
                      line: line.id, state: line.state))
            // A value inside this one is shown where it stands, or by the code that covers it.
            for inner in covered where inner.line.id != line.id {
                let common = NSIntersectionRange(inner.range, range)
                guard common.length > 0 else { continue }
                let place = replaced
                    ? NSRange(location: shown.length, length: (piece as NSString).length)
                    : NSRange(location: shown.length + common.location - range.location, length: common.length)
                answer.inside.append(.init(range: place, line: inner.line.id, state: inner.line.state))
            }
            shown.append(piece)
            position = NSMaxRange(range)
        }
        copy(to: text.length)
        answer.text = shown as String
        return answer
    }

    private typealias Found = (range: NSRange, line: ReviewLine)

    /// A long value kept in clear text no longer covers the shorter ones that stand in it:
    /// each of them is then replaced, or not, by its own decision.
    private static func opened(_ found: [Found], _ covered: [Found]) -> [Found] {
        found.flatMap { place -> [Found] in
            guard place.line.state == .clear else { return [place] }
            var pieces: [Found] = []
            var position = place.range.location
            let inner = covered.filter {
                $0.line.id != place.line.id && NSIntersectionRange($0.range, place.range) == $0.range
            }
            for one in inner.sorted(by: { $0.range.location < $1.range.location })
            where one.range.location >= position {
                if one.range.location > position {
                    pieces.append((NSRange(location: position, length: one.range.location - position), place.line))
                }
                pieces.append(one)
                position = NSMaxRange(one.range)
            }
            if position < NSMaxRange(place.range) {
                pieces.append((NSRange(location: position, length: NSMaxRange(place.range) - position), place.line))
            }
            return pieces
        }
    }

    /// Where the check found something: a part of the text, with its number, or a member of
    /// the Word or Excel file.
    static func place(_ found: String) -> String {
        let pieces = found.components(separatedBy: ", ")
        let number = pieces.count > 1 ? pieces[1].filter(\.isNumber) : ""
        let part = pieces[0]
        let name: String
        if part == "word/document.xml" || part.hasPrefix("xl/worksheets/") || part == "xl/sharedStrings.xml" {
            name = self.name(ofPart: "body")
        } else if part.hasPrefix("word/") || part.hasPrefix("xl/") || part.hasPrefix("docProps/") {
            let known = ["header", "footer", "footnotes", "endnotes", "comments", "styles", "docProps"]
            let kind = known.first { part.contains($0) } ?? part
            name = self.name(ofPart: kind == "docProps" ? "properties" : kind)
        } else {
            name = self.name(ofPart: part == "file name" ? "file-name" : part)
        }
        return number.isEmpty ? name : name + tr(", no. \(number)", ", n° \(number)")
    }

    static func name(ofPart part: String) -> String {
        switch part {
        case "body", "text", "cells", "formulas": return tr("Text of the document", "Texte du document")
        case "header": return tr("Headers", "En-têtes")
        case "footer": return tr("Footers", "Pieds de page")
        case "footnotes", "endnotes": return tr("Notes", "Notes")
        case "comments": return tr("Comments", "Commentaires")
        case "comment-author", "revision-author": return tr("Authors of comments and changes", "Auteurs des commentaires et des modifications")
        case "properties": return tr("Properties of the file", "Propriétés du fichier")
        case "file-name": return tr("Name of the file", "Nom du fichier")
        case "alt-text": return tr("Descriptions of the pictures", "Descriptions des images")
        case "hyperlink-target": return tr("Addresses of the links", "Adresses des liens")
        case "styles": return tr("Names of the styles", "Noms des styles")
        default: return tr("Other hidden text (\(part))", "Autre texte masqué (\(part))")
        }
    }

    // MARK: Result

    func show(_ result: ReviewResult) {
        self.result = result
        terms = result.terms.map {
            ProposedLine(category: $0.category, forms: $0.forms, known: $0.known, ticked: $0.ticked)
        }
        kept = result.kept.map {
            ProposedLine(category: $0.category, forms: [$0.term], known: "", ticked: false)
        }
        notApplicable = []
        listsCompleted = false
    }

    var completesLists: Bool {
        terms.contains(where: \.ticked) || kept.contains(where: \.ticked) || !notApplicable.isEmpty
    }

    /// The request of `complete` for what is ticked on the last screen.
    var listsRequest: [String: Any] {
        [
            "name": result?.study ?? "",
            "version": result?.version ?? "",
            "terms": terms.filter(\.ticked).map {
                ["category": $0.category, "forms": $0.forms, "known": $0.known] as [String: Any]
            },
            "allowed": kept.filter(\.ticked).flatMap(\.forms),
            "not_applicable": notApplicable.sorted(),
        ]
    }
}
