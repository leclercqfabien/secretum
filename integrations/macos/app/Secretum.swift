// SPDX-License-Identifier: EUPL-1.2
// Copyright (c) Fabien Leclercq
//
// Secretum.app: installs, updates and removes Secretum without the Terminal (TR-02), and
// shows the studies (Studies.swift). Interface only: the installation is done by engine.sh,
// in the resources of the application, and the rest by the command installed (Engine.swift).

import AppKit
import SwiftUI

let french = Locale.preferredLanguages.first?.lowercased().hasPrefix("fr") ?? false

/// The text in the language of the Mac: French, otherwise English (FR-76).
func tr(_ english: String, _ inFrench: String) -> String { french ? inFrench : english }

/// Version and commit of this application, set by build.sh.
let build = Bundle.main.object(forInfoDictionaryKey: "SecretumBuild") as? String ?? ""

/// False when the application is run from the downloads: macOS then starts it from a
/// temporary place, and the person may lose it.
let inApplications = ["/Applications/", home + "/Applications/"]
    .contains { Bundle.main.bundlePath.hasPrefix($0) }

/// What a first installation downloads, unpacked: Python and the components of uv.lock for
/// this Mac, measured on 31/12/2026. Only the bar depends on it: a rough value is enough.
private let firstInstallationBytes = 345_000_000

/// Size of the folders where engine.sh makes uv download the components and Python.
private func downloadedBytes() -> Int {
    var bytes = 0
    for folder in ["cache", "python"] {
        let url = URL(fileURLWithPath: home + "/.local/share/secretum/" + folder)
        guard let files = FileManager.default.enumerator(
            at: url, includingPropertiesForKeys: [.fileSizeKey]) else { continue }
        while let file = files.nextObject() as? URL {
            bytes += (try? file.resourceValues(forKeys: [.fileSizeKey]))?.fileSize ?? 0
        }
    }
    return bytes
}

@MainActor
final class Installer: ObservableObject {
    enum Stage: Equatable {
        case ready, working(String), installed, removed, moved, failed(String)
    }

    /// True while the engine runs: the application then refuses to close.
    static private(set) var busy = false

    @Published var stage = Stage.ready
    @Published var folder = URL(fileURLWithPath: home).appendingPathComponent("IA")
    @Published var keepFolders = false
    @Published private(set) var configured = false
    @Published private(set) var present = false
    @Published private(set) var fileVaultOff = false
    /// Whether the Secretum installed is the one of this application; nil until it is known.
    @Published private(set) var current: Bool?
    /// Where the installation is: the step given by the script, and what it has downloaded.
    @Published private(set) var progress = ""
    /// How much of a first installation is done, from 0 to 1. Unknown (nil) for an update,
    /// which downloads only what changed.
    @Published private(set) var fraction: Double?
    private var currentStep = ""
    private var following: Task<Void, Never>?

    init() {
        refresh()
        keepFolders = configured
    }

    func refresh() {
        // The Quick Actions are written last: without them, the installation did not finish.
        present = FileManager.default.fileExists(
            atPath: home + "/Library/Services/Secretum – Neutralise.workflow")
        configured = FileManager.default.fileExists(atPath: home + "/.config/secretum/config.toml")
        // Never on the main thread: waiting for a program there runs the event loop, in the
        // middle of the update of the view that creates this object.
        Task.detached {
            let status = String(
                decoding: run("/usr/bin/fdesetup", ["status"]).output, as: UTF8.self)
            let current = Engine.isCurrent()
            await MainActor.run {
                self.fileVaultOff = status.contains("FileVault is Off")
                self.current = current
            }
        }
    }

    func chooseFolder() {
        let panel = NSOpenPanel()
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        panel.canCreateDirectories = true
        panel.prompt = tr("Choose", "Choisir")
        panel.message = tr("Choose the working folder of Secretum.", "Choisissez le dossier de travail de Secretum.")
        if panel.runModal() == .OK, let url = panel.url { folder = url }
    }

    func install() {
        start(
            ["install"] + (keepFolders ? [] : [folder.path]),
            message: tr(
                "Downloading and checking the components. This takes a few minutes. Keep your Mac open and connected to the Internet.",
                "Téléchargement et vérification des composants. Cela prend quelques minutes. Gardez votre Mac ouvert et connecté à Internet."),
            success: .installed)
    }

    func uninstall() {
        start(["uninstall"], message: tr("Removing Secretum.", "Désinstallation de Secretum."), success: .removed)
    }

    private func start(_ arguments: [String], message: String, success: Stage) {
        guard !Engine.wasMoved else {
            stage = .moved
            return
        }
        guard let engine = Bundle.main.path(forResource: "engine", ofType: "sh") else {
            stage = .failed(tr("The application is incomplete. Download it again.",
                               "L'application est incomplète. Téléchargez-la de nouveau."))
            return
        }
        stage = .working(message)
        progress = ""
        fraction = nil
        setBusy(true)
        following?.cancel()
        if success == .installed { followProgress() }
        Task.detached {
            let result = run("/bin/bash", [engine] + arguments) { line in
                Task { @MainActor in self.step(line) }
            }
            await MainActor.run {
                self.setBusy(false)
                self.refresh()
                if result.status == 0 { self.keepFolders = self.configured }
                let details = (String(decoding: result.output, as: UTF8.self) + "\n" + result.error)
                    .replacingOccurrences(of: "secretum install: ", with: "")
                    // The window has no script to run again: it has a Back button.
                    .replacingOccurrences(of: "then run this script again", with: "then try again")
                    .replacingOccurrences(of: "puis relancez ce script", with: "puis réessayez")
                    .trimmingCharacters(in: .whitespacesAndNewlines)
                self.stage = result.status == 0 ? success : Engine.wasMoved ? .moved : .failed(details)
            }
        }
    }
}

extension Installer {
    /// The lines "Step 1 of 3: …" of the script are shown as they are.
    private func step(_ line: String) {
        let text = line.replacingOccurrences(of: "secretum install: ", with: "")
        if text.hasPrefix(tr("Step ", "Étape ")) { currentStep = text }
    }

    /// Every second, what was downloaded since the start: a figure that grows shows that the
    /// installation is not stuck. Step 1 fills the bar up to 95 %, never back. Nothing at
    /// step 1 after 15 seconds: a firewall is probably waiting for an answer (trial of
    /// 31/12/2026). An update downloads little, but always the build tool: more than 100 kB.
    private func followProgress() {
        currentStep = ""
        let started = Date()
        following = Task {
            let before = await Task.detached { downloadedBytes() }.value
            let first = before < 1_000_000
            var downloaded = 0 // the highest value: the download folder is deleted at the end
            while Installer.busy {
                let bytes = await Task.detached { downloadedBytes() }.value
                downloaded = max(downloaded, bytes - before)
                if Task.isCancelled { return }
                var lines = currentStep.isEmpty ? [] : [currentStep]
                if downloaded >= 1_000_000 {
                    lines.append(tr("Downloaded and unpacked: \(downloaded / 1_000_000) MB",
                                    "Téléchargé et décompressé : \(downloaded / 1_000_000) Mo"))
                } else if downloaded < 100_000, currentStep.hasPrefix(tr("Step 1 ", "Étape 1 ")),
                          Date().timeIntervalSince(started) > 15 {
                    lines.append(tr("Nothing downloaded yet. If a firewall asks about uv, the tool that downloads the components, allow it.",
                                    "Rien n'est encore téléchargé. Si un pare-feu vous interroge sur uv, l'outil qui télécharge les composants, autorisez-le."))
                }
                progress = lines.joined(separator: "\n")
                if first {
                    let done = Double(downloaded) / Double(firstInstallationBytes)
                    fraction = currentStep.isEmpty || currentStep.hasPrefix(tr("Step 1 ", "Étape 1 "))
                        ? min(done, 1) * 0.95 : 0.95
                }
                try? await Task.sleep(for: .seconds(1))
            }
        }
    }

    private func setBusy(_ value: Bool) {
        Installer.busy = value
        for window in NSApp.windows {
            window.standardWindowButton(.closeButton)?.isEnabled = !value
        }
    }
}

struct InstallerView: View {
    @StateObject private var installer = Installer()
    /// Back to the studies, once Secretum is installed.
    let close: () -> Void
    @State private var confirmsRemoval = false

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            switch installer.stage {
            case .ready: ready
            case .working(let message): working(message)
            case .installed: installed
            case .removed: removed
            case .moved: moved
            case .failed(let details): failed(details)
            }
        }
        .padding(28)
        .frame(width: 540, height: 420, alignment: .topLeading)
    }

    private func title(_ text: String) -> some View { Text(text).font(.title.bold()) }

    @ViewBuilder private var ready: some View {
        title(installer.present ? tr("Update Secretum", "Mettre à jour Secretum")
                                : tr("Install Secretum", "Installer Secretum"))
        Text(tr("Secretum is installed for your account only. It downloads its components once, now, and never connects to the Internet afterwards.",
                "Secretum s'installe pour votre compte seulement. Il télécharge ses composants une seule fois, maintenant, et ne se connecte plus jamais à Internet ensuite."))
        if !inApplications {
            Label(tr("Quit Secretum, drag it into your Applications folder, then open it from there before you go on.",
                     "Quittez Secretum, glissez-le dans votre dossier Applications, puis ouvrez-le depuis ce dossier avant de continuer."),
                  systemImage: "arrow.right.square")
        }
        if installer.present && installer.current == false {
            Label(tr("The Secretum installed on this Mac is not the one of this application. Update it before you work. If you have a more recent application, open that one instead.",
                     "Le Secretum installé sur ce Mac n'est pas celui de cette application. Mettez-le à jour avant de travailler. Si vous avez une application plus récente, ouvrez plutôt celle-là."),
                  systemImage: "exclamationmark.triangle")
        }
        if installer.configured {
            Toggle(tr("Keep the folders already chosen", "Garder les dossiers déjà choisis"),
                   isOn: $installer.keepFolders)
        }
        if !installer.keepFolders {
            GroupBox(tr("Working folder", "Dossier de travail")) {
                VStack(alignment: .leading, spacing: 8) {
                    HStack {
                        Text((installer.folder.path as NSString).abbreviatingWithTildeInPath)
                            .lineLimit(1).truncationMode(.middle)
                        Spacer()
                        Button(tr("Change…", "Modifier…")) { installer.chooseFolder() }
                    }
                    Text(tr("It holds your confidential documents: choose a folder that is not synchronised by iCloud Drive or another cloud service.",
                            "Il contient vos documents confidentiels : choisissez un dossier qui n'est synchronisé ni par iCloud Drive, ni par un autre service en ligne."))
                        .font(.callout).foregroundStyle(.secondary)
                }
                .padding(6)
            }
        }
        if installer.fileVaultOff {
            Label(tr("FileVault is off. Secretum will refuse to work until you turn it on, in System Settings > Privacy & Security.",
                     "FileVault est désactivé. Secretum refusera de fonctionner tant que vous ne l'aurez pas activé, dans Réglages Système > Confidentialité et sécurité."),
                  systemImage: "exclamationmark.triangle")
        }
        Spacer()
        Text(tr("This application: \(build)", "Cette application : \(build)"))
            .font(.caption).foregroundStyle(.secondary)
        HStack {
            if installer.present {
                Button(tr("Uninstall…", "Désinstaller…")) { confirmsRemoval = true }
            }
            Spacer()
            if installer.present && installer.current == true {
                Button(tr("My studies", "Mes études")) { close() }.keyboardShortcut(.cancelAction)
            }
            Button(installer.present ? tr("Update", "Mettre à jour") : tr("Install", "Installer")) {
                installer.install()
            }
            .keyboardShortcut(.defaultAction)
        }
        .confirmationDialog(tr("Uninstall Secretum?", "Désinstaller Secretum ?"), isPresented: $confirmsRemoval) {
            Button(tr("Uninstall", "Désinstaller"), role: .destructive) { installer.uninstall() }
        } message: {
            Text(tr("Your documents, lists and mapping tables are kept.",
                    "Vos documents, vos listes et vos tables de correspondance sont conservés."))
        }
    }

    @ViewBuilder private func working(_ message: String) -> some View {
        title(tr("Please wait", "Veuillez patienter"))
        Text(message)
        // A bar only when it can fill: one that goes back and forth was taken for a bar that
        // does not advance (trials of 30 and 31/12/2026).
        if let fraction = installer.fraction {
            ProgressView(value: fraction)
        } else {
            ProgressView().controlSize(.small)
        }
        Text(installer.progress).font(.callout).monospacedDigit().foregroundStyle(.secondary)
    }

    @ViewBuilder private var installed: some View {
        title(tr("Secretum is installed", "Secretum est installé"))
        Text(tr("In the Finder, right click on a document, then choose Quick Actions > Secretum – Neutralise.",
                "Dans le Finder, faites un clic droit sur un document, puis choisissez Actions rapides > Secretum – Neutralise."))
        Text(tr("Start with your first study: Secretum looks for the terms to protect in its documents.",
                "Commencez par votre première étude : Secretum cherche dans ses documents les termes à protéger."))
        if !inApplications {
            Text(tr("Keep this application: after you quit it, drag it from the Finder into your Applications folder.",
                    "Gardez cette application : après l'avoir quittée, glissez-la depuis le Finder dans votre dossier Applications."))
                .foregroundStyle(.secondary)
        }
        Spacer()
        HStack {
            Spacer()
            Button(tr("Open my studies", "Ouvrir mes études")) { close() }
                .keyboardShortcut(.defaultAction)
        }
    }

    @ViewBuilder private var removed: some View {
        title(tr("Secretum is uninstalled", "Secretum est désinstallé"))
        Text(tr("Your documents, lists and mapping tables are still in your working folder. You can put this application in the Bin.",
                "Vos documents, vos listes et vos tables de correspondance sont toujours dans votre dossier de travail. Vous pouvez mettre cette application à la corbeille."))
        Spacer()
        quit
    }

    @ViewBuilder private var moved: some View {
        title(tr("Open Secretum again", "Rouvrez Secretum"))
        Text(Engine.movedMessage)
        Spacer()
        quit
    }

    @ViewBuilder private func failed(_ details: String) -> some View {
        title(tr("Secretum could not finish", "L'opération n'a pas abouti"))
        Text(tr("Check your Internet connection and the folder chosen, then try again. If a firewall asks about uv, the tool that downloads the components, it must be allowed.",
                "Vérifiez votre connexion à Internet et le dossier choisi, puis réessayez. Si un pare-feu vous interroge sur uv, l'outil qui télécharge les composants, il faut l'autoriser."))
        ScrollView {
            Text(details).font(.callout.monospaced()).textSelection(.enabled)
                .frame(maxWidth: .infinity, alignment: .leading)
        }
        HStack {
            Spacer()
            Button(tr("Back", "Retour")) { installer.stage = .ready }.keyboardShortcut(.defaultAction)
        }
    }

    private var quit: some View {
        HStack {
            Spacer()
            Button(tr("Quit", "Quitter")) { NSApp.terminate(nil) }.keyboardShortcut(.defaultAction)
        }
    }
}

@MainActor
final class Delegate: NSObject, NSApplicationDelegate {
    /// A program that stops before it has read its request must not stop the application.
    func applicationWillFinishLaunching(_ notification: Notification) {
        signal(SIGPIPE, SIG_IGN)
    }

    /// A document opened with Secretum.app: Neutralise in the Finder (FR-87).
    func application(_ application: NSApplication, open urls: [URL]) {
        StudyModel.shared.open(urls.filter(\.isFileURL))
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        !Installer.busy
    }

    /// Quitting would cut the installation in the middle, without a word.
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard Installer.busy else { return .terminateNow }
        let alert = NSAlert()
        alert.messageText = tr("Secretum is still working", "Secretum n'a pas terminé")
        alert.informativeText = tr("Wait until the window shows the result, then quit.",
                                   "Attendez que la fenêtre affiche le résultat, puis quittez.")
        alert.runModal()
        return .terminateCancel
    }
}

@main
struct SecretumApp: App {
    @NSApplicationDelegateAdaptor(Delegate.self) private var delegate

    var body: some Scene {
        Window("Secretum", id: "main") { MainView() }
            .windowResizability(.contentMinSize)
            .defaultSize(width: 1100, height: 720)
    }
}

/// The studies, or the installation when Secretum is not there or is being updated.
struct MainView: View {
    @ObservedObject private var model = StudyModel.shared

    var body: some View {
        Group {
            if model.installs {
                InstallerView { model.start() }
            } else {
                StudiesView(model: model)
            }
        }
        .frame(minWidth: 780, minHeight: 520)
        .onAppear { model.start() }
    }
}
