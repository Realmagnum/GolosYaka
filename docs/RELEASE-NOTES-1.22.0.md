# GolosYaka 1.22.0 — новый голос, больше контроля

## 🇷🇺 Русский

**Локальное распознавание с GigaAM v4, бережная обработка длинных записей и выбор AI-провайдера прямо перед действием.**

### 🎙 GigaAM v4: новое поколение локального распознавания

- **GigaAM v4 RNN-T (e2e)** — новая модель по умолчанию на совместимых Mac. Распознавание выполняется на устройстве: аудио не отправляется в облако.
- Особое внимание — смешанной русской речи и английским IT-терминам. В исследовании проекта v4 чаще сохраняла названия технологий в исходном написании; результаты и ограничения сравнения открыто описаны в [отчёте](https://github.com/Realmagnum/GolosYaka/blob/main/docs/GIGAAM4-RESEARCH.md). Это наблюдения на тестовой выборке, а не обещание одинакового качества для любого аудио.
- **GigaAM v3 не входит в DMG.** Если выберете её для сравнения или как совместимый вариант, приложение предложит скачать модель (~261 МБ) и сохранит её локально для дальнейшей офлайн-работы. При недоступности основного сервера загрузка автоматически переходит на зеркало `hf-mirror.com`; файл принимается только после сверки SHA-256.

### 🌊 Длинные записи — с учётом границ речи

- Гибридная сегментация использует GigaAM VAD для поиска участков речи и собирает их в окна до 25 секунд с перекрытием.
- Уточнена обработка коротких слов между паузами: речь не должна теряться при объединении соседних участков.
- Если VAD недоступен, используется прежний алгоритм нарезки.

### ✨ Основной или резервный AI — решаете вы

- Вверху меню шаблонов появился переключатель **«Основной / Резервный»**: в меню кнопки AI, при обработке выделения внутри программы и по глобальному сочетанию `⌥ ⇧ Space`.
- Основной выбран при каждом открытии. Резервный можно вызвать **сразу**, не дожидаясь ошибки основного и не меняя постоянные настройки.
- Ручной выбор работает независимо от автоматического failover и использует модель и параметры резервного провайдера.
- Кэш учитывает выбранный маршрут, модель и параметры генерации; при автоматическом failover результат не сохраняется под именем основного провайдера.
- Исправлен запуск шаблона клавишей Enter или цифрой для выделения внутри приложения.

### 🛠 Небольшие, но важные улучшения

- Расширено меню выбора модели: длинные названия не обрезаются.
- Обновлены заставка и обозначение модели GigaAM v4.
- Проверки сборки выявляют отсутствующие ресурсы до удаления предыдущего dev-бандла; релиз нельзя незаметно упаковать без необходимых компонентов v4.

### 📦 Установка и совместимость

Этот релиз предназначен для **Apple Silicon (M1 и новее), macOS 13+**. В DMG входит только GigaAM v4; она требует macOS 14+. На macOS 13 приложение работает через GigaAM v3 — модель скачивается один раз при первом использовании (~261 МБ). Intel-сборка в этот релиз не входит.

Сборка подписана ad-hoc и не нотаризована. После переноса в Applications при необходимости выполните:

```bash
xattr -cr /Applications/GolosYaka.app
```

После обновления macOS может попросить заново выдать доступ к микрофону, Accessibility и сохранённым ключам в Keychain. Для Accessibility удалите старую запись приложения из списка и добавьте его заново.

---

## 🇬🇧 English

**On-device speech recognition with GigaAM v4, speech-aware long-recording segmentation, and an AI provider choice right before each action.**

### 🎙 GigaAM v4: the next local recognition engine

- **GigaAM v4 RNN-T (e2e)** is the new default on compatible Macs. Recognition runs on your device; audio is not uploaded to the cloud.
- The project's evaluation found better preservation of English technology names in Russian speech. See the [research report](https://github.com/Realmagnum/GolosYaka/blob/main/docs/GIGAAM4-RESEARCH.md) for methods and limitations. These are observations on a test corpus, not a universal accuracy guarantee.
- **GigaAM v3 is not bundled in the DMG.** Select it for comparison or as the compatible option and the app offers a one-time ~261 MB download, stored locally for offline use. If the primary host is unreachable, the download automatically falls back to the `hf-mirror.com` mirror; a file is accepted only after its SHA-256 matches.

### 🌊 Speech-aware long recordings

- Hybrid segmentation uses GigaAM VAD to locate speech, then packs it into overlapping windows of up to 25 seconds.
- Refined handling of short words between pauses helps preserve speech when neighbouring regions are combined.
- The previous chunker remains available as an automatic fallback when VAD is unavailable.

### ✨ Your choice: primary or backup AI

- A **Primary / Backup** switch now appears above templates in the AI button menu, in-app selection palette, and global `⌥ ⇧ Space` palette.
- Every menu opens with Primary selected. Choose Backup to send the action directly to it, without waiting for a primary failure or changing your saved settings.
- Manual routing is independent of automatic failover and respects the backup provider's model and generation settings.
- Cache identity includes the chosen route, model, and generation settings. Automatic-failover results are not cached under the primary provider's identity.
- Fixed Enter/number-key template activation for in-app selections.

### 🛠 Polish and release safeguards

- Wider model menus keep long model names readable.
- Updated GigaAM v4 branding on the splash screen and model badge.
- Build preflight checks catch missing resources before deleting the previous dev bundle; release packaging requires the v4 runtime components.

### 📦 Installation and compatibility

This release targets **Apple Silicon (M1 or later), macOS 13+**. The DMG bundles GigaAM v4 only; it requires macOS 14+. On macOS 13 the app uses GigaAM v3, which is downloaded once on first use (~261 MB). An Intel build is not included in this release.

This build is ad-hoc signed and is not notarized. After moving it to Applications, run this if macOS blocks the first launch:

```bash
xattr -cr /Applications/GolosYaka.app
```

After an update, macOS may request Microphone, Accessibility, or Keychain access again. For Accessibility, remove the old application entry and add it back.

---

**Full changelog:** https://github.com/Realmagnum/GolosYaka/compare/v1.21.0...v1.22.0
