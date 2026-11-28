# GolosYaka 1.22.0

## Русский

### GigaAM v4 — новая модель распознавания по умолчанию
- **GigaAM v4 (RNN-T, e2e)** заменила v3: меньше ошибок на русском и заметно
  лучше с английскими IT-терминами. На 1455 ваших записях (7,46 ч речи)
  канонических терминов стало **179 против 87**, транслитерационных ошибок —
  **на 43% меньше**, а `DHCP`, `OpenCode`, `Docker`, `DeepSeek`, `Cloudflare`
  теперь распознаются правильно там, где v3 выдавала `JCP`, `Open код`, `DCT`.
- **v3 осталась в каталоге моделей** — можно переключиться и сравнить на своих
  записях.
- Для существующих установок выполняется однократный переход на v4, если модель
  не выбирали вручную.
- Модель работает полностью локально: int8 ONNX + собственный `gigaam4-cli`
  (ONNX Runtime, Accelerate). Размер модели в бандле — 242 МБ, старт — около
  0,7 с, скорость — примерно как у v3.

### Прочее
- **Гибридная нарезка длинных записей:** нативный GigaAM VAD определяет границы
  речи, а приложение упаковывает их в окна ≤25 с с перекрытием. Это уменьшает
  число ложных точек и склеенных предложений на длинных записях; при отсутствии
  VAD автоматически используется прежний чанкер.
- **Меню выбора модели расширено:** названия `GigaAM v4`, `GigaAM v3` и Whisper
  больше не обрезаются, выпадающий список шире поля ввода.
- Обновлены бейдж и заставка: `GIGAAM V4`.
- Подробный отчёт об исследовании и сравнении: `docs/GIGAAM4-RESEARCH.md`.
- Требование для v4: macOS 14+ (само приложение по-прежнему запускается на 13+).

## English

### GigaAM v4 is the new default recognition model
- **GigaAM v4 (RNN-T, e2e)** replaces v3: fewer Russian errors and a large gain
  on English IT terminology. Across 1455 of your recordings (7.46 h of speech),
  canonical terms grew from **87 to 179**, transliteration errors dropped by
  **43%**, and `DHCP`, `OpenCode`, `Docker`, `DeepSeek`, `Cloudflare` are now
  recognized where v3 produced `JCP`, `Open код`, `DCT`.
- **v3 remains in the model catalogue** for side-by-side comparison.
- Existing installs switch to v4 once, unless a model was chosen manually.
- Fully local: int8 ONNX + a dedicated `gigaam4-cli` (ONNX Runtime, Accelerate).
  The bundled model is 242 MB, startup is about 0.7 s, and speed is on par with v3.

### Other
- **Hybrid long-form segmentation:** native GigaAM VAD finds speech boundaries and
  the app packs them into ≤25 s windows with overlap, reducing false sentence
  breaks and run-ons; falls back to the previous chunker if VAD is unavailable.
- **Wider model menu:** `GigaAM v4`, `GigaAM v3` and Whisper names no longer
  truncate; the dropdown is wider than its trigger.
- Updated badge and splash: `GIGAAM V4`.
- Full research and comparison report: `docs/GIGAAM4-RESEARCH.md`.
- v4 requires macOS 14+ (the app itself still runs on 13+).
