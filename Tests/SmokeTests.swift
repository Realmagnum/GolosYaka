// Локальный smoke-набор GolosYaka.
//
// Запускается без Xcode: `./scripts/run-tests.sh` компилирует приложение как модуль
// с `-enable-testing` и прогоняет проверки ниже. Полный набор на Swift Testing
// (GolosYakaTests/GolosYakaTests.swift) выполняется в CI через xcodebuild, где есть Xcode.
//
// Правило: каждая проверка — чистая функция без сети, UI и доступа к диску.

import Foundation
import AppKit
@testable import GolosYaka

// MARK: - Минимальный assert-раннер

final class SmokeRunner {
    private(set) var passed = 0
    private(set) var failed = 0
    private var failures: [String] = []

    func expect(_ condition: @autoclosure () -> Bool, _ message: String, file: StaticString = #fileID, line: UInt = #line) {
        if condition() {
            passed += 1
        } else {
            failed += 1
            failures.append("\(file):\(line) — \(message)")
        }
    }

    func expectEqual<T: Equatable>(_ lhs: @autoclosure () -> T, _ rhs: @autoclosure () -> T, _ message: String, file: StaticString = #fileID, line: UInt = #line) {
        let left = lhs()
        let right = rhs()
        expect(left == right, "\(message): получили \(left), ожидали \(right)", file: file, line: line)
    }

    func report() -> Int32 {
        for failure in failures {
            print("  ✗ \(failure)")
        }
        print("")
        print(failed == 0 ? "✅ Smoke-тесты: \(passed) проверок, 0 падений" : "❌ Smoke-тесты: \(passed) прошло, \(failed) упало")
        return failed == 0 ? 0 : 1
    }
}

// MARK: - Проверки

let runner = SmokeRunner()
let r = runner

// Разовый выбор провайдера по умолчанию основной; кэш изолирован без сохранения ключей.
do {
    let state = AISelectionToolbarState()
    r.expectEqual(state.providerChoice, .primary, "Новая палитра выбирает основной провайдер")
    state.providerChoice = .backup
    r.expectEqual(AISelectionToolbarState().providerChoice, .primary, "Выбор резерва не переносится в новую палитру")
    func config(_ model: String = "model", key: String = "secret-a") -> AIProviderConfig {
        AIProviderConfig(baseURL: "https://example.com/v1", apiKey: key, model: model,
                         reasoningEffort: .off, thinkingBudgetMode: .off, maxTokens: 100)
    }
    let primary = AICache.providerID(for: config(), choice: .primary)
    r.expect(primary != AICache.providerID(for: config(), choice: .backup), "Кэш основного и резервного изолирован")
    r.expect(primary != AICache.providerID(for: config("other"), choice: .primary), "Смена модели инвалидирует кэш")
    r.expectEqual(primary, AICache.providerID(for: config(key: "secret-b"), choice: .primary), "API-ключ не входит в идентификатор кэша")
    r.expect(!primary.contains("secret-a"), "Кэш не содержит секретов")
}

// Модельные списки провайдеров изолированы по ID.
do {
    let cache = ["provider-a": ["a-model"], "provider-b": ["b-model"]]
    r.expectEqual(AIProviderStore.cachedModels(for: "provider-a", in: cache), ["a-model"], "Кэш возвращает список выбранного провайдера")
    r.expectEqual(AIProviderStore.cachedModels(for: "provider-b", in: cache), ["b-model"], "Смена провайдера не показывает список предыдущего")
    r.expectEqual(AIProviderStore.cachedModels(for: "provider-c", in: cache), [], "Для нового провайдера список пуст")
}

// Показываем миграцию только если в архиве остался WAV без AAC-пары.
do {
    r.expect(AudioStorageMigrator.hasUnmigratedWAV(["note.wav"], existingFileNames: ["note.wav"]), "Несжатый WAV требует миграции")
    r.expect(!AudioStorageMigrator.hasUnmigratedWAV(["note.wav"], existingFileNames: ["note.wav", "note.m4a"]), "WAV с AAC-парой не требует миграции")
    r.expect(!AudioStorageMigrator.hasUnmigratedWAV([], existingFileNames: []), "Новый архив без WAV не показывает миграцию")
}

func timedWords(_ texts: [String]) -> [TimedWord] {
    texts.enumerated().map { TimedWord(text: $0.element, start: Double($0.offset), end: Double($0.offset) + 1) }
}

func wordRanges(_ text: String, _ words: [TimedWord]) -> [NSRange] {
    SyncedTextView.Coordinator(onSeek: { _ in }).wordRanges(text: text, words: words)
}

// TextFormatter: абзацы
r.expectEqual(TextFormatter.formatIntoParagraphs(""), "", "Пустой текст остаётся пустым")
r.expectEqual(TextFormatter.formatIntoParagraphs("просто строка"), "просто строка", "Текст без пунктуации не меняется")
r.expectEqual(
    TextFormatter.formatIntoParagraphs("Привет. Как дела? Хорошо!"),
    "Привет. Как дела? Хорошо!",
    "Три предложения — один абзац"
)
r.expectEqual(
    TextFormatter.formatIntoParagraphs("Первое. Второе. Третье. Четвертое."),
    "Первое. Второе. Третье.\n\nЧетвертое.",
    "Разрыв абзаца после третьего предложения"
)
r.expectEqual(
    TextFormatter.formatIntoParagraphs("— Привет. — Здравствуй!"),
    "— Привет.\n\n— Здравствуй!",
    "Реплики диалога — отдельные абзацы"
)

// TextFormatter: числа
r.expectEqual(TextFormatter.normalizeRussianNumbers("у меня двадцать пять файлов"), "у меня 25 файлов", "Составное число")
r.expectEqual(TextFormatter.normalizeRussianNumbers("двадцать пять тысяч сто двадцать три"), "25123", "Большое число")
r.expectEqual(TextFormatter.normalizeRussianNumbers("пять миллионов триста тысяч"), "5300000", "Миллионы")
r.expectEqual(
    TextFormatter.normalizeRussianNumbers("пятый этаж, двадцать пять процентов."),
    "пятый этаж, 25 процентов.",
    "Порядковые числительные не трогаем"
)
r.expectEqual(TextFormatter.normalizeRussianNumbers("двадцать, пять, шесть и семь"), "20, 5, 6 и 7", "Числа через запятую")

// Границы чанков
r.expectEqual(
    AudioCapture.removeBoundaryDuplicate(previous: "... мы проверили этот код", current: "этот код и нашли ошибку"),
    "и нашли ошибку",
    "Дубль на стыке чанков удаляется"
)
r.expectEqual(
    AudioCapture.removeBoundaryDuplicate(previous: "... открыли настройки", current: "снова открыли настройки"),
    "снова открыли настройки",
    "Разные слова на стыке остаются"
)
r.expectEqual(
    AudioCapture.removeBoundaryDuplicate(previous: "да", current: "да, конечно"),
    "да, конечно",
    "Короткое совпадение не режется"
)

// Тайминги
do {
    let mapping = AudioCapture.TimeIntervalMapping(
        compressedStart: 0.0,
        compressedEnd: 1.0,
        originalStart: 0.0,
        originalEnd: 3.5
    )
    let result = AudioCapture.ClampedAudioResult(url: URL(fileURLWithPath: "/tmp/fake.wav"), mappings: [mapping])
    r.expectEqual(result.mapCompressedToOriginal(0.5), 0.5, "Тайминг внутри сегмента")
    r.expectEqual(result.mapCompressedToOriginal(1.5), 4.0, "Тайминг за пределами сегмента")
}

do {
    let words = timedWords(["а", "б", "в"])
    let result = AudioCapture.interpolateTimings(words, from: 1.0, to: 4.0)
    r.expectEqual(result.count, 3, "Интерполяция сохраняет число слов")
    r.expectEqual(result[0].start, 1.0, "Интерполяция стартует с начала диапазона")
    r.expect(result[2].end <= 4.001, "Интерполяция не выходит за диапазон")
    for i in 1..<result.count {
        r.expect(result[i].start >= result[i - 1].end, "Слова не перекрываются")
        r.expect(result[i].end > result[i].start, "Длительность слова положительная")
    }
}

do {
    let msWords = [TimedWord(text: "Привет", start: 0, end: 7650.5), TimedWord(text: "мир", start: 7650.5, end: 8000)]
    let normalized = AudioCapture.normalizedWords(msWords, duration: 7.6)
    r.expectEqual(normalized[0].end, 7.6505, "Миллисекунды конвертируются в секунды")
    r.expectEqual(normalized[1].start, 7.6505, "Начало второго слова тоже конвертируется")

    let seconds = [TimedWord(text: "Так,", start: 0.76, end: 1.04), TimedWord(text: "звук", start: 1.2, end: 1.48)]
    r.expectEqual(AudioCapture.normalizedWords(seconds, duration: 6.6), seconds, "Секунды остаются как есть")
}

// Парсинг verbose_json от удаленного OpenAI-совместимого сервера
do {
    let flat: [String: Any] = [
        "text": "Привет мир",
        "words": [
            ["word": "Привет", "start": 0.1, "end": 0.8],
            ["word": "мир", "start": 1.0, "end": 1.8]
        ]
    ]
    let flatWords = AudioCapture.parseRemoteWords(flat)
    r.expectEqual(flatWords.map(\.text), ["Привет", "мир"], "Плоский words читается")
    r.expectEqual(flatWords[1].end, 1.8, "Таймкод последнего слова сохраняется")

    let segmented: [String: Any] = [
        "segments": [
            [
                "start": 0.0,
                "end": 2.0,
                "words": [
                    ["text": "Привет", "start": "0.2", "end": "0.9"],
                    ["text": "мир", "start": 1.0, "end": 1.8]
                ]
            ]
        ]
    ]
    let segWords = AudioCapture.parseRemoteWords(segmented)
    r.expectEqual(segWords.map(\.text), ["Привет", "мир"], "Слова из segments читаются")
    r.expectEqual(segWords[0].start, 0.2, "Строковые таймкоды парсятся")

    let whisperCpp: [String: Any] = [
        "transcription": [
            ["text": "Привет", "offsets": ["from": 100, "to": 800]],
            ["text": "мир", "offsets": ["from": 1000, "to": 1800]]
        ]
    ]
    let msWords = AudioCapture.parseRemoteWords(whisperCpp)
    r.expectEqual(msWords[0].start, 0.1, "Миллисекунды whisper.cpp конвертируются в секунды")
    r.expectEqual(msWords[1].end, 1.8, "Миллисекунды конца тоже конвертируются")

    let sparse: [String: Any] = [
        "words": [
            ["word": "", "start": 0.1, "end": 0.8],
            ["word": "слово"],
            ["word": "ок", "start": 1.0, "end": 1.5]
        ]
    ]
    r.expectEqual(AudioCapture.parseRemoteWords(sparse).map(\.text), ["ок"], "Пустые и бессрочные записи пропускаются")
}

// Субтитры
do {
    let words = [
        TimedWord(text: "Привет,", start: 0.0, end: 0.5),
        TimedWord(text: "мир.", start: 0.5, end: 1.0),
        TimedWord(text: "Как", start: 1.5, end: 1.7),
        TimedWord(text: "дела?", start: 1.7, end: 2.2)
    ]
    let cues = AudioCapture.makeSubtitleCues(from: words)
    r.expectEqual(cues.count, 2, "Две фразы — две реплики")
    r.expectEqual(cues[0].text, "Привет, мир.", "Первая реплика собрана")
    r.expectEqual(cues[1].text, "Как дела?", "Вторая реплика собрана")

    let srt = AudioCapture.srtContent(cues: [SubtitleCue(start: 0.0, end: 2.36, text: "Привет, это проверка")])
    r.expectEqual(srt, "1\n00:00:00,000 --> 00:00:02,360\nПривет, это проверка\n\n", "SRT форматируется верно")

    let vtt = AudioCapture.vttContent(cues: [SubtitleCue(start: 1.5, end: 3.0, text: "Текст")])
    r.expect(vtt.hasPrefix("WEBVTT\n\n"), "VTT начинается с заголовка")
    r.expect(vtt.contains("00:00:01.500 --> 00:00:03.000"), "VTT использует точку в таймкоде")

    r.expectEqual(AudioCapture.srtTime(3661.5), "01:01:01,500", "SRT-время")
    r.expectEqual(AudioCapture.vttTime(3661.5), "01:01:01.500", "VTT-время")
}

// Сравнение версий апдейтера
r.expectEqual(AudioCapture.compareVersions("v1.12.2", "1.12.1"), .orderedDescending, "Новая версия больше")
r.expectEqual(AudioCapture.compareVersions("1.10.0", "1.12.1"), .orderedAscending, "Старая версия меньше")
r.expectEqual(AudioCapture.compareVersions("1.12.1", "1.12.1"), .orderedSame, "Равные версии")
r.expectEqual(AudioCapture.compareVersions("2.0", "1.99.9"), .orderedDescending, "Разная длина версий")

// Доверие к источнику обновлений
r.expect(AudioCapture.isTrustedReleaseAsset(URL(string: "https://github.com/Realmagnum/GolosYaka/releases/download/v1/dmg")!), "GitHub-ассет доверенный")
r.expect(AudioCapture.isTrustedReleaseAsset(URL(string: "https://objects.githubusercontent.com/file")!), "CDN GitHub доверенный")
r.expect(!AudioCapture.isTrustedReleaseAsset(URL(string: "http://github.com/file")!), "HTTP не доверяем")
r.expect(!AudioCapture.isTrustedReleaseAsset(URL(string: "https://evil.example.com/GolosYaka.dmg")!), "Чужой хост не доверяем")

// Выравнивание слов
do {
    let text = "Привет! Это проверка."
    let ranges = wordRanges(text, timedWords(["Привет!", "Это", "проверка."]))
    r.expectEqual(ranges.count, 3, "Три слова — три диапазона")
    r.expectEqual(ranges[0], NSRange(location: 0, length: 7), "Первый диапазон точный")
    r.expectEqual(ranges[2], NSRange(location: 12, length: 9), "Третий диапазон точный")

    let replaced = wordRanges("привет Tailscale мир", timedWords(["привет", "тейлскейл", "мир"]))
    r.expectEqual(replaced[1], NSRange(location: 7, length: 9), "Заменённый термин занимает весь промежуток")

    let missing = wordRanges("привет мир", timedWords(["привет", "неттакого", "мир"]))
    r.expectEqual(missing[1].location, NSNotFound, "Отсутствующее слово — NSNotFound")

    r.expect(wordRanges("", timedWords(["слово"])).isEmpty, "Пустой текст — нет диапазонов")
}

// Поиск по транскрипту
do {
    let words = timedWords(["Привет", "мир", "ПРИВЕТ", "дом"])
    r.expectEqual(TranscriptSearch.matchedWordIndices(in: words, query: "привет"), [0, 2], "Поиск без учёта регистра")
    r.expectEqual(TranscriptSearch.matchedWordIndices(in: timedWords(["прилетел", "привет", "ушёл"]), query: "при"), [0, 1], "Поиск по подстроке")
    r.expectEqual(TranscriptSearch.matchedWordIndices(in: timedWords(["еле", "ёлка", "ёж"]), query: "е"), [0, 1, 2], "Поиск без учёта диакритики")
    r.expect(TranscriptSearch.matchedWordIndices(in: words, query: "").isEmpty, "Пустой запрос — нет совпадений")
    r.expectEqual(TranscriptSearch.matchedRanges(in: "кот пошёл к коту за котёнком", query: "кот").count, 3, "Все вхождения в тексте")
    r.expect(TranscriptSearch.matchedRanges(in: "текст", query: "").isEmpty, "Пустой запрос в тексте — нет совпадений")
}

// Ренейм и миграция данных
r.expectEqual(AppPaths.folderName, "GolosYaka", "Каталог данных нового бренда")
r.expectEqual(AppPaths.legacyFolderName, "Golosok", "Каталог предыдущей версии")
r.expectEqual(LegacyMigration.legacyBundleIdentifier, "kozak-developer.Golosok", "Bundle id предыдущей версии")

// Дашборд
do {
    let empty = DashboardCalculator.calculate(from: [])
    r.expectEqual(empty.totalNotes, 0, "Пустая история — 0 заметок")
    r.expectEqual(empty.hoursSaved, "0.00", "Пустая история — 0 часов")
    r.expectEqual(empty.levelName, "НОВИЧОК", "Стартовый уровень")
    r.expectEqual(empty.wpm, 0, "Пустая история — 0 wpm")
}

// Диагностика ИИ-провайдеров
do {
    let timeout = NSError(domain: NSURLErrorDomain, code: NSURLErrorTimedOut, userInfo: nil)
    let reason = AIService.describeTransportError(timeout)
    r.expect(reason.contains("тайм-аут"), "Тайм-аут прямо назван в причине сбоя")
    r.expect(reason.contains("-1001"), "Код NSURLErrorTimedOut сохранён в причине")

    let other = NSError(domain: NSURLErrorDomain, code: NSURLErrorNotConnectedToInternet, userInfo: nil)
    r.expect(!AIService.describeTransportError(other).contains("тайм-аут"), "Другая сетевая ошибка не выдаётся за тайм-аут")

    let flat = AIService.parseModelIDs(["data": [["id": "gpt-6-luna"], ["id": "gemini-3.5"]]])
    r.expectEqual(flat, ["gpt-6-luna", "gemini-3.5"], "Список моделей из data[].id")
    let nested = AIService.parseModelIDs(["models": [["name": "assistant"]]])
    r.expectEqual(nested, ["assistant"], "Список моделей из models[].name")
    r.expect(AIService.parseModelIDs(["data": []]).isEmpty, "Пустой список моделей")

    let modelsFail = AIProviderCheckStage(kind: .models, ok: false, elapsedMs: 15, detail: "HTTP 404")
    let chatOK = AIProviderCheckStage(kind: .chat, ok: true, elapsedMs: 1200, detail: "генерация 4 симв.")
    let check = AIProviderCheck(baseURL: "https://example.invalid/v1", model: "m", stages: [modelsFail, chatOK])
    r.expect(check.isUsable, "Провайдер годен, если работает чат, даже без /models")
    r.expect(check.technicalSummary.contains("models: fail"), "В сводке виден сбой /models")
    r.expect(check.technicalSummary.contains("chat: ok"), "В сводке виден успех чата")
    let badChat = AIProviderCheck(baseURL: "x", model: "m", stages: [modelsFail, AIProviderCheckStage(kind: .chat, ok: false, elapsedMs: 15000, detail: "тайм-аут")])
    r.expect(!badChat.isUsable, "Провайдер не годен при сбое чата")
}

// Режим отображения логов
r.expectEqual(LogDisplayMode(rawValue: "window"), .window, "Режим отдельного окна читается из настроек")
r.expectEqual(LogDisplayMode(rawValue: "unknown"), nil, "Неизвестный режим не ломает переключатель")
r.expectEqual(LogDisplayMode.section.rawValue, "section", "Режим раздела читается из настроек")

// Экономичное хранилище аудио
do {
    let id = UUID()
    let dir = URL(fileURLWithPath: "/tmp/golosyaka-audio-storage-test")
    let resolved = AudioStorage.url(for: id, in: dir)
    r.expectEqual(resolved?.lastPathComponent, "\(id.uuidString).wav", "Без сжатого файла используется legacy WAV-путь")
    r.expectEqual(AudioStorage.audioID(from: resolved!), id, "ID записи восстанавливается из имени файла")
    r.expect(AudioStorage.audioID(from: URL(fileURLWithPath: "/tmp/not-a-uuid.wav")) == nil, "Некорректное имя файла не ломает миграцию")
    r.expectEqual(AudioStorage.compressedExtension, "m4a", "Сжатое хранилище — m4a")
    r.expectEqual(AudioStorage.aacBitrate, 24_000, "AAC 24 кбит/с")

    func appendLE(_ data: inout Data, _ value: Int, _ count: Int) {
        for i in 0..<count { data.append(UInt8((value >> (8 * i)) & 0xff)) }
    }
    func fakeWAV(dataSize: Int) -> Data {
        var d = Data()
        d.append(contentsOf: Array("RIFF".utf8)); appendLE(&d, 36 + dataSize, 4)
        d.append(contentsOf: Array("WAVE".utf8))
        d.append(contentsOf: Array("fmt ".utf8)); appendLE(&d, 16, 4)
        d.append(contentsOf: [1, 0, 1, 0]); appendLE(&d, 16_000, 4); appendLE(&d, 32_000, 4)
        d.append(contentsOf: [2, 0, 16, 0])
        d.append(contentsOf: Array("data".utf8)); appendLE(&d, dataSize, 4)
        if dataSize > 0 { d.append(contentsOf: [UInt8](repeating: 0, count: min(dataSize, 16))) }
        return d
    }

    r.expectEqual(AudioStorage.validate(fakeWAV(dataSize: 100), extension: "wav", totalBytes: 144), .valid,
                  "WAV с данными валиден")
    r.expectEqual(AudioStorage.validate(fakeWAV(dataSize: 0), extension: "wav", totalBytes: 44), .empty,
                  "WAV с нулевой data-частью распознаётся как пустой")
    r.expectEqual(AudioStorage.validate(Data([1, 2, 3]), extension: "wav", totalBytes: 3), .unreadable,
                  "Битый заголовок — не пустой, а нечитаемый файл")
    r.expectEqual(AudioStorage.validate(Data([1, 2, 3]), extension: "m4a", totalBytes: 2000), .valid,
                  "Для m4a валидация по заголовку не применяется")
}

// Формат вывода gigaam4-cli совместим с караоке-парсером
do {
    let output = """
    audio: /tmp/test.wav
    run: ok
    text: Основной религией в Молдавии является православное христианство.
      [   2.60 ->    2.64] p=1.000 ▁О
      [   2.68 ->    2.72] p=1.000 с
      [   2.76 ->    2.80] p=1.000 нов
      [   2.92 ->    2.96] p=1.000 ной
      [   3.12 ->    3.16] p=1.000 ▁религией
      [   3.64 ->    3.68] p=1.000 ▁в
      [   3.76 ->    3.80] p=1.000 ▁Молдавии
    tokens: 7
    """
    let words = AudioCapture.parseGigaAMTokens(output)
    r.expectEqual(words.count, 4, "gigaam4-cli: слова собираются по ▁")
    r.expectEqual(words.first?.text, "Основной", "Первое слово склеено из субтокенов")
    r.expect(abs((words.first?.start ?? 0) - 2.60) < 0.001, "Начало слова из токена")
    r.expectEqual(words.last?.text, "Молдавии", "Последнее слово")
}

// Разбор VAD-границ от gigaam4-cli
do {
    let json = #"{"duration":13.133,"boundaries":[[1.68,8.04],[8.48,13.133]]}"#
    let parsed = AudioCapture.parseVADBoundaries(json)
    r.expectEqual(parsed?.count, 2, "VAD JSON: две границы")
    r.expect(abs((parsed?.first?.start ?? 0) - 1.68) < 0.001, "VAD JSON: начало первой границы")
    r.expect(abs((parsed?.last?.end ?? 0) - 13.133) < 0.001, "VAD JSON: конец последней границы")
    r.expect(AudioCapture.parseVADBoundaries("not json") == nil, "Битый VAD JSON -> fallback")
    r.expect(AudioCapture.parseVADBoundaries(#"{"duration":1,"boundaries":[]}"#) == nil,
             "Пустые VAD-границы -> fallback")
}

// Гибридный чанкинг: VAD-границы упаковываются в окна <= 24.25 с с overlap
do {
    let windows = AudioCapture.hybridWindows(
        boundaries: [(10, 12), (13, 20), (40, 60)],
        totalDuration: 61
    )
    r.expectEqual(windows.count, 2, "Две VAD-группы -> два окна")
    r.expect(abs(windows[0].start - 9.25) < 0.001, "Overlap 0.75 с перед первой границей")
    r.expect(abs(windows[0].end - 20.2) < 0.001, "Короткие сегменты склеиваются + pad 0.2")
    r.expect(abs(windows[1].start - 39.25) < 0.001, "Второе окно начинается с overlap")
    r.expect(abs(windows[1].end - 60.2) < 0.001, "Второе окно заканчивается на границе речи + pad")

    // Раньше длинная непрерывная речь обрезалась по maxWindow и теряла хвост.
    let capped = AudioCapture.hybridWindows(boundaries: [(0, 30)], totalDuration: 30)
    r.expectEqual(capped.count, 2, "Длинная граница делится на окна, а не обрезается")
    r.expect(abs(capped[0].end - 24.25) < 0.001, "Окно не длиннее 24.25 с")
    r.expect(abs(capped[1].end - 30) < 0.001, "Хвост речи сохраняется до конца записи")
    r.expect(abs(capped[0].end - capped[1].start - 0.75) < 0.001, "Окна перекрываются")

    let empty = AudioCapture.hybridWindows(boundaries: [], totalDuration: 10)
    r.expect(empty.isEmpty, "Без VAD-границ гибрид не применяется")
}

// ASR safety: malformed VAD, failed helpers, pipe draining, model fallback.
do {
    let long = AudioCapture.hybridWindows(boundaries: [(0, 75)], totalDuration: 75)
    r.expectEqual(long.count, 4, "Длинная речь покрывается несколькими окнами")
    r.expectEqual(long.last?.end, 75, "Речь до конца записи не теряется")
    for (index, window) in long.enumerated() {
        r.expect(window.end - window.start <= 24.25, "Окно не превышает лимит инференса")
        if index > 0 {
            r.expect(abs(long[index - 1].end - window.start - 0.75) < 0.00001, "Разбиение сохраняет перекрытие")
        }
    }
    r.expect(AudioCapture.hybridWindows(boundaries: [(0, 1)], totalDuration: 2, maxWindow: 0.75).isEmpty,
             "Некорректный лимит не зацикливает нарезку")
    for json in [#"{"boundaries":[[-1,2]]}"#,
                 #"{"boundaries":[[4,5],[1,2]]}"#,
                 #"{"boundaries":[[0,1],[2]]}"#] {
        r.expect(AudioCapture.parseVADBoundaries(json) == nil, "Повреждённый VAD -> старый чанкер")
    }
    r.expectEqual(AudioCapture.parseVADBoundaries(#"{"boundaries":[[0,1],[2,3]]}"#)?.count, 2,
                  "Корректный VAD сохраняется")
    r.expect(AudioCapture.runCLIProcess("/bin/sh", arguments: ["-c", "printf 'text: partial'; exit 1"]).isEmpty,
             "Сбой helper не возвращает частичный успех")
    r.expect(AudioCapture.runCLIProcess("/does/not/exist", arguments: []).isEmpty,
             "Ошибка запуска helper triggers fallback")
    let large = AudioCapture.runCLIProcess("/bin/sh", arguments: ["-c", "head -c 262144 /dev/zero | tr '\\0' x"])
    r.expectEqual(large.count, 262144, "Канал вычитывается до waitUntilExit")
    r.expectEqual(AudioCapture.runCLIProcess("/bin/sh", arguments: ["-c", "printf 'text: \\n'"]), "text: \n",
                  "Успешная тишина не считается сбоем helper")
    let expectedDefault = ModelStore.supportsGigaAM4 ? RecognitionModel.russianGigaAM4.id : RecognitionModel.russianGigaAM.id
    r.expectEqual(ModelStore.defaultModelID, expectedDefault, "Модель по умолчанию соответствует поддержке v4")
    r.expectEqual(ModelStore.shared.selectableModels.contains { $0.id == RecognitionModel.russianGigaAM4.id },
                  ModelStore.supportsGigaAM4, "Выбор v4 показывается только там, где helper запустится")
    // v3 не входит в DMG: она скачивается при явном выборе.
    r.expect(!RecognitionModel.russianGigaAM.isBundled, "GigaAM v3 не поставляется в бандле")
    r.expect(RecognitionModel.russianGigaAM.downloadURL != nil, "GigaAM v3 доступна для загрузки по требованию")
    r.expectEqual(RecognitionModel.russianGigaAM.inferenceType.rawValue, InferenceType.bundledCLI.rawValue,
                  "Скачанная v3 запускается через transcribe-cli")
    // Основной источник и зеркало; модель принимается только по SHA-256.
    r.expectEqual(ModelStore.sha256Hex(Data("abc".utf8)),
                  "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
                  "SHA-256 известного образца")
    let v3Sources = RecognitionModel.russianGigaAM.downloadSources
    r.expectEqual(v3Sources.count, 2, "У v3 есть основной источник и зеркало")
    r.expectEqual(v3Sources.first?.host, "huggingface.co", "Основной источник идёт первым")
    r.expectEqual(v3Sources.last?.host, "hf-mirror.com", "Зеркало используется при сбое основного")
    r.expectEqual(RecognitionModel.russianGigaAM.sha256?.count, 64, "У v3 закреплён SHA-256")
    r.expect(RecognitionModel.englishTurbo.downloadSources.count == 2 &&
             RecognitionModel.englishTurbo.sha256?.count == 64,
             "Whisper-модели тоже имеют зеркало и SHA-256")
}

// Паузы: длинные режут окно, короткие остаются внутри — между ними RNN-T не теряет слова
do {
    let split = AudioCapture.hybridWindows(boundaries: [(0, 2), (10, 12)], totalDuration: 13)
    r.expectEqual(split.count, 2, "Пауза 8 с начинает новое VAD-окно")
    r.expect(abs(split[0].end - 2.2) < 0.001, "Первое окно заканчивается на границе речи + pad")
    r.expect(abs(split[1].start - 9.25) < 0.001, "Второе окно начинается с overlap после паузы")

    // Реальная запись: 0.8 с и 1.56 с между речевыми сегментами — всё одно окно.
    let joined = AudioCapture.hybridWindows(
        boundaries: [(0.8, 2.4), (2.6, 4.08), (5.64, 6.44), (7.24, 7.88)],
        totalDuration: 9
    )
    r.expectEqual(joined.count, 1, "Короткие паузы не дробят окно")
    r.expect(abs(joined[0].end - 8.08) < 0.001, "Окно сохраняет речь по обе стороны короткой паузы")

    let custom = AudioCapture.hybridWindows(boundaries: [(0, 2), (6, 8)], totalDuration: 9,
                                            maxInternalPause: 10)
    r.expectEqual(custom.count, 1, "Явный порог внутренней паузы уважается")
}

// Каталог моделей: GigaAM v4 по умолчанию, v3 остаётся для сравнения
do {
    let catalog = ModelStore.builtinCatalog
    r.expectEqual(catalog.first?.id, RecognitionModel.russianGigaAM4.id, "GigaAM v4 первая в каталоге")
    r.expectEqual(RecognitionModel.russianGigaAM4.inferenceType, .bundledGiga4, "v4 использует отдельный helper")
    r.expectEqual(RecognitionModel.russianGigaAM4.fileName, "gigaam4", "Каталог ассетов v4")
    r.expectEqual(RecognitionModel.russianGigaAM4.sizeMB, 242, "Размер int8-модели v4")
    r.expect(catalog.contains { $0.id == RecognitionModel.russianGigaAM.id }, "GigaAM v3 остаётся в каталоге")
    r.expect(catalog.contains { $0.id == "en_turbo" }, "Whisper не потерялся")
    let encoded = try! JSONEncoder().encode(RecognitionModel.russianGigaAM4)
    let decoded = try! JSONDecoder().decode(RecognitionModel.self, from: encoded)
    r.expectEqual(decoded.inferenceType, .bundledGiga4, "Тип инференса v4 переживает Codable")
}

exit(runner.report())
