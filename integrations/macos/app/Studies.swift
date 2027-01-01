// SPDX-License-Identifier: EUPL-1.2
// Copyright (c) Fabien Leclercq
//
// The home screen, and the screens of the studies: documents, terms by family, result.

import SwiftUI
import UniformTypeIdentifiers

struct StudiesView: View {
    @ObservedObject var model: StudyModel

    var body: some View {
        VStack(spacing: 0) {
            Group {
                switch model.screen {
                case .home: HomeView(model: model)
                case .documents: DocumentsView(model: model)
                case .terms: TermsView(model: model)
                case .saved: SavedView(model: model)
                case .chooseStudy: ChooseStudyView(model: model)
                case .review: ReviewView(model: model, review: model.review)
                case .result: ReviewResultView(model: model, review: model.review)
                case .chooseRun: ChooseRunView(model: model)
                case .restored: RestoredView(model: model)
                case .checked: CheckedView(model: model)
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            .disabled(!model.busy.isEmpty)
        }
        .overlay {
            if !model.busy.trimmingCharacters(in: .whitespaces).isEmpty {
                VStack(spacing: 12) {
                    ProgressView()
                    Text(model.busy)
                }
                .padding(24)
                .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 12))
            }
        }
        .alert(
            tr("Secretum could not go on", "Secretum n'a pas pu continuer"),
            isPresented: Binding(
                get: { model.problem != nil }, set: { if !$0 { model.problem = nil } })
        ) {
            Button("OK") {}
        } message: {
            Text(model.problem ?? "")
        }
    }
}

/// The bar at the bottom of a screen: a note, then the buttons.
struct Footer<Buttons: View>: View {
    let note: String
    @ViewBuilder let buttons: Buttons

    var body: some View {
        Divider()
        HStack {
            Text(note).foregroundStyle(.secondary)
            Spacer()
            buttons
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 12)
    }
}

private let aboutAuthor = URL(
    string: french ? "https://leclercqfabien.github.io/secretum/#auteur"
                   : "https://leclercqfabien.github.io/secretum/en/#author")!

struct HomeView: View {
    @ObservedObject var model: StudyModel
    @State private var targeted = false

    private var neutralise: some View {
        HStack(spacing: 14) {
            Image(systemName: "doc.badge.plus").font(.largeTitle).foregroundStyle(.secondary)
            VStack(alignment: .leading, spacing: 2) {
                Text(tr("Neutralise a document", "Neutraliser un document")).font(.title2.bold())
                Text(tr("Drop it here before you send it anywhere.", "Déposez-le ici avant de l'envoyer."))
                    .foregroundStyle(.secondary)
            }
            Spacer()
            Button(tr("Choose a document…", "Choisir un document…")) { model.chooseDocument(to: .neutralise) }
                .keyboardShortcut("o")
        }
        .padding(16)
        .background(
            RoundedRectangle(cornerRadius: 10)
                .strokeBorder(targeted ? Color.accentColor : Color.secondary.opacity(0.4),
                              style: StrokeStyle(lineWidth: 2, dash: [6]))
        )
        .contentShape(Rectangle())
        .dropDestination(for: URL.self) { urls, _ in
            model.open(urls.filter(\.isFileURL))
            return true
        } isTargeted: { targeted = $0 }
    }

    private var waiting: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(tr("Reviews to finish", "Relectures en attente")).font(.title2.bold())
            ForEach(model.reviews.prefix(4)) { review in
                HStack {
                    VStack(alignment: .leading, spacing: 1) {
                        Text(review.document).lineLimit(1).truncationMode(.middle)
                        Text(details(review)).font(.callout).foregroundStyle(.secondary)
                    }
                    Spacer()
                    if review.to_export {
                        Button(tr("Export…", "Exporter…")) { model.export(review) }
                    } else {
                        Button(tr("Delete…", "Supprimer…")) { model.giveUp(review) }
                            .help(tr("Deletes the review, not the document", "Supprime la relecture, pas le document"))
                        if review.outdated == true {
                            Button(tr("Neutralise again", "Neutraliser de nouveau")) { model.neutraliseAgain(review) }
                        } else {
                            Button(tr("Resume", "Reprendre")) { model.resume(review) }
                        }
                    }
                }
            }
            if model.reviews.count > 4 {
                Text(tr("and \(model.reviews.count - 4) older one(s)", "et \(model.reviews.count - 4) plus ancienne(s)"))
                    .font(.callout).foregroundStyle(.secondary)
            }
        }
    }

    private func details(_ review: WaitingReview) -> String {
        if review.to_export {
            return review.study + ", " + tr("checked, not exported yet", "contrôlé, pas encore exporté")
        }
        if review.outdated == true {
            return review.study + ", " + tr("out of date: the lists, the settings or Secretum changed",
                                            "périmée : les listes, les réglages ou Secretum ont changé")
        }
        let left = review.undecided == 0
            ? tr("ready to apply", "prête à appliquer")
            : tr("\(review.undecided) decision(s) left", "\(review.undecided) décision(s) à prendre")
        return review.study + ", " + left
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            VStack(alignment: .leading, spacing: 14) {
                neutralise
                OtherDocuments(model: model).fixedSize(horizontal: false, vertical: true)
                if !model.reviews.isEmpty { waiting }
                HStack {
                    Text(tr("My studies", "Mes études")).font(.title2.bold())
                    Spacer()
                    Button(tr("New study…", "Nouvelle étude…")) { model.newStudy() }
                        .keyboardShortcut("n")
                }
                if model.studies.isEmpty {
                    Text(tr("No study yet. Create one from a protocol, a synopsis or a list of sites, or with its name only.",
                            "Aucune étude pour le moment. Créez-en une à partir d'un protocole, d'un synopsis ou d'une liste de centres, ou avec son seul nom."))
                        .foregroundStyle(.secondary)
                    Spacer()
                } else {
                    List(model.studies) { study in
                        HStack {
                            VStack(alignment: .leading, spacing: 2) {
                                Text(study.name).font(.headline)
                                Text(details(study)).foregroundStyle(.secondary)
                            }
                            Spacer()
                            Button(tr("Complete…", "Compléter…")) { model.complete(study.name) }
                                .disabled(!study.readable)
                        }
                        .padding(.vertical, 4)
                    }
                }
                if model.setAside > 0 {
                    Text(tr("\(model.setAside) folder(s) of the data folder not shown: no denylist, or a name that is not allowed.",
                            "\(model.setAside) dossier(s) du dossier de données non affiché(s) : pas de liste noire, ou un nom qui n'est pas permis."))
                        .font(.callout).foregroundStyle(.secondary)
                }
                Text(tr("The same actions are in the Finder: right click on a document, then Quick Actions.",
                        "Les mêmes actions sont dans le Finder : clic droit sur un document, puis Actions rapides."))
                    .font(.callout).foregroundStyle(.secondary)
                Text(model.notice).font(.callout).foregroundStyle(.secondary)
            }
            .padding(24)
            Footer(note: tr("Nothing leaves your Mac.", "Rien ne quitte votre Mac.")) {
                // The browser opens a fixed page, only on a click; nothing is added to its address (FR-92).
                Link(tr("The author and IRCAP", "L'auteur et l'IRCAP"), destination: aboutAuthor)
                    .help(tr("Opens the page of Secretum in your browser: the author, Fabien Leclercq, and the Institut de la Recherche Clinique Appliquée",
                             "Ouvre la page de Secretum dans votre navigateur : l'auteur, Fabien Leclercq, et l'Institut de la Recherche Clinique Appliquée"))
                Button(tr("Update or uninstall…", "Mettre à jour ou désinstaller…")) { model.installs = true }
            }
        }
    }

    private func details(_ study: StudyItem) -> String {
        guard study.readable else {
            return tr("Its list or its settings hold an error: open the study folder in the Finder.",
                      "Sa liste ou ses réglages contiennent une erreur : ouvrez le dossier de l'étude dans le Finder.")
        }
        // A reminder, never a refusal: these terms may not be known yet.
        let empty = ["SPONSOR", "CRO", "VENDOR", "PRODUCT", "SITE", "INVESTIGATOR"]
            .filter { study.families[$0] == nil && !study.not_applicable.contains($0) }
            .map { Family.name($0).lowercased(with: .current) }
            .map { $0 == "cro" ? "CRO" : $0 }
        let count = tr("\(study.count) term(s)", "\(study.count) terme(s)")
        guard !empty.isEmpty else { return count }
        return count + tr(". Still empty: ", ". Encore vide : ") + empty.joined(separator: ", ")
    }
}

struct DocumentsView: View {
    @ObservedObject var model: StudyModel
    @State private var targeted = false

    private var known: Bool {
        !model.completes && model.studies.contains {
            $0.name.caseInsensitiveCompare(model.name.trimmingCharacters(in: .whitespaces)) == .orderedSame
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    Text(model.completes ? tr("Complete \(model.name)", "Compléter \(model.name)")
                                         : tr("New study", "Nouvelle étude"))
                        .font(.title.bold())
                    Text(model.completes
                         ? tr("Add documents or terms. The codes already given never change.",
                              "Ajoutez des documents ou des termes. Les codes déjà attribués ne changent jamais.")
                         : tr("Only the name is required. Everything else can be completed later.",
                              "Seul le nom est obligatoire. Tout le reste pourra être complété plus tard."))
                        .foregroundStyle(.secondary)
                    if !model.completes {
                        VStack(alignment: .leading, spacing: 4) {
                            Text(tr("Name of the study", "Nom de l'étude")).font(.headline)
                            TextField("STUDY-99", text: $model.name).frame(maxWidth: 320)
                            Text(known ? tr("This study already exists.", "Cette étude existe déjà.")
                                       : tr("Without space or accent. It names the folder of the study.",
                                            "Sans espace ni accent. Il donne son nom au dossier de l'étude."))
                                .font(.callout)
                                .foregroundStyle(known ? AnyShapeStyle(.red) : AnyShapeStyle(.secondary))
                        }
                    }
                    documents
                    Toggle(isOn: $model.sitesInFrance) {
                        Text(tr("Sites in France: also look for the French towns and hospitals",
                                "Sites en France : rechercher aussi les villes et les hôpitaux français"))
                    }
                }
                .padding(24)
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            Footer(note: tr("Nothing leaves your Mac.", "Rien ne quitte votre Mac.")) {
                Button(tr("Cancel", "Annuler")) { model.cancel() }.keyboardShortcut(.cancelAction)
                Button(model.documents.isEmpty ? tr("Continue without document", "Continuer sans document")
                                               : tr("Find the terms", "Chercher les termes")) {
                    model.findTerms()
                }
                .keyboardShortcut(.defaultAction)
                .disabled(known || model.name.trimmingCharacters(in: .whitespaces).isEmpty)
            }
        }
    }

    private var documents: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(tr("Documents (optional)", "Documents de départ (facultatif)")).font(.headline)
            ForEach(model.documents, id: \.self) { document in
                HStack {
                    Image(systemName: "doc.text")
                    Text(document.lastPathComponent).lineLimit(1).truncationMode(.middle)
                    Button {
                        model.documents.removeAll { $0 == document }
                    } label: {
                        Image(systemName: "xmark.circle")
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel(tr("Remove this document", "Retirer ce document"))
                }
            }
            Text(tr("Drop a protocol, a synopsis or a list of sites here: Secretum looks for the terms to protect.",
                    "Déposez ici un protocole, un synopsis ou une liste de centres : Secretum y cherche les termes à protéger."))
                .foregroundStyle(.secondary)
            Button(tr("Add documents…", "Ajouter des documents…")) { model.chooseDocuments() }
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(
            RoundedRectangle(cornerRadius: 10)
                .strokeBorder(targeted ? Color.accentColor : Color.secondary.opacity(0.4),
                              style: StrokeStyle(lineWidth: 2, dash: [6]))
        )
        .dropDestination(for: URL.self) { urls, _ in
            model.add(urls.filter(\.isFileURL))
            return true
        } isTargeted: { targeted = $0 }
    }
}

struct TermsView: View {
    @ObservedObject var model: StudyModel
    @State private var editor: TermEditor?
    private static let participants = "PARTICIPANTS"

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 0) {
                List(selection: Binding(get: { model.family }, set: { change($0) })) {
                    ForEach(Family.all) { family in
                        HStack {
                            Text(family.name)
                            Spacer()
                            Text(count(family.id)).foregroundStyle(.secondary)
                        }
                        .tag(family.id)
                    }
                    Divider()
                    Text(tr("Participant numbers", "Numéros de participants")).tag(Self.participants)
                }
                .listStyle(.sidebar)
                .frame(width: 230)
                Divider()
                Group {
                    if model.family == Self.participants { participants } else { terms }
                }
                .padding(18)
                .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            }
            Footer(note: note) {
                Button(tr("Back", "Retour")) { model.screen = .documents }.keyboardShortcut(.cancelAction)
                Button(model.completes ? tr("Complete the study with Touch ID", "Compléter l'étude avec Touch ID")
                                       : tr("Create the study with Touch ID", "Créer l'étude avec Touch ID")) {
                    model.save()
                }
                .buttonStyle(.borderedProminent)
            }
        }
        .sheet(item: $editor) { TermEditorView(model: model, editor: $0) }
    }

    private var note: String {
        let count = model.toSave.count
        return tr("\(count) term(s) ticked: always neutralised in this study.",
                  "\(count) terme(s) coché(s) : toujours neutralisés dans cette étude.")
    }

    private func change(_ family: String?) {
        guard let family else { return }
        model.family = family
        model.selection = []
    }

    private func count(_ family: String) -> String {
        let rows = model.rows.filter { $0.family == family }
        guard !rows.isEmpty else { return tr("empty", "vide") }
        return "\(rows.filter { $0.ticked }.count)/\(rows.count)"
    }

    private var terms: some View {
        let rows = model.rows.filter { $0.family == model.family }
        return VStack(alignment: .leading, spacing: 10) {
            Text(Family.name(model.family)).font(.title2.bold())
            Text(rows.isEmpty
                 ? tr("Nothing found here. Add what you know; the rest can wait.",
                      "Rien trouvé ici. Ajoutez ce que vous connaissez ; le reste peut attendre.")
                 : tr("One line for each term or person, with its other spellings below. Read the lines to check.",
                      "Une ligne par terme ou par personne, avec ses autres écritures dessous. Lisez les lignes à vérifier."))
                .foregroundStyle(.secondary)
            HStack {
                Button(tr("Add a term…", "Ajouter un terme…")) {
                    editor = TermEditor(row: nil, family: model.family, text: "")
                }
                Button(tr("Edit…", "Modifier…")) { edit() }
                    .disabled(model.selected.count != 1 || !model.canChange)
                Button(tr("Group", "Regrouper")) { model.group() }.disabled(!model.canGroup)
                    .help(tr("The lines selected name the same thing: they get one code.",
                             "Les lignes choisies désignent la même chose : elles reçoivent un seul code."))
                Button(tr("Separate", "Séparer")) { model.separate() }.disabled(!model.canSeparate)
                Menu(tr("Move to", "Déplacer vers")) {
                    ForEach(Family.all.filter { $0.id != model.family }) { family in
                        Button(family.name) { model.move(to: family.id) }
                    }
                }
                .fixedSize()
                .disabled(!model.canChange)
            }
            List(selection: $model.selection) {
                ForEach(rows) { row in line(row).tag(row.id) }
            }
            .listStyle(.inset)
        }
    }

    private func edit() {
        guard let row = model.selected.first else { return }
        editor = TermEditor(row: row.id, family: row.family, text: row.forms.joined(separator: "\n"))
    }

    private func line(_ row: TermRow) -> some View {
        HStack(alignment: .top, spacing: 10) {
            Toggle("", isOn: Binding(
                get: { row.ticked },
                // The tick of a line that is selected with others applies to all of them.
                set: { model.tick(model.selection.contains(row.id) ? model.selection : [row.id], $0) }))
                .labelsHidden()
                .disabled(row.isListed)
                .accessibilityLabel(row.forms[0])
            VStack(alignment: .leading, spacing: 2) {
                Text(row.forms[0]).font(.headline)
                if row.forms.count > 1 {
                    Text(row.forms.dropFirst().joined(separator: ", ")).foregroundStyle(.secondary)
                }
                if !row.completes.isEmpty {
                    Text(tr("Other spelling of \(row.completes)", "Autre écriture de \(row.completes)"))
                        .foregroundStyle(.secondary)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            VStack(alignment: .leading, spacing: 2) {
                if row.isListed {
                    Text(tr("Already in the study, \(row.code)", "Déjà dans l'étude, \(row.code)"))
                        .foregroundStyle(.secondary)
                } else if row.occurrences > 0 {
                    Text("\(row.before)\(Text(row.shown).bold())\(row.after)").lineLimit(3)
                    HStack {
                        Text(tr("\(row.occurrences) place(s)", "\(row.occurrences) endroit(s)"))
                            .foregroundStyle(.secondary)
                        if !row.ticked {
                            Text(tr("To check", "À vérifier")).foregroundStyle(.orange)
                        }
                    }
                } else {
                    Text(tr("Typed by you", "Saisi par vous")).foregroundStyle(.secondary)
                }
            }
            .font(.callout)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .padding(.vertical, 4)
    }

    private var participants: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(tr("Participant numbers", "Numéros de participants")).font(.title2.bold())
            Text(tr("Format of the numbers: N for a digit, A for a letter. Leave it empty if you do not know it yet; the numbers are then not detected.",
                    "Format des numéros : N pour un chiffre, A pour une lettre. Laissez vide si vous ne le connaissez pas encore ; les numéros ne sont alors pas détectés."))
                .foregroundStyle(.secondary)
            TextField("202-NN-NNN", text: $model.pattern).frame(maxWidth: 240)
            if !model.patternExample.isEmpty {
                Text(tr("Found in the documents, for example \(model.patternExample).",
                        "Trouvé dans les documents, par exemple \(model.patternExample)."))
                    .foregroundStyle(.secondary)
            }
        }
    }
}

struct TermEditor: Identifiable {
    let id = UUID()
    let row: UUID?
    let family: String
    let text: String
}

struct TermEditorView: View {
    @ObservedObject var model: StudyModel
    let editor: TermEditor
    @State private var family: String
    @State private var text: String
    @Environment(\.dismiss) private var dismiss

    init(model: StudyModel, editor: TermEditor) {
        self.model = model
        self.editor = editor
        _family = State(initialValue: editor.family)
        _text = State(initialValue: editor.text)
    }

    private var forms: [String] {
        text.split(whereSeparator: \.isNewline)
            .map { $0.trimmingCharacters(in: .whitespaces) }
            .filter { !$0.isEmpty }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(editor.row == nil ? tr("Add a term", "Ajouter un terme") : tr("Edit the term", "Modifier le terme"))
                .font(.title2.bold())
            Picker(tr("Family", "Famille"), selection: $family) {
                ForEach(Family.all) { Text($0.name).tag($0.id) }
            }
            .frame(maxWidth: 320)
            Text(tr("One spelling on each line. All the lines get the same code: write here one person or one term only.",
                    "Une écriture par ligne. Toutes les lignes reçoivent le même code : n'écrivez ici qu'une personne ou qu'un terme."))
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            TextEditor(text: $text).font(.body).frame(height: 110).border(.separator)
            HStack {
                Spacer()
                Button(tr("Cancel", "Annuler")) { dismiss() }.keyboardShortcut(.cancelAction)
                Button("OK") {
                    model.write(forms, in: family, replacing: editor.row)
                    dismiss()
                }
                .buttonStyle(.borderedProminent)
                .disabled(forms.isEmpty)
            }
        }
        .padding(22)
        .frame(width: 460)
    }
}

struct SavedView: View {
    @ObservedObject var model: StudyModel

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            VStack(alignment: .leading, spacing: 14) {
                Text(model.completes ? tr("The study is completed", "L'étude est complétée")
                                     : tr("The study is created", "L'étude est créée"))
                    .font(.title.bold())
                Text(tr("\(model.name): \(model.savedTerms) term(s) added to its denylist.",
                        "\(model.name) : \(model.savedTerms) terme(s) ajouté(s) à sa liste noire."))
                if model.toNeutralise == nil {
                    Text(tr("Next: drop a document of this study on the home screen to neutralise it.",
                            "Ensuite : déposez un document de cette étude sur l'écran d'accueil pour le neutraliser."))
                }
            }
            .padding(24)
            Spacer()
            Footer(note: "") {
                if model.toNeutralise == nil {
                    Button(tr("Done", "Terminer")) { model.cancel() }.keyboardShortcut(.defaultAction)
                } else {
                    Button(tr("Done", "Terminer")) { model.cancel() }
                    Button(tr("Neutralise \(model.documentName)", "Neutraliser \(model.documentName)")) {
                        model.neutralise(in: model.name)
                    }
                    .keyboardShortcut(.defaultAction)
                }
            }
        }
    }
}
