import Foundation
import FoundationModels

struct StatusPayload: Codable {
    let platformSupported: Bool
    let osSupported: Bool
    let frameworkAvailable: Bool
    let modelAvailable: Bool
    let reason: String
    let recommendedFallback: String
}

struct PolishRequest: Codable {
    let instructions: String?
    let prompt: String
    let temperature: Double?
    let maxTokens: Int?
}

struct PolishResponse: Codable {
    let id: Int?
    let ok: Bool
    let text: String?
    let error: String?
    let latencyMs: Double?
}

private let encoder: JSONEncoder = {
    let value = JSONEncoder()
    value.keyEncodingStrategy = .convertToSnakeCase
    value.outputFormatting = [.withoutEscapingSlashes]
    return value
}()

private let decoder: JSONDecoder = {
    let value = JSONDecoder()
    value.keyDecodingStrategy = .convertFromSnakeCase
    return value
}()

func writeJSON<T: Encodable>(_ value: T) {
    guard let data = try? encoder.encode(value) else { return }
    FileHandle.standardOutput.write(data)
    FileHandle.standardOutput.write(Data([0x0A]))
}

func osSupportsFoundationModels() -> Bool {
    if #available(macOS 26.0, *) {
        return true
    }
    return false
}

func availabilityStatus() -> StatusPayload {
    guard #available(macOS 26.0, *) else {
        return StatusPayload(
            platformSupported: true,
            osSupported: false,
            frameworkAvailable: true,
            modelAvailable: false,
            reason: "os_too_old",
            recommendedFallback: "Qwen2.5 1.5B Instruct"
        )
    }
    switch SystemLanguageModel.default.availability {
    case .available:
        return StatusPayload(
            platformSupported: true,
            osSupported: true,
            frameworkAvailable: true,
            modelAvailable: true,
            reason: "available",
            recommendedFallback: "Qwen2.5 1.5B Instruct"
        )
    case .unavailable(let unavailable):
        let reason: String
        switch unavailable {
        case .deviceNotEligible:
            reason = "device_not_eligible"
        case .appleIntelligenceNotEnabled:
            reason = "apple_intelligence_disabled"
        case .modelNotReady:
            reason = "model_not_ready"
        @unknown default:
            reason = "unavailable"
        }
        return StatusPayload(
            platformSupported: true,
            osSupported: true,
            frameworkAvailable: true,
            modelAvailable: false,
            reason: reason,
            recommendedFallback: "Qwen2.5 1.5B Instruct"
        )
    }
}

@available(macOS 26.0, *)
func runPolish(_ request: PolishRequest, id: Int?) async -> PolishResponse {
    let started = DispatchTime.now().uptimeNanoseconds
    let model = SystemLanguageModel.default
    guard model.isAvailable else {
        return PolishResponse(
            id: id,
            ok: false,
            text: nil,
            error: availabilityStatus().reason,
            latencyMs: nil
        )
    }
    let defaultInstructions = "You are an on-device dictation editor. Correct punctuation, filler words, repeated words, and obvious transcription mistakes. Preserve names, numbers, meaning, and intent. Return only the final text."
    let session = LanguageModelSession(
        model: model,
        instructions: request.instructions ?? defaultInstructions
    )
    let options = GenerationOptions(
        temperature: request.temperature ?? 0.0,
        maximumResponseTokens: request.maxTokens ?? 256
    )
    do {
        // Keep the language model resident between turns while the request is in flight.
        // A fresh session is still created per request so transcripts never leak context.
        session.prewarm(promptPrefix: Prompt(request.prompt))
        let response = try await session.respond(to: request.prompt, options: options)
        let elapsed = Double(DispatchTime.now().uptimeNanoseconds - started) / 1_000_000.0
        return PolishResponse(
            id: id,
            ok: true,
            text: response.content.trimmingCharacters(in: .whitespacesAndNewlines),
            error: nil,
            latencyMs: elapsed
        )
    } catch {
        return PolishResponse(
            id: id,
            ok: false,
            text: nil,
            error: "generation_failed",
            latencyMs: nil
        )
    }
}

@main
struct GroundControlApplePolish {
    static func main() async {
        let args = CommandLine.arguments.dropFirst()
        if args.contains("status") {
            writeJSON(availabilityStatus())
            return
        }
        if args.contains("polish") {
            let input = FileHandle.standardInput.readDataToEndOfFile()
            guard let request = try? decoder.decode(PolishRequest.self, from: input) else {
                writeJSON(PolishResponse(id: nil, ok: false, text: nil, error: "invalid_request", latencyMs: nil))
                return
            }
            if #available(macOS 26.0, *) {
                writeJSON(await runPolish(request, id: nil))
            } else {
                writeJSON(PolishResponse(id: nil, ok: false, text: nil, error: "os_too_old", latencyMs: nil))
            }
            return
        }

        while let line = readLine() {
            guard !line.isEmpty, let data = line.data(using: .utf8) else { continue }
            struct Envelope: Codable {
                let id: Int
                let instructions: String?
                let prompt: String
                let temperature: Double?
                let maxTokens: Int?
            }
            guard let envelope = try? decoder.decode(Envelope.self, from: data) else {
                writeJSON(PolishResponse(id: nil, ok: false, text: nil, error: "invalid_request", latencyMs: nil))
                continue
            }
            let request = PolishRequest(
                instructions: envelope.instructions,
                prompt: envelope.prompt,
                temperature: envelope.temperature,
                maxTokens: envelope.maxTokens
            )
            if #available(macOS 26.0, *) {
                writeJSON(await runPolish(request, id: envelope.id))
            } else {
                writeJSON(PolishResponse(id: envelope.id, ok: false, text: nil, error: "os_too_old", latencyMs: nil))
            }
        }
    }
}
