// SPDX-License-Identifier: EUPL-1.2
// Copyright (c) Fabien Leclercq
//
// The screens of a document: its study, the review of the values, the result (FR-87, FR-88).

import AppKit
import SwiftUI
import UniformTypeIdentifiers

/// The document is known; the person says to which study it belongs.
struct ChooseStudyView: View {
    @ObservedObject var model: StudyModel
    @State private var chosen: String?

    private var readable: [StudyItem] { model.studies.filter(\.readable) }
    private var checks: Bool { model.purpose == .check }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            VStack(alignment: .leading, spacing: 12) {
                Text(checks ? tr("Check \(model.documentName)", "Contrôler \(model.documentName)")
                            : tr("Neutralise \(model.documentName)", "Neutraliser \(model.documentName)"))
                    .font(.title.bold()).lineLimit(2).truncationMode(.middle)
                Text(tr("Choose the study of this document. Its lists say what is always neutralised.",
                        "Choisissez l'étude de ce document. Ses listes disent ce qui est toujours neutralisé."))
                    .foregroundStyle(.secondary)
                List(readable, selection: $chosen) { study in
                    HStack {
                        Text(study.name).font(.headline)
                        Spacer()
                        Text(tr("\(study.count) term(s)", "\(study.count) terme(s)")).foregroundStyle(.secondary)
                    }
                    .padding(.vertical, 4)
                }
                if !checks {
                    Button(tr("New study…", "Nouvelle étude…")) { model.newStudyForDocument() }
                }
            }
            .padding(24)
            Footer(note: tr("Nothing leaves your Mac.", "Rien ne quitte votre Mac.")) {
                Button(tr("Cancel", "Annuler")) { model.cancel() }.keyboardShortcut(.cancelAction)
                Button(checks ? tr("Check the document", "Contrôler le document")
                              : tr("Find what to neutralise", "Chercher ce qu'il faut neutraliser")) {
                    guard let chosen else { return }
                    if checks { model.check(with: chosen) } else { model.neutralise(in: chosen) }
                }
                .keyboardShortcut(.defaultAction)
                .disabled(chosen == nil)
            }
        }
        .onAppear { if readable.count == 1 { chosen = readable[0].name } }
    }
}

struct ReviewView: View {
    @ObservedObject var model: StudyModel
    @ObservedObject var review: ReviewModel
    @Environment(\.isEnabled) private var enabled

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            header
            Divider()
            HSplitView {
                DocumentText(review: review)
                    .frame(minWidth: 340, maxWidth: .infinity, maxHeight: .infinity)
                decisions
                    .frame(minWidth: 320, idealWidth: 380, maxWidth: 520, maxHeight: .infinity)
            }
            Footer(note: tr("No file is made before Apply with Touch ID.",
                                     "Aucun fichier n'est produit avant « Appliquer avec Touch ID ».")) {
                Button(tr("Finish later", "Terminer plus tard")) { model.leaveReview() }
                Button(tr("Apply with Touch ID", "Appliquer avec Touch ID")) { model.applyReview() }
                    .buttonStyle(.borderedProminent)
                    .disabled(review.undecided > 0)
            }
        }
        .alert(
            tr("Secretum could not go on", "Secretum n'a pas pu continuer"),
            isPresented: Binding(
                get: { review.problem != nil }, set: { if !$0 { review.problem = nil } })
        ) {
            Button("OK") {}
        } message: {
            Text(review.problem ?? "")
        }
    }

    private var header: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                VStack(alignment: .leading, spacing: 2) {
                    Text(review.document).font(.title2.bold()).lineLimit(1).truncationMode(.middle)
                    Text(review.study).foregroundStyle(.secondary)
                }
                Spacer()
                Picker(tr("Text shown", "Texte affiché"), selection: $review.neutralisedView) {
                    Text(tr("Original document", "Document d'origine")).tag(false)
                    Text(tr("Neutralised document", "Document neutralisé")).tag(true)
                }
                .pickerStyle(.segmented)
                .labelsHidden()
                .fixedSize()
            }
            ForEach(review.notes, id: \.self) { note in
                Label(note, systemImage: "exclamationmark.triangle").font(.callout)
            }
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 12)
    }

    private var decisions: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(progress).font(.headline)
            ProgressView(
                value: Double(review.toDecide - review.undecided), total: Double(max(review.toDecide, 1)))
            HStack {
                Button(tr("Neutralise (N)", "Neutraliser (N)")) { review.decide(neutralise: true) }
                    .disabled(!review.canDecide)
                Button(tr("Keep in clear (K)", "Garder en clair (G)")) { review.decide(neutralise: false) }
                    .disabled(!review.canDecide)
                Button(tr("Undo", "Annuler")) { review.undo() }
                    .keyboardShortcut("z")
                    .disabled(!review.canUndo)
            }
            .background(DecisionKeys(review: review, enabled: enabled))
            Menu(tr("Neutralise the selected text as…", "Neutraliser le texte sélectionné comme…")) {
                ForEach(Family.all) { family in
                    Button(family.name) { review.add(family.id) }
                }
            }
            .disabled(review.selectedText.isEmpty)
            Menu(tr("Change the family of the lines selected…", "Changer la famille des lignes choisies…")) {
                ForEach(Family.all) { family in
                    Button(family.name) { review.move(to: family.id) }
                }
            }
            .disabled(!review.canDecide)
            Text(tr("A term is missing? Select it in the text, then use this menu.",
                    "Un terme manque ? Sélectionnez-le dans le texte, puis utilisez ce menu."))
                .font(.callout).foregroundStyle(.secondary)
            List(selection: $review.selection) {
                families(tr("To decide", "À décider"), review.listed.filter(\.toDecide))
                section(tr("Added", "Ajoutés"), review.lines.filter(\.isAdded))
                families(tr("Certain", "Certains"),
                         review.listed.filter { !$0.toDecide && !$0.isAdded && !$0.locked })
                section(tr("Denylist, always neutralised", "Liste noire, toujours neutralisés"),
                        review.lines.filter(\.locked))
            }
            Text(tr("Cmd-click to select several lines.", "Cmd-clic pour choisir plusieurs lignes."))
                .font(.callout).foregroundStyle(.secondary)
        }
        .padding(14)
    }

    private var progress: String {
        guard review.undecided > 0 else {
            return tr("Every decision is taken: apply to make the file",
                      "Toutes les décisions sont prises : appliquez pour produire le fichier")
        }
        return tr("\(review.undecided) decision(s) left out of \(review.toDecide)",
                  "\(review.undecided) décision(s) à prendre sur \(review.toDecide)")
    }

    /// One section for each family, so that a value that does not belong there stands out.
    private func families(_ title: String, _ lines: [ReviewLine]) -> some View {
        let names = lines.reduce(into: [String]()) { if $0.last != $1.category { $0.append($1.category) } }
        return ForEach(names, id: \.self) { family in
            let members = lines.filter { $0.category == family }
            Section {
                ForEach(members) { ReviewRow(line: $0, showsFamily: false).tag($0.id) }
            } header: {
                Text(title + tr(": ", " : ") + Family.name(family) + " (\(members.count))")
            }
        }
    }

    @ViewBuilder
    private func section(_ title: String, _ lines: [ReviewLine]) -> some View {
        if !lines.isEmpty {
            Section(title) {
                ForEach(lines) { ReviewRow(line: $0).tag($0.id) }
            }
        }
    }
}

private struct ReviewRow: View {
    let line: ReviewLine
    var showsFamily = true

    var body: some View {
        HStack(alignment: .firstTextBaseline) {
            VStack(alignment: .leading, spacing: 1) {
                Text(line.value).lineLimit(2)
                Text((showsFamily ? Family.name(line.category) + ", " : "") + tr("\(line.occurrences) time(s)", "\(line.occurrences) fois"))
                    .font(.callout).foregroundStyle(.secondary)
            }
            Spacer()
            switch line.state {
            case .undecided:
                Text(tr("To decide", "À décider")).font(.callout.bold())
            case .neutralised:
                Label(tr("Neutralised", "Neutralisé"), systemImage: "checkmark.shield").font(.callout)
            case .clear:
                Label(tr("In clear", "En clair"), systemImage: "eye").font(.callout)
            }
        }
        .padding(.vertical, 2)
        .accessibilityElement(children: .combine)
    }
}

/// The keys N and K (G in French) of the two decisions. As a shortcut of the button, N
/// did nothing on a value kept in clear text (trial of 31/12/2026); the cause is probably
/// the list, which can take a letter to look for a line. The keys are read before it.
private struct DecisionKeys: NSViewRepresentable {
    let review: ReviewModel
    let enabled: Bool

    func makeNSView(context: Context) -> KeysView { KeysView() }

    func updateNSView(_ view: KeysView, context: Context) {
        view.review = enabled ? review : nil
    }

    final class KeysView: NSView {
        weak var review: ReviewModel?
        private var monitor: Any?

        override func viewDidMoveToWindow() {
            super.viewDidMoveToWindow()
            if let monitor { NSEvent.removeMonitor(monitor) }
            monitor = nil
            guard window != nil else { return }
            monitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { [weak self] event in
                self?.takes(event) == true ? nil : event
            }
        }

        private func takes(_ event: NSEvent) -> Bool {
            guard let review, let window, event.window === window, window.attachedSheet == nil,
                  event.modifierFlags.isDisjoint(with: [.command, .control, .option, .shift]),
                  let key = event.charactersIgnoringModifiers?.lowercased(),
                  key == "n" || key == (french ? "g" : "k")
            else { return false }
            // A key held down decides once, not for each line that follows.
            if !event.isARepeat { review.decide(neutralise: key == "n") }
            return true
        }
    }
}

/// The text of the document, with the values marked: AppKit shows a long text at once and
/// tells what the person selects in it.
struct DocumentText: NSViewRepresentable {
    @ObservedObject var review: ReviewModel

    func makeCoordinator() -> Coordinator { Coordinator(review) }

    func makeNSView(context: Context) -> NSScrollView {
        let scroll = NSTextView.scrollableTextView()
        if let view = scroll.documentView as? NSTextView {
            view.isEditable = false
            view.isSelectable = true
            view.isRichText = true
            view.textContainerInset = NSSize(width: 16, height: 16)
            view.delegate = context.coordinator
            view.setAccessibilityLabel(tr("Text of the document", "Texte du document"))
        }
        return scroll
    }

    func updateNSView(_ scroll: NSScrollView, context: Context) {
        guard let view = scroll.documentView as? NSTextView else { return }
        context.coordinator.render(in: view)
    }

    @MainActor
    final class Coordinator: NSObject, NSTextViewDelegate {
        private let review: ReviewModel
        private var shown = ShownText()
        private var lines: [ReviewLine] = []
        private var run = ""
        private var neutralised = false
        private var selection = Set<String>()
        private var rendering = false

        init(_ review: ReviewModel) { self.review = review }

        func render(in view: NSTextView) {
            guard let storage = view.textStorage else { return }
            let sameText = run == review.run && neutralised == review.neutralisedView
            let sameLines = sameText && lines == review.lines
            if sameLines && selection == review.selection { return }
            let moved = selection != review.selection || !sameText
            rendering = true
            defer { rendering = false }
            if !sameLines {
                run = review.run
                neutralised = review.neutralisedView
                lines = review.lines
                shown = review.shownText()
            }
            selection = review.selection
            storage.beginEditing()
            if storage.string != shown.text {
                storage.setAttributedString(NSAttributedString(string: shown.text))
            }
            let paragraph = NSMutableParagraphStyle()
            paragraph.lineSpacing = 3
            paragraph.paragraphSpacing = 6
            storage.setAttributes(
                [.font: NSFont.systemFont(ofSize: 14), .foregroundColor: NSColor.textColor,
                 .paragraphStyle: paragraph],
                range: NSRange(location: 0, length: storage.length))
            for heading in shown.headings {
                storage.addAttributes(
                    [.font: NSFont.boldSystemFont(ofSize: 12), .foregroundColor: NSColor.secondaryLabelColor],
                    range: heading)
            }
            for place in shown.places {
                storage.addAttributes(attributes(place), range: place.range)
            }
            // Inside a longer value, only the value chosen stands out.
            for place in shown.inside where selection.contains(place.line) {
                storage.addAttributes(attributes(place), range: place.range)
            }
            storage.endEditing()
            let places = shown.places + shown.inside
            if moved, selection.count == 1, let place = places.first(where: { selection.contains($0.line) }) {
                view.scrollRangeToVisible(place.range)
            }
        }

        private func attributes(_ place: ShownText.Place) -> [NSAttributedString.Key: Any] {
            let chosen = selection.contains(place.line)
            var found: [NSAttributedString.Key: Any] = [:]
            switch place.state {
            case .undecided:
                found[.backgroundColor] = NSColor.systemYellow.withAlphaComponent(chosen ? 0.7 : 0.35)
                found[.font] = NSFont.boldSystemFont(ofSize: 14)
            case .neutralised:
                found[.backgroundColor] = NSColor.controlAccentColor.withAlphaComponent(chosen ? 0.45 : 0.18)
            case .clear:
                found[.underlineStyle] = NSUnderlineStyle.single.rawValue | NSUnderlineStyle.patternDot.rawValue
                if chosen { found[.backgroundColor] = NSColor.systemGray.withAlphaComponent(0.35) }
            }
            return found
        }

        /// A click on a value selects its line; a selection can be added as a term.
        func textViewDidChangeSelection(_ notification: Notification) {
            guard !rendering, let view = notification.object as? NSTextView else { return }
            let range = view.selectedRange()
            var text = ""
            var picked: String?
            if range.length > 0 {
                // In the neutralised view a selection could hold a code: nothing to add there.
                if !neutralised {
                    text = (view.string as NSString).substring(with: range)
                        .trimmingCharacters(in: .whitespacesAndNewlines)
                }
            } else {
                picked = shown.places.first { NSLocationInRange(range.location, $0.range) }?.line
            }
            // Not now: the view may be updating.
            Task { @MainActor in
                if self.review.selectedText != text { self.review.selectedText = text }
                if let picked { self.review.selection = [picked] }
            }
        }
    }
}

struct ReviewResultView: View {
    @ObservedObject var model: StudyModel
    @ObservedObject var review: ReviewModel

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    if let result = review.result {
                        if result.exported { ready(result) } else { stopped(result) }
                    }
                }
                .padding(24)
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            Footer(note: "") { buttons }
        }
    }

    @ViewBuilder
    private func ready(_ result: ReviewResult) -> some View {
        Text(tr("The document is ready", "Le document est prêt")).font(.title.bold())
        Text(tr("The check found no term of the lists in the file produced. Keep \(result.run) in its name: Restore needs it.",
                "Le contrôle n'a trouvé aucun terme des listes dans le fichier produit. Gardez \(result.run) dans son nom : Restore en a besoin."))
        if result.near_codes > 0 {
            Label(tr("\(result.near_codes) place(s) beside codes deserve a look before you send the file. The report of the run lists them.",
                     "\(result.near_codes) endroit(s) à côté de codes méritent un coup d'œil avant l'envoi. Le rapport du traitement les liste."),
                  systemImage: "exclamationmark.triangle")
        }
        if review.listsCompleted {
            Label(tr("The study is completed.", "L'étude est complétée."), systemImage: "checkmark.circle")
        } else {
            lists(result)
        }
    }

    @ViewBuilder
    private func lists(_ result: ReviewResult) -> some View {
        if !review.terms.isEmpty {
            proposals(
                tr("Always neutralise in \(result.study)?", "Toujours neutraliser dans \(result.study) ?"),
                tr("These terms will be recognised in the next documents.",
                   "Ces termes seront reconnus dans les prochains documents."),
                $review.terms)
        }
        if !review.kept.isEmpty {
            proposals(
                tr("Always keep in clear in \(result.study)?", "Toujours garder en clair dans \(result.study) ?"),
                tr("Tick only terms that never name a person, a site or a company of the study.",
                   "Ne cochez que des termes qui ne désignent jamais une personne, un centre ou une société de l'étude."),
                $review.kept)
        }
        if !result.empty.isEmpty {
            VStack(alignment: .leading, spacing: 8) {
                Text(tr("Still empty in this study", "Encore vide dans cette étude")).font(.title3.bold())
                Text(tr("If the document names some of them, they may have stayed in clear.",
                        "Si le document en cite, ils peuvent être restés en clair."))
                    .foregroundStyle(.secondary)
                ForEach(result.empty, id: \.self) { family in
                    Picker(Family.name(family), selection: notApplicable(family)) {
                        Text(tr("Not known yet", "Pas encore connu")).tag(false)
                        Text(tr("Not applicable", "Sans objet")).tag(true)
                    }
                    .pickerStyle(.menu)
                    .frame(maxWidth: 380)
                }
                Button(tr("Complete the study…", "Compléter l'étude…")) { model.completeAfterReview() }
            }
        }
    }

    private func proposals(_ title: String, _ note: String, _ lines: Binding<[ProposedLine]>) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(title).font(.title3.bold())
            Text(note).foregroundStyle(.secondary)
            ForEach(lines) { $line in
                Toggle(isOn: $line.ticked) {
                    let family = Text("  " + Family.name(line.category)).foregroundColor(.secondary)
                    Text("\(Text(line.forms.joined(separator: ", ")))\(family)")
                }
            }
        }
    }

    private func notApplicable(_ family: String) -> Binding<Bool> {
        Binding(
            get: { review.notApplicable.contains(family) },
            set: { if $0 { review.notApplicable.insert(family) } else { review.notApplicable.remove(family) } })
    }

    @ViewBuilder
    private func stopped(_ result: ReviewResult) -> some View {
        Text(tr("The check stopped the export", "Le contrôle a bloqué l'export")).font(.title.bold())
        Text(tr("Something that should be neutralised is still in the file produced. Nothing was exported.",
                "Un élément à neutraliser se trouve encore dans le fichier produit. Rien n'a été exporté."))
        VStack(alignment: .leading, spacing: 4) {
            ForEach(Array(Set(result.findings)).sorted { $0.part < $1.part }, id: \.self) { finding in
                Text(Family.name(finding.category) + tr(", in: ", ", dans : ") + ReviewModel.place(finding.part))
            }
        }
        Text(tr("Neutralise the document again and add the missing terms, or read the report of the run.",
                "Neutralisez de nouveau le document en ajoutant les termes manquants, ou lisez le rapport du traitement."))
    }

    @ViewBuilder
    private var buttons: some View {
        if let result = review.result {
            Button(result.exported ? tr("Show in the Finder", "Afficher dans le Finder")
                                   : tr("Show the report", "Afficher le rapport")) {
                showInFinder(result.shown)
            }
            if result.exported && !review.listsCompleted && review.completesLists {
                Button(tr("Done without adding", "Terminer sans ajouter")) { model.finish(showing: result.shown) }
                Button(tr("Add with Touch ID", "Ajouter avec Touch ID")) { model.completeLists() }
                    .buttonStyle(.borderedProminent)
            } else {
                Button(tr("Done", "Terminer")) {
                    if result.exported { model.finish(showing: result.shown) } else { model.cancel() }
                }
                .keyboardShortcut(.defaultAction)
            }
        }
    }
}
