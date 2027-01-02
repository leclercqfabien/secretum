// SPDX-License-Identifier: EUPL-1.2
// Copyright (c) Fabien Leclercq
//
// What the window knows, and what the person can do in it (FR-84 to FR-88).
// Nothing is written before the last step, which macOS confirms with Touch ID.

import AppKit
import UniformTypeIdentifiers

/// A Finder window with the file at *path* selected, in front of the others. After the request
/// of macOS (Touch ID), Secretum may no longer be the active application: macOS then leaves
/// the Finder behind. Secretum takes the front again, then gives it to the Finder.
@MainActor
func showInFinder(_ path: String) {
    NSApp.activate()
    Task { @MainActor in
        try? await Task.sleep(nanoseconds: 300_000_000)
        NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: path)])
        guard let finder = NSRunningApplication.runningApplications(
            withBundleIdentifier: "com.apple.finder").first
        else { return }
        NSApp.yieldActivation(to: finder)
        _ = finder.activate(from: .current, options: [])
    }
}

/// One family of the denylist, as in FR-84.
struct Family: Identifiable, Hashable {
    let id: String
    let name: String

    static let all = [
        Family(id: "SPONSOR", name: tr("Sponsor", "Promoteur")),
        Family(id: "CRO", name: "CRO"),
        Family(id: "VENDOR", name: tr("Service providers", "Prestataires")),
        Family(id: "PRODUCT", name: tr("Products", "Produits")),
        Family(id: "STUDY", name: tr("Study", "Étude")),
        Family(id: "SITE", name: tr("Sites", "Sites")),
        Family(id: "INVESTIGATOR", name: tr("Investigators", "Investigateurs")),
        Family(id: "PERSON", name: tr("Other persons", "Autres personnes")),
        Family(id: "LOCATION", name: tr("Towns and places", "Villes et lieux")),
        Family(id: "TERM", name: tr("Other terms", "Autres termes")),
    ]

    /// Values found by their format: never terms of a list (FR-88).
    private static let others = [
        "PATIENT": tr("Participant", "Participant"), "DATE": "Date",
        "EMAIL": tr("E-mail address", "Adresse électronique"), "PHONE": tr("Telephone", "Téléphone"),
        "NIR": tr("Social security number", "Numéro de sécurité sociale"),
        "ADDRESS": tr("Address", "Adresse"), "POSTCODE": tr("Postcode", "Code postal"),
        "ID": tr("Identifier", "Identifiant"), "INITIALS": tr("Initials", "Initiales"),
    ]

    static func name(_ id: String) -> String { all.first { $0.id == id }?.name ?? others[id] ?? id }

    /// The order of the families in the review: those of the lists, then the formats by name.
    static func comesBefore(_ first: String, _ second: String) -> Bool {
        let ranks = [first, second].map { id in all.firstIndex { $0.id == id } ?? all.count }
        if ranks[0] != ranks[1] { return ranks[0] < ranks[1] }
        return ranks[0] == all.count && name(first).localizedCompare(name(second)) == .orderedAscending
    }
}

/// One line: a term with its other spellings.
struct TermRow: Identifiable {
    let id = UUID()
    var family: String
    var forms: [String]
    var ticked = true
    var occurrences = 0
    var before = ""
    var shown = ""
    var after = ""
    /// The code of a term that the study already has: this line does not change.
    var code = ""
    /// The term of the study that these spellings complete.
    var completes = ""

    var isListed: Bool { !code.isEmpty }
}

@MainActor
final class StudyModel: ObservableObject {
    static let shared = StudyModel()

    enum Screen { case home, documents, terms, saved, chooseStudy, review, result, chooseRun, restored, checked }
    enum Purpose { case neutralise, restore, check }

    @Published var installs = false
    @Published var screen = Screen.home
    @Published var busy = ""
    @Published var problem: String?

    @Published private(set) var studies: [StudyItem] = []
    @Published private(set) var reviews: [WaitingReview] = []

    /// The document to neutralise, while its study is chosen or created.
    @Published private(set) var toNeutralise: URL?
    let review = ReviewModel()

    /// What is done with this document; a document to restore or to check, and the answer.
    @Published private(set) var purpose = Purpose.neutralise
    @Published private(set) var runs: [RestorableRun] = []
    @Published private(set) var restored: RestoreAnswer?
    @Published private(set) var checked: CheckAnswer?

    var documentName: String { toNeutralise?.lastPathComponent ?? "" }
    @Published private(set) var setAside = 0
    @Published private(set) var notice = ""

    // The study being created or completed.
    @Published var name = ""
    @Published var documents: [URL] = []
    @Published var sitesInFrance = true
    @Published var pattern = ""
    @Published private(set) var patternExample = ""
    @Published var rows: [TermRow] = []
    @Published var family = "SPONSOR"
    @Published var selection = Set<UUID>()
    @Published private(set) var savedTerms = 0
    /// Version of the list being completed; empty for a new study.
    @Published private(set) var version = ""

    var completes: Bool { !version.isEmpty }
    var toSave: [TermRow] { rows.filter { $0.ticked && !$0.isListed } }

    static let types = ["docx", "xlsx", "csv", "txt", "md"]

    // MARK: Home

    func start() {
        installs = !FileManager.default.isExecutableFile(atPath: Engine.command)
        if !installs { refresh(thenOpen: Self.reviewToOpen()) }
    }

    /// `Secretum --review RUN` opens a review that waits.
    private static func reviewToOpen() -> String? {
        let arguments = CommandLine.arguments
        guard let option = arguments.firstIndex(of: "--review"), option + 1 < arguments.count else { return nil }
        return arguments[option + 1]
    }

    func refresh(thenOpen run: String? = nil) {
        work("") {
            let list = try await Engine.ask("studies", as: StudyList.self)
            self.studies = list.studies
            self.reviews = list.reviews
            self.setAside = list.set_aside
            self.notice = list.notice
            if let run { try await self.show(run) }
        }
    }

    func newStudy(from files: [URL] = []) {
        clear()
        add(files)
        screen = .documents
    }

    /// A document opened with the application, or dropped on the home screen, is to be
    /// neutralised (FR-87), unless another *purpose* was chosen (FR-90). Work in progress
    /// is not lost.
    func open(_ files: [URL], to purpose: Purpose = .neutralise) {
        guard let file = files.first else { return }
        switch screen {
        case .documents, .terms, .review:
            problem = tr("Finish or leave what is shown first, then open the document again.",
                         "Terminez ou quittez d'abord ce qui est affiché, puis rouvrez le document.")
        case .home, .saved, .chooseStudy, .result, .chooseRun, .restored, .checked:
            if files.count > 1 {
                problem = tr("One document at a time.", "Un seul document à la fois.")
            } else if !Self.types.contains(file.pathExtension.lowercased()) {
                problem = Self.formats
            } else {
                clear()
                toNeutralise = file
                self.purpose = purpose
                if purpose == .neutralise {
                    screen = .chooseStudy
                    refresh()
                } else {
                    openOther(file)
                }
            }
        }
    }

    func chooseDocument(to purpose: Purpose) {
        let prompt: String
        switch purpose {
        case .neutralise: prompt = tr("Neutralise", "Neutraliser")
        case .restore: prompt = tr("Restore", "Rétablir")
        case .check: prompt = tr("Check", "Contrôler")
        }
        let panel = documentPanel(several: false, prompt: prompt)
        if panel.runModal() == .OK { open(panel.urls, to: purpose) }
    }

    // MARK: A document to restore or to check (FR-90)

    /// Asks only what the name of the document does not say: its run, or its study.
    private func openOther(_ file: URL) {
        let purpose = self.purpose
        work(tr("Reading the document…", "Lecture du document…")) {
            let origin = try await Engine.ask("document", ["file": file.path], as: DocumentOrigin.self)
            if purpose == .restore {
                if !origin.run.isEmpty {
                    try await self.askToRestore(file, from: origin.run)
                } else if origin.runs.isEmpty {
                    self.problem = tr("No document can be restored: none was neutralised on this Mac, or their values were deleted.",
                                      "Aucun document ne peut être rétabli : aucun n'a été neutralisé sur ce Mac, ou leurs valeurs ont été supprimées.")
                } else {
                    self.runs = origin.runs
                    self.screen = .chooseRun
                }
            } else if origin.checked_as_run {
                try await self.askToCheck(file, study: "")
            } else {
                self.studies = try await Engine.ask("studies", as: StudyList.self).studies
                self.screen = .chooseStudy
            }
        }
    }

    func restore(from run: String) {
        guard let file = toNeutralise else { return }
        work(tr("Waiting for your confirmation…", "En attente de votre confirmation…")) {
            try await self.askToRestore(file, from: run)
        }
    }

    private func askToRestore(_ file: URL, from run: String) async throws {
        busy = tr("Confirm with Touch ID to restore the document.", "Confirmez avec Touch ID pour rétablir le document.")
        let answer = try await Engine.ask("restore", ["file": file.path, "run": run], as: RestoreAnswer.self)
        restored = answer
        screen = .restored
        showInFinder(answer.shown)
    }

    func check(with study: String) {
        guard let file = toNeutralise else { return }
        work(" ") { try await self.askToCheck(file, study: study) }
    }

    private func askToCheck(_ file: URL, study: String) async throws {
        busy = tr("Checking the document, on your Mac only. This can take a minute.",
                  "Contrôle du document, sur votre Mac seulement. Cela peut prendre une minute.")
        checked = try await Engine.ask("check", ["file": file.path, "study": study], as: CheckAnswer.self)
        screen = .checked
    }

    /// Something was found in the document checked: it is neutralised with the same study.
    func neutraliseChecked() {
        guard let study = checked?.study else { return }
        purpose = .neutralise
        neutralise(in: study)
    }

    /// The study does not exist yet: it is created from this document, then used for it.
    func newStudyForDocument() {
        guard let document = toNeutralise else { return }
        newStudy(from: [document])
        toNeutralise = document
    }

    // MARK: Review of a document

    func neutralise(in study: String) {
        guard let document = toNeutralise else { return }
        work(tr("Reading the document, on your Mac only. This can take a minute.",
                "Lecture du document, sur votre Mac seulement. Cela peut prendre une minute.")) {
            let content = try await Engine.ask(
                "neutralise", ["file": document.path, "study": study], as: ReviewContent.self)
            self.review.show(content)
            self.screen = .review
        }
    }

    func resume(_ waiting: WaitingReview) {
        work(tr("Opening the review…", "Ouverture de la relecture…")) { try await self.show(waiting.run) }
    }

    private func show(_ run: String) async throws {
        review.show(try await Engine.ask("review", ["run": run], as: ReviewContent.self))
        screen = .review
    }

    /// A review out of date: a new one starts, from the copy of its document.
    func neutraliseAgain(_ waiting: WaitingReview) {
        guard let copy = waiting.copy, !copy.isEmpty else { return }
        clear()
        toNeutralise = URL(fileURLWithPath: copy)
        purpose = .neutralise
        neutralise(in: waiting.study)
    }

    func giveUp(_ waiting: WaitingReview) {
        work(tr("Waiting for your confirmation…", "En attente de votre confirmation…")) {
            _ = try await Engine.ask("discard", ["run": waiting.run], as: GivenUp.self)
            self.reviews.removeAll { $0.run == waiting.run }
        }
    }

    /// The review waits on the home screen, with the decisions already taken.
    func leaveReview() {
        work(" ") {
            // The last decisions could not be kept: the review stays open and says so.
            guard await self.review.finishSaving() else { return }
            self.clear()
            self.screen = .home
            self.refreshSoon()
        }
    }

    /// The file was checked but could not be exported: only the export is done again.
    func export(_ waiting: WaitingReview) {
        work(tr("Waiting for your confirmation…", "En attente de votre confirmation…")) {
            self.show(try await Engine.ask("apply", ["run": waiting.run], as: ReviewResult.self))
        }
    }

    func applyReview() {
        work(tr("Confirm with Touch ID. Secretum then neutralises the document and checks it.",
                "Confirmez avec Touch ID. Secretum neutralise ensuite le document et le contrôle.")) {
            guard await self.review.finishSaving() else { return }
            let result = try await Engine.ask("apply", self.review.request, as: ReviewResult.self)
            self.show(result)
        }
    }

    /// The Finder shows the exported file at once; the lists can still be completed here.
    private func show(_ result: ReviewResult) {
        review.show(result)
        screen = .result
        if result.exported {
            showInFinder(result.shown)
        }
    }

    /// Adds what is ticked on the last screen to the lists of the study (FR-88).
    func completeLists() {
        work(tr("Waiting for your confirmation…", "En attente de votre confirmation…")) {
            _ = try await Engine.ask("complete", self.review.listsRequest, as: Saved.self)
            self.review.listsCompleted = true
        }
    }

    func completeAfterReview() {
        // The study may be younger than the list of the home screen.
        if let name = review.result?.study { complete(name) }
    }

    /// Once the action in progress has ended: only one runs at a time.
    private func refreshSoon() {
        Task { @MainActor in self.refresh() }
    }

    func complete(_ study: String) {
        clear()
        work(tr("Opening the study…", "Ouverture de l'étude…")) {
            let details = try await Engine.ask("study", ["name": study], as: StudyDetails.self)
            self.name = details.name
            self.version = details.version
            self.pattern = details.participant_pattern
            self.sitesInFrance = details.sites_in_france
            self.rows = details.terms.map {
                TermRow(family: $0.category, forms: $0.forms, code: $0.code)
            }
            self.screen = .documents
        }
    }

    func cancel() {
        clear()
        screen = .home
        refresh()
    }

    /// The last click on a file produced: the Finder shows it, also when it was already shown
    /// after Touch ID. The person may have gone back to the window since then.
    func finish(showing path: String) {
        cancel()
        showInFinder(path)
    }

    private func clear() {
        name = ""
        toNeutralise = nil
        purpose = .neutralise
        runs = []
        restored = nil
        checked = nil
        documents = []
        sitesInFrance = true
        pattern = ""
        patternExample = ""
        rows = []
        family = "SPONSOR"
        selection = []
        version = ""
        problem = nil
    }

    // MARK: Documents

    func chooseDocuments() {
        let panel = documentPanel(several: true, prompt: tr("Add", "Ajouter"))
        if panel.runModal() == .OK { add(panel.urls) }
    }

    private func documentPanel(several: Bool, prompt: String) -> NSOpenPanel {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = several
        panel.canChooseDirectories = false
        panel.allowedContentTypes = Self.types.compactMap { UTType(filenameExtension: $0) }
        panel.prompt = prompt
        return panel
    }

    private static var formats: String {
        tr("Secretum reads Word, Excel, CSV and text documents. Export the others to one of these formats.",
           "Secretum lit les documents Word, Excel, CSV et texte. Exportez les autres dans l'un de ces formats.")
    }

    func add(_ files: [URL]) {
        let accepted = files.filter { Self.types.contains($0.pathExtension.lowercased()) }
        if accepted.count < files.count {
            problem = Self.formats
        }
        documents += accepted.filter { !documents.contains($0) }
    }

    func findTerms() {
        name = name.trimmingCharacters(in: .whitespaces)
        var request: [String: Any] = [
            "files": documents.map(\.path), "sites_in_france": sitesInFrance,
        ]
        request[completes ? "study" : "new_name"] = name
        let message = documents.isEmpty ? "" : tr(
            "Reading the documents, on your Mac only. This can take a minute.",
            "Lecture des documents, sur votre Mac seulement. Cela peut prendre une minute.")
        work(message) {
            let found = try await Engine.ask("propose", request, as: ProposedTerms.self)
            // The lines typed or listed are kept; those of an earlier reading are replaced.
            self.rows.removeAll { $0.occurrences > 0 }
            self.rows += found.terms.map {
                TermRow(
                    family: $0.category, forms: $0.forms, ticked: $0.ticked,
                    occurrences: max($0.occurrences, 1), before: $0.before, shown: $0.shown,
                    after: $0.after, completes: $0.known)
            }
            if self.pattern.isEmpty { self.pattern = found.participant_pattern }
            self.patternExample = found.participant_example
            self.family = self.rows.first { !$0.isListed }?.family ?? "SPONSOR"
            self.selection = []
            self.screen = .terms
        }
    }

    // MARK: Terms

    var selected: [TermRow] { rows.filter { selection.contains($0.id) } }
    /// The lines selected that can change: those of the list stay as they are.
    var canChange: Bool { !selected.isEmpty && !selected.contains(where: \.isListed) }
    var canGroup: Bool {
        let listed = selected.filter(\.isListed).count
        return selected.count > 1 && listed <= 1
    }
    var canSeparate: Bool { selected.count == 1 && canChange && selected[0].forms.count > 1 }

    func tick(_ ids: Set<UUID>, _ value: Bool) {
        for index in rows.indices where ids.contains(rows[index].id) && !rows[index].isListed {
            rows[index].ticked = value
        }
    }

    /// The lines selected name the same thing: one line, so one code.
    func group() {
        guard canGroup else { return }
        let lines = selected
        if let listed = lines.first(where: \.isListed) {
            for index in rows.indices where selection.contains(rows[index].id) && !rows[index].isListed {
                rows[index].completes = listed.forms[0]
                rows[index].family = listed.family
                rows[index].ticked = true
            }
        } else if let first = rows.firstIndex(where: { $0.id == lines[0].id }) {
            for form in lines.dropFirst().flatMap(\.forms) where !rows[first].forms.contains(form) {
                rows[first].forms.append(form)
            }
            rows[first].occurrences = lines.map(\.occurrences).reduce(0, +)
            rows[first].completes = lines.map(\.completes).first { !$0.isEmpty } ?? ""
            rows[first].ticked = true
            let others = Set(lines.dropFirst().map(\.id))
            rows.removeAll { others.contains($0.id) }
        }
        selection = [lines[0].id]
    }

    /// The spellings name different things: one line and one code for each.
    func separate() {
        guard canSeparate, let index = rows.firstIndex(where: { $0.id == selected[0].id }) else { return }
        let line = rows[index]
        rows.replaceSubrange(index...index, with: line.forms.map { form in
            TermRow(
                family: line.family, forms: [form], ticked: line.ticked,
                occurrences: line.occurrences, before: line.before, shown: line.shown,
                after: line.after)
        })
        selection = []
    }

    func move(to family: String) {
        for index in rows.indices where selection.contains(rows[index].id) && !rows[index].isListed {
            rows[index].family = family
            rows[index].completes = ""
        }
        self.family = family
    }

    /// Writes what the person typed: a new line, or the line `id` corrected.
    func write(_ typed: [String], in family: String, replacing id: UUID?) {
        guard !typed.isEmpty else { return }
        if let index = rows.firstIndex(where: { $0.id == id }) {
            rows[index].forms = typed
            rows[index].family = family
            rows[index].ticked = true
        } else {
            rows.append(TermRow(family: family, forms: typed))
        }
        self.family = family
    }

    // MARK: Save

    /// A spelling that stands on two lines to save. Only the window can name it: the
    /// messages of Secretum never quote a term (SR-04).
    private var repeated: String? {
        var seen = Set<String>()
        for row in rows where row.ticked || row.isListed {
            let own = Set(row.forms.map(Self.key))
            if let form = row.forms.first(where: { seen.contains(Self.key($0)) }) { return form }
            seen.formUnion(own)
        }
        return nil
    }

    static func key(_ form: String) -> String {
        form.folding(options: [.caseInsensitive, .diacriticInsensitive], locale: nil)
            .split(whereSeparator: \.isWhitespace).joined(separator: " ")
    }

    func save() {
        if let repeated {
            problem = tr("“\(repeated)” is on two lines. Untick one of them, or group them.",
                         "« \(repeated) » figure sur deux lignes. Décochez l'une d'elles, ou regroupez-les.")
            return
        }
        let request: [String: Any] = [
            "name": name,
            "version": version,
            "participant_pattern": pattern,
            "sites_in_france": sitesInFrance,
            "terms": toSave.map {
                ["category": $0.family, "forms": $0.forms, "known": $0.completes] as [String: Any]
            },
        ]
        let action = completes ? "complete" : "create"
        work(tr("Waiting for your confirmation…", "En attente de votre confirmation…")) {
            _ = try await Engine.ask(action, request, as: Saved.self)
            self.savedTerms = self.toSave.count
            self.screen = .saved
        }
    }

    // MARK: -

    private func work(_ message: String, _ action: @escaping @MainActor () async throws -> Void) {
        guard busy.isEmpty else { return }
        busy = message.isEmpty ? " " : message
        problem = nil
        Task { @MainActor in
            defer { self.busy = "" }
            do {
                try await action()
            } catch let error as EngineError {
                if error.outdated { self.installs = true } else if !error.cancelled {
                    self.problem = error.message
                }
            } catch {
                self.problem = error.localizedDescription
            }
        }
    }
}
