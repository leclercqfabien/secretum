// SPDX-License-Identifier: EUPL-1.2
// Copyright (c) Fabien Leclercq
//
// How the window talks to Secretum: one JSON request, one JSON answer (FR-85).
// `secretum window` decides everything; this file only starts it and reads its answer.
// Both go through pipes, never through a file: they may hold original values (SR-04).

import Foundation

/// The home folder: the one of the environment, as for scripts/install.sh.
let home = ProcessInfo.processInfo.environment["HOME"] ?? NSHomeDirectory()

struct Finished {
    let status: Int32
    let output: Data
    let error: String
}

/// Runs a program with a minimal environment and gives it `input`. `onLine` receives each
/// line of its output as soon as it is written. It blocks: never call it on the main
/// thread, where the window would freeze.
func run(
    _ program: String, _ arguments: [String], input: Data = Data(),
    onLine: ((String) -> Void)? = nil
) -> Finished {
    let process = Process()
    process.executableURL = URL(fileURLWithPath: program)
    process.arguments = arguments
    process.environment = [
        "HOME": home,
        "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
        "TMPDIR": NSTemporaryDirectory(),
        "LANG": french ? "fr_FR.UTF-8" : "en_GB.UTF-8",
    ]
    let request = Pipe()
    let output = Pipe()
    let error = Pipe()
    process.standardInput = request
    process.standardOutput = output
    process.standardError = error
    // Not `waitUntilExit()`: it runs the event loop, which closed the application when a view
    // was being updated (trial of 30/12/2026).
    let ended = DispatchSemaphore(value: 0)
    process.terminationHandler = { _ in ended.signal() }
    do { try process.run() } catch {
        return Finished(status: -1, output: Data(), error: error.localizedDescription)
    }
    // The three pipes are served together: a full pipe would stop the program.
    var errorData = Data()
    let group = DispatchGroup()
    DispatchQueue.global().async(group: group) {
        // The program may stop before it has read everything: not an error here.
        try? request.fileHandleForWriting.write(contentsOf: input)
        try? request.fileHandleForWriting.close()
    }
    DispatchQueue.global().async(group: group) {
        errorData = error.fileHandleForReading.readDataToEndOfFile()
    }
    var outputData = Data()
    var pending = Data()
    while true {
        let chunk = output.fileHandleForReading.availableData
        if chunk.isEmpty { break }
        outputData.append(chunk)
        guard let onLine else { continue }
        pending.append(chunk)
        while let end = pending.firstIndex(of: UInt8(ascii: "\n")) {
            onLine(String(decoding: pending[..<end], as: UTF8.self))
            pending = Data(pending[(end + 1)...])
        }
    }
    group.wait()
    ended.wait()
    return Finished(
        status: process.terminationStatus,
        output: outputData,
        error: String(decoding: errorData, as: UTF8.self))
}

// MARK: - Answers of `secretum window`

struct StudyItem: Decodable, Identifiable {
    let name: String
    let readable: Bool
    let families: [String: Int]
    let not_applicable: [String]
    var id: String { name }
    var count: Int { families.values.reduce(0, +) }
}

/// A review that waits for decisions, or to be applied (FR-87).
struct WaitingReview: Decodable, Identifiable {
    let run: String
    let study: String
    let document: String
    let undecided: Int
    let to_export: Bool
    /// It would be refused: the lists, the settings or Secretum changed. The copy of its
    /// document can be neutralised again. Not given by an older version of Secretum.
    let outdated: Bool?
    let copy: String?
    var id: String { run }
}

struct StudyList: Decodable {
    let studies: [StudyItem]
    let reviews: [WaitingReview]
    let set_aside: Int
    let notice: String
}

struct ListedTerm: Decodable {
    let category: String
    let code: String
    let forms: [String]
}

struct StudyDetails: Decodable {
    let name: String
    let version: String
    let participant_pattern: String
    let sites_in_france: Bool
    let terms: [ListedTerm]
}

struct ProposedTerm: Decodable {
    let category: String
    let forms: [String]
    let occurrences: Int
    let before: String
    let shown: String
    let after: String
    let ticked: Bool
    let known: String
}

struct ProposedTerms: Decodable {
    let participant_pattern: String
    let participant_example: String
    let terms: [ProposedTerm]
}

struct Saved: Decodable {
    let name: String
    let terms: Int
}

struct EngineError: Error {
    let message: String
    /// The person closed the request of macOS: nothing to explain.
    var cancelled = false
    /// The Secretum installed is not the one of this application, or does not answer it.
    var outdated = false
}

private struct Answer<Content: Decodable>: Decodable {
    let message: String
    let cancelled: Bool?
    let data: Content?
}

enum Engine {
    static let command = home + "/.local/bin/secretum"

    /// Whether this application was moved, replaced or put in the Bin since it was opened: its
    /// files are then no longer where it looks for them, or are those of another version
    /// (trial of 0.1.0b4, 01/01/2027).
    static var wasMoved: Bool {
        let information = NSDictionary(contentsOfFile: Bundle.main.bundlePath + "/Contents/Info.plist")
        return information?["SecretumBuild"] as? String != build
    }

    static let movedMessage = tr(
        "Secretum was moved or replaced while it was open. Quit it, then open it again from your Applications folder.",
        "Secretum a été déplacé ou remplacé pendant qu'il était ouvert. Quittez-le, puis rouvrez-le depuis votre dossier Applications.")

    /// Whether the Secretum installed is the one of this application. In doubt, false. It
    /// blocks: never on the main thread.
    static func isCurrent() -> Bool {
        guard let engine = Bundle.main.path(forResource: "engine", ofType: "sh") else { return false }
        return run("/bin/bash", [engine, "current"]).status == 0
    }

    /// Asks `secretum window ACTION`, away from the main thread. Another Secretum than the
    /// one of this application is never asked: with its older detection, values would be
    /// missed without a word (trial of 0.1.0b4, 31/12/2026). Checked each time, since
    /// Secretum can be installed again from the Terminal while the window is open.
    static func ask<Content: Decodable & Sendable>(
        _ action: String, _ request: [String: Any] = [:], as type: Content.Type
    ) async throws -> Content {
        let input = try JSONSerialization.data(withJSONObject: request)
        return try await Task.detached {
            guard !wasMoved else { throw EngineError(message: movedMessage) }
            guard isCurrent() else {
                throw EngineError(
                    message: tr("The Secretum installed on this Mac is not the one of this application. Update it before you work.",
                                "Le Secretum installé sur ce Mac n'est pas celui de cette application. Mettez-le à jour avant de travailler."),
                    outdated: true)
            }
            let finished = run(command, ["window", action], input: input)
            guard let answer = try? JSONDecoder().decode(Answer<Content>.self, from: finished.output)
            else {
                throw EngineError(
                    message: tr("The version of Secretum installed on this Mac does not answer. Update it.",
                                "La version de Secretum installée sur ce Mac ne répond pas. Mettez-la à jour."),
                    outdated: true)
            }
            guard let content = answer.data else {
                throw EngineError(message: sentence(answer.message), cancelled: answer.cancelled ?? false)
            }
            return content
        }.value
    }

    private static func sentence(_ text: String) -> String {
        guard let first = text.first else { return text }
        return first.uppercased() + text.dropFirst() + (text.hasSuffix(".") ? "" : ".")
    }
}
