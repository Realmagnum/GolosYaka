# GolosYaka 1.23.0

Если коротко: в списке моделей появилась **GigaAM-Dev** для IT-терминов (скачивается по выбору, локально, MIT), исправлен запуск скачиваемых моделей GigaAM (v3 и Dev), а `transcribe-cli` обновлён до transcribe.cpp 0.6.0.

## Новая модель: GigaAM-Dev

GigaAM-Dev — независимый community fine-tune GigaAM v4 под разработчиков и IT-лексику: `OpenCode`, `GitHub Actions`, `vLLM`, `Docker` и падежи с ними. Модель лежит в [alesha-pro/GigaAM-Dev-GGUF](https://huggingface.co/alesha-pro/GigaAM-Dev-GGUF) под MIT. По умолчанию в ГолосЯке остаётся GigaAM v4; GigaAM-Dev выбирается в настройках в списке языковых моделей.

При первом выборе приложение скачивает `GigaAM-Dev-Q8_0.gguf` (~255 МБ) с Hugging Face, проверяет SHA-256 и при недоступности основного хоста уходит на зеркало `hf-mirror.com`. Дальше модель работает офлайн, как v3; вернуться на GigaAM v4 можно одним переключением. Модель в DMG не входит.

Проверили на своём архиве: 1804 записи, 10.43 часа (замер без ручного эталона, по словарю терминов и FLEURS). Относительно стоковой GigaAM v4 на том же движке: канонических IT-терминов **279 → 492 (+76%)**, ошибок-транслитераций **672 → 535 (−20%)**, записей с ошибкой термина **429 → 355**, исправлено **94** случая против **4** новых; **62.2%** записей совпали дословно. На FLEURS Russian WER: stock v4 3.77%, GigaAM-Dev **3.60%**, GigaAM-Dev 10K 3.86%, v3 4.86%. Модель иногда перегибает с латиницей («Киа» → `Kia`, «гибкохранилище» → `Gibkoh`), поэтому словарь терминов и AI-постобработка всё ещё полезны. Подробности и оговорки — в [отчёте](https://github.com/Realmagnum/GolosYaka/blob/main/docs/GIGAAM-DEV-RESEARCH.md).

## Исправления

- **Скачиваемые модели GigaAM (v3 и GigaAM-Dev) снова распознают.** В 1.22.0 выбор скачанной v3 мог уйти в whisper-ветку и закончиться «Речь не распознана» / `whisper JSON не найден`. Теперь ветка выбирается по типу инференса (`.bundledCLI` / `.bundledGiga4`), а не по флагу «встроена в бандл».
- **`transcribe-cli` обновлён до transcribe.cpp 0.6.0.** Эта версия понимает GGUF GigaAM v4, в котором поставляется GigaAM-Dev; старый бинарник 1.22.0 падал на нём с `required KV "stt.gigaam.encoder.n_heads" missing`. Формат word timestamps сохранён, v3 продолжает работать.
- Название GigaAM-Dev добавлено в обе локали (en/ru), обновлены `THIRD-PARTY-NOTICES.md`, README и документация сборки.

## После прошлого релиза

После v1.22.0 в `main` было только изменение документации: примечания к 1.22.0 переписаны более простым языком. Функциональных изменений, не попавших в 1.22.0, не было; всё остальное в этом релизе — перечисленные выше доработки.

## Установка

Релиз для Apple Silicon (M1 и новее), macOS 13+. Сборка подписана ad-hoc и не нотаризована, поэтому после переноса в Applications macOS может её не пустить:

```bash
xattr -cr /Applications/GolosYaka.app
```

После обновления система, скорее всего, заново спросит доступ к микрофону, Универсальному доступу и сохранённым ключам в Keychain. Для Универсального доступа старую запись приложения лучше удалить из списка и добавить заново.

---

# GolosYaka 1.23.0 (English)

In short: **GigaAM-Dev** for IT terminology is now in the model list (optional download, local, MIT), downloaded GigaAM models (v3 and Dev) work again, and `transcribe-cli` is updated to transcribe.cpp 0.6.0.

## New model: GigaAM-Dev

GigaAM-Dev is an independent community fine-tune of GigaAM v4 for developers and IT terminology (`OpenCode`, `GitHub Actions`, `vLLM`, `Docker`, and Russian inflections). It is published under MIT at [alesha-pro/GigaAM-Dev-GGUF](https://huggingface.co/alesha-pro/GigaAM-Dev-GGUF). GigaAM v4 stays the default; GigaAM-Dev is selectable in the language model list.

On first selection the app downloads `GigaAM-Dev-Q8_0.gguf` (~255 MB) from Hugging Face, verifies SHA-256, falls back to `hf-mirror.com` if needed, and then works offline like v3. Switching back to GigaAM v4 takes one click. The model is not bundled in the DMG.

Evaluation on our archive (1,804 recordings, 10.43 hours; reference-free dictionary and FLEURS metrics): versus stock GigaAM v4 on the same engine, canonical IT terms **279 → 492 (+76%)**, transliteration errors **672 → 535 (−20%)**, recordings with a term error **429 → 355**, **94** fixed events versus **4** regressions, **62.2%** of recordings identical. FLEURS Russian WER: stock v4 3.77%, GigaAM-Dev **3.60%**, 10K 3.86%, v3 4.86%. It occasionally over-prefers Latin spellings, so the term dictionary and AI post-processing remain useful. See the [report](https://github.com/Realmagnum/GolosYaka/blob/main/docs/GIGAAM-DEV-RESEARCH.md) for details and caveats.

## Fixes

- **Downloaded GigaAM models (v3 and GigaAM-Dev) transcribe again.** In 1.22.0, selecting downloaded v3 could fall into the Whisper branch and end with "Speech not recognized" / `whisper JSON not found`. The branch is now chosen by inference type (`.bundledCLI` / `.bundledGiga4`) instead of the "bundled in app" flag.
- **`transcribe-cli` updated to transcribe.cpp 0.6.0**, which supports the GigaAM v4 GGUF used by GigaAM-Dev; the 1.22.0 binary failed with `required KV "stt.gigaam.encoder.n_heads" missing`. Word timestamp format is unchanged and v3 still works.
- Added the GigaAM-Dev localization (en/ru), updated `THIRD-PARTY-NOTICES.md`, READMEs and build docs.

## Since the previous release

The only commit after v1.22.0 was a documentation rewrite of the 1.22.0 notes in plainer language; there were no functional changes left out of 1.22.0. Everything else in this release is listed above.

## Installation

This release is for Apple Silicon (M1 or later), macOS 13+. It is ad-hoc signed and not notarized, so macOS may refuse the first launch after you move it to Applications:

```bash
xattr -cr /Applications/GolosYaka.app
```

After an update, macOS will likely ask again for Microphone, Accessibility, and Keychain access. For Accessibility, remove the old app entry and add it back.

---

**Full changelog:** https://github.com/Realmagnum/GolosYaka/compare/v1.22.0...v1.23.0
