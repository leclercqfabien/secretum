// SPDX-License-Identifier: EUPL-1.2
// Copyright (c) Fabien Leclercq
//
// The screens of a document that comes back, or that is about to leave: restore and check
// (FR-90). `secretum window` does both; restoring asks for macOS authentication.

import AppKit
import SwiftUI

// MARK: - Answers of `secretum window`

struct RestorableRun: Decodable, Identifiable {
    let run: String
    let study: String
    var id: String { run }
}

struct DocumentOrigin: Decodable {
    let run: String
    let checked_as_run: Bool
    let runs: [RestorableRun]
}

struct RestoreAnomaly: Decodable {
    let kind: String
    /// The code expected, and what is written in the document.
    let code: String
    let found: String

    var text: String {
        if found.isEmpty || found == code { return code }
        return code.isEmpty ? found : tr("\(found) (expected: \(code))", "\(found) (attendu : \(code))")
    }
}

struct RestoreAnswer: Decodable {
    let run: String
    let study: String
    let shown: String
    let report: String
    let restored: Int
    let anomalies: [RestoreAnomaly]
    let absent_properties: Int
}

struct CheckFeature: Decodable, Hashable {
    let name: String
    let count: Int
}

struct CheckAnswer: Decodable {
    let run: String
    let study: String
    let passed: Bool
    let findings: [CheckFinding]
    let to_look_at: [CheckFinding]
    let features: [CheckFeature]
    let codes: Int
}

// MARK: - Home screen

/// Two smaller places on the home screen, beside the one that neutralises.
struct OtherDocuments: View {
    @ObservedObject var model: StudyModel

    var body: some View {
        HStack(spacing: 12) {
            OtherDocument(
                title: tr("Restore a document", "Rétablir un document"),
                note: tr("Puts the original values back in a document that comes back to you.",
                         "Remet les valeurs d'origine dans un document qui vous revient."),
                symbol: "arrow.uturn.backward.circle",
                choose: { model.chooseDocument(to: .restore) },
                drop: { model.open($0, to: .restore) })
            OtherDocument(
                title: tr("Check a document", "Contrôler un document"),
                note: tr("Looks for what should not leave, and changes nothing.",
                         "Cherche ce qui ne doit pas sortir, sans rien modifier."),
                symbol: "checkmark.shield",
                choose: { model.chooseDocument(to: .check) },
                drop: { model.open($0, to: .check) })
        }
    }
}

private struct OtherDocument: View {
    let title: String
    let note: String
    let symbol: String
    let choose: () -> Void
    let drop: ([URL]) -> Void
    @State private var targeted = false

    var body: some View {
        HStack(spacing: 10) {
            Image(systemName: symbol).font(.title2).foregroundStyle(.secondary)
            VStack(alignment: .leading, spacing: 2) {
                Text(title).font(.headline)
                Text(note).font(.callout).foregroundStyle(.secondary)
            }
            Spacer(minLength: 0)
            Button(tr("Choose…", "Choisir…"), action: choose)
                .accessibilityLabel(title)
        }
        .padding(12)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(
            RoundedRectangle(cornerRadius: 10)
                .strokeBorder(targeted ? Color.accentColor : Color.secondary.opacity(0.4),
                              style: StrokeStyle(lineWidth: targeted ? 2 : 1, dash: [6]))
        )
        .contentShape(Rectangle())
        .dropDestination(for: URL.self) { urls, _ in
            drop(urls.filter(\.isFileURL))
            return true
        } isTargeted: { targeted = $0 }
    }
}

// MARK: - Restore

/// The name of the document does not say which run it comes from.
struct ChooseRunView: View {
    @ObservedObject var model: StudyModel
    @State private var chosen: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            VStack(alignment: .leading, spacing: 12) {
                Text(tr("Restore \(model.documentName)", "Rétablir \(model.documentName)"))
                    .font(.title.bold()).lineLimit(2).truncationMode(.middle)
                Text(tr("The name of this document holds no known number, such as 2026-12-31_R0004. Choose the one that was in the name of the document you sent.",
                        "Le nom de ce document ne contient pas de numéro connu, comme 2026-12-31_R0004. Choisissez celui qui figurait dans le nom du document envoyé."))
                    .foregroundStyle(.secondary)
                List(model.runs, selection: $chosen) { run in
                    HStack {
                        Text(run.run).font(.headline)
                        Spacer()
                        Text(run.study).foregroundStyle(.secondary)
                    }
                    .padding(.vertical, 4)
                }
            }
            .padding(24)
            Footer(note: tr("With a wrong number, the values restored are wrong.",
                            "Avec un mauvais numéro, les valeurs rétablies seraient fausses.")) {
                Button(tr("Cancel", "Annuler")) { model.cancel() }.keyboardShortcut(.cancelAction)
                Button(tr("Restore with Touch ID", "Rétablir avec Touch ID")) {
                    if let chosen { model.restore(from: chosen) }
                }
                .buttonStyle(.borderedProminent)
                .disabled(chosen == nil)
            }
        }
    }
}

struct RestoredView: View {
    @ObservedObject var model: StudyModel

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    if let answer = model.restored { content(answer) }
                }
                .padding(24)
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            Footer(note: tr("This file holds the original values: do not send it.",
                            "Ce fichier contient les valeurs d'origine : ne l'envoyez pas.")) {
                if let answer = model.restored {
                    Button(tr("Show the report", "Afficher le rapport")) { show(answer.report) }
                    Button(tr("Show in the Finder", "Afficher dans le Finder")) { show(answer.shown) }
                }
                Button(tr("Done", "Terminer")) {
                    if let answer = model.restored { model.finish(showing: answer.shown) } else { model.cancel() }
                }
                .keyboardShortcut(.defaultAction)
            }
        }
    }

    @ViewBuilder
    private func content(_ answer: RestoreAnswer) -> some View {
        Text(tr("The document is restored", "Le document est rétabli")).font(.title.bold())
        Text(tr("\(answer.restored) value(s) put back, from \(answer.run) (\(answer.study)).",
                "\(answer.restored) valeur(s) remise(s), d'après \(answer.run) (\(answer.study))."))
        group("altered", answer,
              tr("Changed codes, left as they are: correct them by hand",
                 "Codes modifiés, laissés tels quels : corrigez-les à la main"))
        group("unknown", answer,
              tr("Unknown codes, left as they are", "Codes inconnus, laissés tels quels"))
        group("missing", answer,
              tr("Codes that did not come back: something may have been left out",
                 "Codes qui ne sont pas revenus : un passage a peut-être été omis"))
        if answer.absent_properties > 0 {
            Text(tr("\(answer.absent_properties) code(s) stood only in the properties of the document. Nothing is missing from the text.",
                    "\(answer.absent_properties) code(s) figuraient seulement dans les propriétés du document. Rien ne manque au texte."))
                .foregroundStyle(.secondary)
        }
    }

    @ViewBuilder
    private func group(_ kind: String, _ answer: RestoreAnswer, _ title: String) -> some View {
        let found = answer.anomalies.filter { $0.kind == kind }
        if !found.isEmpty {
            let codes = Set(found.map(\.text)).subtracting([""]).sorted()
            VStack(alignment: .leading, spacing: 4) {
                Label("\(title) (\(found.count))", systemImage: "exclamationmark.triangle").font(.headline)
                Text(codes.joined(separator: ", ")).foregroundStyle(.secondary).textSelection(.enabled)
            }
        }
    }

    private func show(_ path: String) {
        showInFinder(path)
    }
}

// MARK: - Check

struct CheckedView: View {
    @ObservedObject var model: StudyModel

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    if let answer = model.checked { content(answer) }
                }
                .padding(24)
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            Footer(note: tr("The document was not changed.", "Le document n'a pas été modifié.")) {
                if let answer = model.checked, !answer.passed, answer.run.isEmpty {
                    Button(tr("Neutralise this document", "Neutraliser ce document")) { model.neutraliseChecked() }
                }
                Button(tr("Done", "Terminer")) { model.cancel() }.keyboardShortcut(.defaultAction)
            }
        }
    }

    @ViewBuilder
    private func content(_ answer: CheckAnswer) -> some View {
        if answer.passed {
            Text(tr("Nothing found", "Rien trouvé")).font(.title.bold())
            Text(tr("The check found no term of the lists of \(answer.study). It can miss a name: read the document before you send it.",
                    "Le contrôle n'a trouvé aucun terme des listes de \(answer.study). Il peut manquer un nom : relisez le document avant de l'envoyer."))
        } else {
            Text(tr("Do not send this document as it is", "N'envoyez pas ce document tel quel")).font(.title.bold())
            Text(tr("Something to neutralise, or that looks like it, stands in it.",
                    "Il contient des éléments à neutraliser, ou qui y ressemblent."))
        }
        places(tr("Found", "Trouvé"), answer.findings)
        places(tr("To look at, for information", "À regarder, pour information"), answer.to_look_at)
        if !answer.features.isEmpty {
            VStack(alignment: .leading, spacing: 4) {
                Text(tr("Also in the document", "Également dans le document")).font(.headline)
                ForEach(answer.features, id: \.self) { Text("\($0.name) : \($0.count)") }
            }
        }
    }

    @ViewBuilder
    private func places(_ title: String, _ findings: [CheckFinding]) -> some View {
        if !findings.isEmpty {
            let counts = Dictionary(findings.map { ($0, 1) }, uniquingKeysWith: +)
            VStack(alignment: .leading, spacing: 4) {
                Text("\(title) (\(findings.count))").font(.headline)
                ForEach(counts.keys.sorted { ($0.category, $0.part) < ($1.category, $1.part) }.prefix(60), id: \.self) { one in
                    Text(Family.name(one.category) + tr(", in: ", ", dans : ") + ReviewModel.place(one.part)
                         + (counts[one, default: 1] > 1 ? " (\(counts[one, default: 1]))" : ""))
                }
            }
        }
    }
}
