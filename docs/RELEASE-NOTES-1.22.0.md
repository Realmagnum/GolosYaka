# GolosYaka 1.22.0

Если коротко: приложение перешло на GigaAM v4, длинные записи теперь режутся по границам речи, а в меню шаблонов можно сразу сказать, каким AI-провайдером обрабатывать текст — основным или резервным.

## Распознавание

На macOS 14 и новее по умолчанию работает GigaAM v4. Модель лежит внутри приложения, распознавание идёт на устройстве, аудио никуда не отправляется. Вместе с новой моделью появились таймстемпы отдельных слов.

Про качество без обещаний: на нашей выборке из 1455 записей (7,46 часа) v4 заметно лучше держит английские IT-термины в русской речи — канонических написаний стало 87 → 179, ошибок транслитерации меньше на 43%. Это замер на конкретных записях, а не гарантия для любого аудио; как считали и где модель ошибается, видно в [отчёте](https://github.com/Realmagnum/GolosYaka/blob/main/docs/GIGAAM4-RESEARCH.md).

GigaAM v3 осталась в списке моделей, но больше не входит в DMG. Если выбрать её, приложение один раз скачает модель (~261 МБ) и сохранит локально — дальше можно работать офлайн. Если основной сервер недоступен, загрузка сама уйдёт на зеркало `hf-mirror.com`; файл принимается только после сверки SHA-256. На macOS 13 приложение и так работает через v3: v4 туда не ставится.

## Длинные записи

Раньше длинный файл резался на куски по таймеру, и на границе могло пропасть слово. Теперь GigaAM VAD сначала находит участки речи, а нарезка собирает их в окна до 24,25 секунды с перекрытием 0,75 секунды — так речь не рвётся посреди фразы. Отдельно поправили случай коротких слов между паузами: они больше не теряются при склейке соседних участков.

Если VAD по какой-то причине недоступен, работает старый алгоритм нарезки. Ничего не ломается, просто без новой логики.

## Основной или резервный AI

В меню шаблонов появился переключатель «Основной / Резервный». Он есть в трёх местах: в меню кнопки AI, в палитре обработки выделения внутри приложения и в глобальной палитре по `⌥ ⇧ Space`.

Меню всегда открывается на «Основном» — это поведение по умолчанию, глобальные настройки оно не меняет. Но если основной провайдер сегодня тупит, можно сразу отправить запрос резервному, не дожидаясь ошибки и не заходя в настройки. Резервный использует свою модель и свои параметры генерации.

Кэш теперь помнит, каким маршрутом получен ответ, поэтому результат автоматического failover не выдаётся потом за ответ основного провайдера.

Попутно починили запуск шаблона клавишами Enter и цифрами для выделения внутри приложения — раньше они могли не срабатывать.

## Мелочи

Выпадающий список моделей стал шире: длинные названия больше не обрезаются. Обновили заставку и бейдж модели. Сборка релиза теперь проверяет наличие нужных компонентов до того, как удалить предыдущий dev-бандл, — упаковать релиз без v4 незаметно не получится.

## Установка

Релиз для Apple Silicon (M1 и новее), macOS 13+. Intel-сборки в этот раз нет.

Сборка подписана ad-hoc и не нотаризована, поэтому после переноса в Applications macOS может её не пустить. Тогда:

```bash
xattr -cr /Applications/GolosYaka.app
```

После обновления система, скорее всего, заново спросит доступ к микрофону, Универсальному доступу и сохранённым ключам в Keychain. Для Универсального доступа старую запись приложения лучше удалить из списка и добавить заново.

---

# GolosYaka 1.22.0 (English)

In short: the app now runs on GigaAM v4, long recordings are split along speech boundaries, and the template menu lets you pick the AI provider — primary or backup — right before the action.

## Recognition

On macOS 14 and later, GigaAM v4 is the default. The model ships inside the app, recognition runs on your Mac, and audio never leaves it. The new model also brings word-level timestamps.

On quality, without promises: across 1,455 of our recordings (7.46 hours), v4 keeps English IT terms in Russian speech noticeably better — canonical spellings went from 87 to 179, transliteration errors dropped by 43%. That's a measurement on a specific corpus, not a guarantee for any audio; the [research report](https://github.com/Realmagnum/GolosYaka/blob/main/docs/GIGAAM4-RESEARCH.md) covers the method and where v4 still struggles.

GigaAM v3 is still in the model list but no longer part of the DMG. Pick it and the app downloads the model once (~261 MB), stores it locally, and works offline from then on. If the primary host is unreachable, the download falls back to the `hf-mirror.com` mirror, and a file is accepted only after its SHA-256 matches. On macOS 13 the app uses v3 anyway, since v4 doesn't run there.

## Long recordings

Long files used to be chopped on a timer, which could cut a word in half. Now GigaAM VAD finds the speech first, and the chunker packs it into windows of up to 24.25 seconds with 0.75 seconds of overlap, so phrases stay intact. Short words between pauses also no longer get lost when neighbouring regions are merged.

If VAD isn't available for some reason, the old chunker still runs. Nothing breaks — you just don't get the new behaviour.

## Primary or backup AI

A "Primary / Backup" switch now sits above the templates, in all three places: the AI button menu, the in-app selection palette, and the global `⌥ ⇧ Space` palette.

The menu always opens on Primary — that's the default and it doesn't rewrite your settings. But if your primary provider is having a bad day, you can send the request straight to the backup instead of waiting for a failure or opening settings. The backup uses its own model and generation settings.

Cache entries now remember which route produced them, so an automatic-failover result won't later be served as if the primary had answered.

We also fixed template activation with Enter and number keys for in-app selections, which could quietly do nothing.

## Small stuff

The model dropdown is wider — long names are readable again. The splash screen and model badge got updated for v4. And release packaging now checks for the required runtime files before deleting the previous dev bundle, so a build can't silently ship without v4.

## Installation

This release is for Apple Silicon (M1 or later), macOS 13+. There is no Intel build this time.

It's ad-hoc signed and not notarized, so macOS may refuse the first launch after you move it to Applications:

```bash
xattr -cr /Applications/GolosYaka.app
```

After an update, macOS will likely ask again for Microphone, Accessibility, and Keychain access. For Accessibility, remove the old app entry and add it back.

---

**Full changelog:** https://github.com/Realmagnum/GolosYaka/compare/v1.21.0...v1.22.0
