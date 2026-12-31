// SPDX-License-Identifier: EUPL-1.2
// Copyright (c) Fabien Leclercq
//
// What the window of the studies knows, and what the person can do in it (FR-84 to FR-86).
// Nothing is written before the last step, which macOS confirms with Touch ID.

import AppKit
import UniformTypeIdentifiers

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

    static func name(_ id: String) -> String { all.first { $0.id == id }?.name ?? id }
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

    enum Screen { case home, documents, terms, saved }

    @Published var installs = false
    @Published var screen = Screen.home
    @Published var busy = ""
    @Published var problem: String?

    @Published private(set) var studies: [StudyItem] = []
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
        if !installs { refresh() }
    }

    func refresh() {
        work("") {
            let list = try await Engine.ask("studies", as: StudyList.self)
            self.studies = list.studies
            self.setAside = list.set_aside
            self.notice = list.notice
        }
    }

    func newStudy(from files: [URL] = []) {
        clear()
        add(files)
        screen = .documents
    }

    /// Documents opened with the application. A study being written is not lost.
    func open(_ files: [URL]) {
        guard !files.isEmpty else { return }
        if screen == .documents { add(files) } else if screen != .terms { newStudy(from: files) } else {
            problem = tr("Finish or cancel the study shown first, then open the document again.",
                         "Terminez ou annulez d'abord l'étude affichée, puis rouvrez le document.")
        }
    }

    func complete(_ study: StudyItem) {
        clear()
        work(tr("Opening the study…", "Ouverture de l'étude…")) {
            let details = try await Engine.ask("study", ["name": study.name], as: StudyDetails.self)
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

    private func clear() {
        name = ""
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
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = true
        panel.canChooseDirectories = false
        panel.allowedContentTypes = Self.types.compactMap { UTType(filenameExtension: $0) }
        panel.prompt = tr("Add", "Ajouter")
        if panel.runModal() == .OK { add(panel.urls) }
    }

    func add(_ files: [URL]) {
        let accepted = files.filter { Self.types.contains($0.pathExtension.lowercased()) }
        if accepted.count < files.count {
            problem = tr("Secretum reads Word, Excel, CSV and text documents. Export the others to one of these formats.",
                         "Secretum lit les documents Word, Excel, CSV et texte. Exportez les autres dans l'un de ces formats.")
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

    private static func key(_ form: String) -> String {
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

    func showInFinder() {
        // The folder of the data is in the settings of Secretum, not in the window.
        guard let document = documents.first else { return }
        NSWorkspace.shared.activateFileViewerSelecting([document])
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
