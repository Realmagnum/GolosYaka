import Foundation
import CryptoKit

enum InferenceType: String, Codable {
    case bundledCLI       // Встроенная GigaAM через transcribe-cli
    case bundledGiga4      // Встроенная GigaAM v4 через gigaam4-cli
    case localWhisperCLI   // Локальная whisper через whisper-cli
    case remoteOpenAI      // Внешний HTTP инференс (llama-swap, OpenAI audio transcriptions, Whisper server)
}

struct RecognitionModel: Identifiable, Codable {
    let id: String
    var name: String
    var systemName: String
    var languageCode: String
    var fileName: String
    var isBundled: Bool
    var sizeMB: Int
    var downloadURL: URL?
    var mirrorURLs: [URL] = []
    var sha256: String? = nil

    /// Primary source first, then mirrors. A file is accepted only when its
    /// SHA-256 matches, so a mirror cannot silently serve different weights.
    var downloadSources: [URL] {
        ([downloadURL].compactMap { $0 }) + mirrorURLs
    }
    
    // Новые поля для кастомных инференсов
    var inferenceType: InferenceType = .localWhisperCLI
    var endpointURL: String? = nil
    var modelIdentifier: String? = nil
    var apiKey: String? = nil
    var isCustom: Bool = false
    
    enum CodingKeys: String, CodingKey {
        case id, name, systemName, languageCode, fileName, isBundled, sizeMB, downloadURL
        case mirrorURLs, sha256
        case inferenceType, endpointURL, modelIdentifier, apiKey, isCustom
    }
    
    init(id: String, name: String, systemName: String, languageCode: String, fileName: String,
         isBundled: Bool, sizeMB: Int, downloadURL: URL?,
         mirrorURLs: [URL] = [], sha256: String? = nil,
         inferenceType: InferenceType = .localWhisperCLI,
         endpointURL: String? = nil, modelIdentifier: String? = nil, apiKey: String? = nil, isCustom: Bool = false) {
        self.id = id
        self.name = name
        self.systemName = systemName
        self.languageCode = languageCode
        self.fileName = fileName
        self.isBundled = isBundled
        self.sizeMB = sizeMB
        self.downloadURL = downloadURL
        self.mirrorURLs = mirrorURLs
        self.sha256 = sha256
        self.inferenceType = inferenceType
        self.endpointURL = endpointURL
        self.modelIdentifier = modelIdentifier
        self.apiKey = apiKey
        self.isCustom = isCustom
    }
    
    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        id = try container.decode(String.self, forKey: .id)
        name = try container.decode(String.self, forKey: .name)
        systemName = try container.decode(String.self, forKey: .systemName)
        languageCode = try container.decode(String.self, forKey: .languageCode)
        fileName = try container.decode(String.self, forKey: .fileName)
        isBundled = try container.decode(Bool.self, forKey: .isBundled)
        sizeMB = try container.decode(Int.self, forKey: .sizeMB)
        downloadURL = try container.decodeIfPresent(URL.self, forKey: .downloadURL)
        mirrorURLs = try container.decodeIfPresent([URL].self, forKey: .mirrorURLs) ?? []
        sha256 = try container.decodeIfPresent(String.self, forKey: .sha256)
        inferenceType = try container.decodeIfPresent(InferenceType.self, forKey: .inferenceType) ?? (isBundled ? .bundledCLI : .localWhisperCLI)
        endpointURL = try container.decodeIfPresent(String.self, forKey: .endpointURL)
        modelIdentifier = try container.decodeIfPresent(String.self, forKey: .modelIdentifier)
        apiKey = try container.decodeIfPresent(String.self, forKey: .apiKey)
        isCustom = try container.decodeIfPresent(Bool.self, forKey: .isCustom) ?? false
    }
}

extension RecognitionModel {
    static let russianGigaAM4 = RecognitionModel(
        id: "ru_giga4",
        name: "RecognitionModel.RussianV4",
        systemName: "GigaAM v4",
        languageCode: "ru",
        fileName: "gigaam4",
        isBundled: true,
        sizeMB: 242,
        downloadURL: nil,
        inferenceType: .bundledGiga4
    )
    static let russianGigaAMDev = RecognitionModel(
        id: "ru_gigaam_dev",
        name: "RecognitionModel.GigaAMDev",
        systemName: "GigaAM-Dev",
        languageCode: "ru",
        fileName: "gigaam-dev.gguf",
        isBundled: false,
        sizeMB: 255,
        downloadURL: URL(string: "https://huggingface.co/alesha-pro/GigaAM-Dev-GGUF/resolve/main/GigaAM-Dev-Q8_0.gguf"),
        mirrorURLs: [URL(string: "https://hf-mirror.com/alesha-pro/GigaAM-Dev-GGUF/resolve/main/GigaAM-Dev-Q8_0.gguf")].compactMap { $0 },
        sha256: "058bf20a7e3ad2184b25178aa4ec00fcaf6f7622d4563641521d0e98f6b7448b",
        inferenceType: .bundledCLI
    )
    static let russianGigaAM = RecognitionModel(
        id: "ru_giga",
        name: "RecognitionModel.Russian",
        systemName: "GigaAM v3",
        languageCode: "ru",
        fileName: "gigaam.gguf",
        isBundled: false,
        sizeMB: 261,
        downloadURL: URL(string: "https://huggingface.co/memoravox/gigaam-v3-e2e-rnnt-gguf/resolve/main/gigaam-v3-e2e-rnnt-Q8_0.gguf"),
        mirrorURLs: [URL(string: "https://hf-mirror.com/memoravox/gigaam-v3-e2e-rnnt-gguf/resolve/main/gigaam-v3-e2e-rnnt-Q8_0.gguf")].compactMap { $0 },
        sha256: "78d63b47723b7f8d78c6113a6ef983b5a86e2a86f6c273e1f5cb6967b1c4467a",
        inferenceType: .bundledCLI
    )
    static let englishTurbo = RecognitionModel(
        id: "en_turbo",
        name: "RecognitionModel.EnglishTurbo",
        systemName: "Whisper Large-v3 Turbo",
        languageCode: "en",
        fileName: "ggml-large-v3-turbo-q8_0.bin",
        isBundled: false,
        sizeMB: 820,
        downloadURL: URL(string: "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q8_0.bin"),
        mirrorURLs: [URL(string: "https://hf-mirror.com/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q8_0.bin")].compactMap { $0 },
        sha256: "317eb69c11673c9de1e1f0d459b253999804ec71ac4c23c17ecf5fbe24e259a1",
        inferenceType: .localWhisperCLI
    )
    static let englishMedium = RecognitionModel(
        id: "en_medium",
        name: "RecognitionModel.EnglishMedium",
        systemName: "Whisper Medium (Q5)",
        languageCode: "en",
        fileName: "ggml-medium-q5_0.bin",
        isBundled: false,
        sizeMB: 510,
        downloadURL: URL(string: "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-medium-q5_0.bin"),
        mirrorURLs: [URL(string: "https://hf-mirror.com/ggerganov/whisper.cpp/resolve/main/ggml-medium-q5_0.bin")].compactMap { $0 },
        sha256: "19fea4b380c3a618ec4723c3eef2eb785ffba0d0538cf43f8f235e7b3b34220f",
        inferenceType: .localWhisperCLI
    )
}

enum ModelDownloadStatus: Equatable {
    case idle
    case connecting
    case progress(writtenMB: Double, totalMB: Double, percent: Int)
    case ready
    case failed

    var localized: String {
        switch self {
        case .idle:
            return ""
        case .connecting:
            return L10n.tr("DownloadStatus.Connecting")
        case .progress(let written, let total, let percent):
            return L10n.format("%.0f / %.0f МБ (%d%%)", written, total, percent)
        case .ready:
            return L10n.tr("DownloadStatus.Ready")
        case .failed:
            return L10n.tr("DownloadStatus.Failed")
        }
    }
}

final class ModelStore: NSObject, ObservableObject {
    static let shared = ModelStore()

    static let builtinCatalog: [RecognitionModel] = [.russianGigaAM4, .russianGigaAMDev, .russianGigaAM, .englishTurbo, .englishMedium]

    /// The optional helper is arm64-only and linked with a macOS 14 minimum.
    /// Keep the universal macOS 13 application usable without launching it.
    static var supportsGigaAM4: Bool {
        #if arch(arm64)
        if #available(macOS 14.0, *) { return true }
        #endif
        return false
    }

    static var defaultModelID: String {
        supportsGigaAM4 ? RecognitionModel.russianGigaAM4.id : RecognitionModel.russianGigaAM.id
    }

    @Published private(set) var customModels: [RecognitionModel] = []
    
    var allModels: [RecognitionModel] {
        Self.builtinCatalog + customModels
    }

    /// Скрываем v4 там, где helper не запустится: иначе выбор модели обещает
    /// качество, а распознавание молча уйдёт на v3.
    var selectableModels: [RecognitionModel] {
        allModels.filter { $0.id != RecognitionModel.russianGigaAM4.id || Self.supportsGigaAM4 }
    }
    
    // Сохраняем обратную совместимость с catalog
    static var catalog: [RecognitionModel] {
        ModelStore.shared.allModels
    }

    @Published var downloadingID: String?
    @Published var downloadProgress: Double = 0
    @Published var downloadStatusState: ModelDownloadStatus = .idle
    @Published var downloadFailed = false

    private var session: URLSession?
    private var task: URLSessionDownloadTask?
    private var downloadCandidates: [URL] = []
    private var downloadCandidateIndex = 0
    private var downloadExpectedSHA256: String?

    override init() {
        super.init()
        let config = URLSessionConfiguration.default
        session = URLSession(configuration: config, delegate: self, delegateQueue: nil)
        loadCustomModels()
        migrateToGigaAM4IfNeeded()
        prepareCompatibilityModelIfNeeded()
    }

    /// На macOS 13 v4 недоступна, поэтому v3 — не «опция для сравнения»,
    /// а рабочий движок. Загружаем её один раз, иначе диктовка молчит.
    private func prepareCompatibilityModelIfNeeded() {
        guard !Self.supportsGigaAM4,
              !isDownloaded(RecognitionModel.russianGigaAM.id) else { return }
        download(RecognitionModel.russianGigaAM.id)
    }

    /// One-time switch from v3 to v4 for users who never picked a model
    /// explicitly; v3 stays in the catalogue for comparison.
    private func migrateToGigaAM4IfNeeded() {
        let key = "recognized.migratedToGiga4"
        guard Self.supportsGigaAM4, !UserDefaults.standard.bool(forKey: key) else { return }
        UserDefaults.standard.set(true, forKey: key)
        if UserDefaults.standard.string(forKey: "recognized.activeModel") == RecognitionModel.russianGigaAM.id {
            activeModelID = RecognitionModel.russianGigaAM4.id
        }
    }

    var activeModelID: String {
        get {
            let stored = UserDefaults.standard.string(forKey: "recognized.activeModel") ?? Self.defaultModelID
            // Не переписываем выбор пользователя: на macOS 14+ он снова станет v4.
            if stored == RecognitionModel.russianGigaAM4.id, !Self.supportsGigaAM4 {
                return RecognitionModel.russianGigaAM.id
            }
            return stored
        }
        set {
            UserDefaults.standard.set(newValue, forKey: "recognized.activeModel")
            objectWillChange.send()
            // v3 поставляется отдельно: выбор модели и есть согласие на загрузку.
            if newValue == RecognitionModel.russianGigaAM.id, !isDownloaded(newValue) {
                download(newValue)
            }
        }
    }

    func model(named id: String) -> RecognitionModel? {
        allModels.first { $0.id == id } ?? allModels.first { $0.name == id }
    }

    // MARK: - Управление кастомными инференсами

    private var customModelsFileURL: URL? {
        AppPaths.applicationSupportDirectory?.appendingPathComponent("custom_inferences.json")
    }

    func addCustomModel(name: String, endpointURL: String, modelIdentifier: String, apiKey: String?) {
        let cleanName = name.trimmingCharacters(in: .whitespacesAndNewlines)
        let cleanEndpoint = endpointURL.trimmingCharacters(in: .whitespacesAndNewlines)
        let cleanModelId = modelIdentifier.trimmingCharacters(in: .whitespacesAndNewlines)
        let cleanKey = apiKey?.trimmingCharacters(in: .whitespacesAndNewlines)

        guard !cleanName.isEmpty, !cleanEndpoint.isEmpty else { return }

        let id = "custom_" + UUID().uuidString.prefix(8)
        if let cleanKey, !cleanKey.isEmpty {
            KeyStore.set(cleanKey, for: "asr.custom.\(id).apiKey")
        }

        let model = RecognitionModel(
            id: id,
            name: cleanName,
            systemName: cleanModelId.isEmpty ? cleanName : cleanModelId,
            languageCode: "ru",
            fileName: "",
            isBundled: false,
            sizeMB: 0,
            downloadURL: nil,
            inferenceType: .remoteOpenAI,
            endpointURL: cleanEndpoint,
            modelIdentifier: cleanModelId,
            apiKey: nil,
            isCustom: true
        )
        customModels.append(model)
        persistCustomModels()
        objectWillChange.send()
    }

    func removeCustomModel(id: String) {
        customModels.removeAll { $0.id == id }
        KeyStore.delete("asr.custom.\(id).apiKey")
        if activeModelID == id {
            activeModelID = Self.defaultModelID
        }
        persistCustomModels()
        objectWillChange.send()
    }

    private func persistCustomModels() {
        let sanitized = customModels.map { m -> RecognitionModel in
            var copy = m
            copy.apiKey = nil
            return copy
        }
        guard let url = customModelsFileURL,
              let data = try? JSONEncoder().encode(sanitized) else { return }
        try? data.write(to: url, options: .atomic)
    }

    private func loadCustomModels() {
        guard let url = customModelsFileURL,
              let data = try? Data(contentsOf: url),
              var list = try? JSONDecoder().decode([RecognitionModel].self, from: data) else { return }
        var migrated = false
        for i in list.indices {
            if let legacyKey = list[i].apiKey?.trimmingCharacters(in: .whitespacesAndNewlines), !legacyKey.isEmpty {
                KeyStore.set(legacyKey, for: "asr.custom.\(list[i].id).apiKey")
                list[i].apiKey = nil
                migrated = true
            }
        }
        customModels = list
        if migrated {
            persistCustomModels()
        }
    }

    private var modelsDir: URL {
        AppPaths.modelsDirectory
            ?? FileManager.default.temporaryDirectory.appendingPathComponent("GolosYaka/Models", isDirectory: true)
    }

    func localModelPath(for id: String) -> String? {
        guard let model = model(named: id) else { return nil }
        if let bundled = Bundle.main.path(forResource: model.fileName, ofType: nil) {
            return bundled
        }
        let path = modelsDir.appendingPathComponent(model.fileName).path
        return FileManager.default.fileExists(atPath: path) ? path : nil
    }

    func isDownloaded(_ id: String) -> Bool {
        guard let model = model(named: id), !model.isBundled else { return true }
        return FileManager.default.fileExists(atPath: modelsDir.appendingPathComponent(model.fileName).path)
    }

    func download(_ id: String) {
        guard let model = model(named: id), !model.downloadSources.isEmpty, !isDownloaded(id) else { return }
        if downloadingID == id { return }
        if downloadingID != nil { cancel() }
        downloadFailed = false
        downloadingID = id
        downloadCandidates = model.downloadSources
        downloadCandidateIndex = 0
        downloadExpectedSHA256 = model.sha256
        downloadProgress = 0
        AppLogger.shared.info("Models", "Начало скачивания модели",
                              details: "\(id) — \(sizeMB(for: model)) МБ, источников: \(downloadCandidates.count)")
        startNextDownload()
    }

    private func startNextDownload() {
        guard let id = downloadingID, downloadCandidateIndex < downloadCandidates.count else {
            failDownload(reason: "все источники недоступны")
            return
        }
        let url = downloadCandidates[downloadCandidateIndex]
        downloadStatusState = .connecting
        downloadProgress = 0
        AppLogger.shared.info("Models", "Источник модели",
                              details: "\(id), попытка \(downloadCandidateIndex + 1)/\(downloadCandidates.count): \(url.host ?? "?")")
        task?.cancel()
        task = session?.downloadTask(with: url)
        task?.resume()
    }

    private func advanceDownload(reason: String) {
        guard downloadingID != nil else { return }
        AppLogger.shared.warn("Models", "Источник модели недоступен, пробую следующий",
                              details: "\(downloadingID ?? "?") — \(reason)")
        downloadCandidateIndex += 1
        task = nil
        startNextDownload()
    }

    private func failDownload(reason: String) {
        AppLogger.shared.error("Models", "Не удалось скачать модель", details: "\(downloadingID ?? "?") — \(reason)")
        downloadCandidates = []
        downloadCandidateIndex = 0
        downloadExpectedSHA256 = nil
        task = nil
        downloadProgress = 0
        downloadingID = nil
        downloadStatusState = .failed
        downloadFailed = true
    }

    private func finishDownload(destination: URL) {
        downloadCandidates = []
        downloadCandidateIndex = 0
        downloadExpectedSHA256 = nil
        task = nil
        downloadingID = nil
        downloadProgress = 0
        downloadStatusState = .ready
        downloadFailed = false
        AppLogger.shared.info("Models", "Модель скачана и проверена", details: destination.lastPathComponent)
    }

    private func sizeMB(for model: RecognitionModel) -> Int { model.sizeMB }

    func cancel() {
        task?.cancel()
        task = nil
        downloadCandidates = []
        downloadCandidateIndex = 0
        downloadExpectedSHA256 = nil
        downloadingID = nil
        downloadProgress = 0
        downloadStatusState = .idle
    }

    static func sha256Hex(_ data: Data) -> String {
        SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
    }

    static func sha256Hex(of url: URL) throws -> String {
        let handle = try FileHandle(forReadingFrom: url)
        defer { try? handle.close() }
        var hasher = SHA256()
        while true {
            let chunk = try handle.read(upToCount: 4 << 20) ?? Data()
            if chunk.isEmpty { break }
            hasher.update(data: chunk)
        }
        return hasher.finalize().map { String(format: "%02x", $0) }.joined()
    }

    func remove(_ id: String) {
        guard let model = model(named: id), !model.isBundled else { return }
        let path = modelsDir.appendingPathComponent(model.fileName).path
        if FileManager.default.fileExists(atPath: path) { try? FileManager.default.removeItem(atPath: path) }
        if activeModelID == id { activeModelID = Self.defaultModelID }
        objectWillChange.send()
    }
}

extension ModelStore: URLSessionDownloadDelegate {
    func urlSession(_ session: URLSession, downloadTask: URLSessionDownloadTask, didWriteData bytesWritten: Int64, totalBytesWritten: Int64, totalBytesExpectedToWrite: Int64) {
        guard downloadTask === task, totalBytesExpectedToWrite > 0 else { return }
        DispatchQueue.main.async {
            self.downloadProgress = Double(totalBytesWritten) / Double(totalBytesExpectedToWrite)
            let mbW = Double(totalBytesWritten) / (1024.0 * 1024.0)
            let mbT = Double(totalBytesExpectedToWrite) / (1024.0 * 1024.0)
            let pct = Int(self.downloadProgress * 100.0)
            self.downloadStatusState = .progress(writtenMB: mbW, totalMB: mbT, percent: pct)
        }
    }

    func urlSession(_ session: URLSession, downloadTask: URLSessionDownloadTask, didFinishDownloadingTo location: URL) {
        guard downloadTask === task,
              let id = downloadingID,
              let model = self.model(named: id) else { return }
        do {
            try FileManager.default.createDirectory(at: modelsDir, withIntermediateDirectories: true)
            let staging = modelsDir.appendingPathComponent(".partial-\(model.fileName)")
            if FileManager.default.fileExists(atPath: staging.path) { try? FileManager.default.removeItem(at: staging) }
            try FileManager.default.moveItem(at: location, to: staging)
            if let expected = downloadExpectedSHA256 {
                let actual = try Self.sha256Hex(of: staging)
                guard actual == expected else {
                    try? FileManager.default.removeItem(at: staging)
                    DispatchQueue.main.async {
                        guard self.downloadingID == id else { return }
                        self.advanceDownload(reason: "SHA-256 не совпал: \(actual.prefix(12))…")
                    }
                    return
                }
            }
            let dest = modelsDir.appendingPathComponent(model.fileName)
            DispatchQueue.main.async {
                guard self.downloadingID == id else {
                    try? FileManager.default.removeItem(at: staging)
                    return
                }
                do {
                    if FileManager.default.fileExists(atPath: dest.path) {
                        try FileManager.default.removeItem(at: dest)
                    }
                    try FileManager.default.moveItem(at: staging, to: dest)
                    self.finishDownload(destination: dest)
                } catch {
                    self.failDownload(reason: "сохранение \(id): \(error.localizedDescription)")
                }
            }
        } catch {
            DispatchQueue.main.async {
                self.failDownload(reason: "сохранение \(id): \(error.localizedDescription)")
            }
        }
    }

    func urlSession(_ session: URLSession, task: URLSessionTask, didCompleteWithError error: (any Error)?) {
        guard let error, task === self.task else { return }
        DispatchQueue.main.async {
            self.advanceDownload(reason: error.localizedDescription)
        }
    }
}