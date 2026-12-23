# Учёт выполнения

Правила ведения: отметки `[x]` ставятся после выполнения задачи с указанием даты и хеша коммита. Статусы этапов: `не начат`, `в работе`, `сделан`. После каждой сессии обновляются поля «Текущий этап» и «Следующий шаг».

- Текущий этап: 7.6 — Сверка функционала и исправление дефектов (в работе с 2026-12-22; задачи 7.6.1–7.6.7, 7.6.9 и 7.6.10 выполнены, ожидает ручной проверки 7.6.8 на Windows).
- Следующий шаг: задача 7.6.8 — ручная проверка на Windows (хоткеи, окно настроек, DPAPI, панель отдельного перевода); после неё этап 7.6 перевести в статус `сделан`, затем выполнить этап 7.7 (локальный перевод Argos Translate, ADR-0006; текстовый кэш, ADR-0007) и перейти к этапу 8.

## Статусы этапов

| Этап | Статус | Дата начала | Дата завершения |
|------|--------|-------------|-----------------|
| 0 — Каркас проекта и конфигурация | сделан | 2026-12-21 | 2026-12-21 |
| 1 — Захват области и OCR | сделан | 2026-12-21 | 2026-12-21 |
| 2 — Провайдеры перевода | сделан | 2026-12-21 | 2026-12-21 |
| 3 — Кэш переводов | сделан | 2026-12-21 | 2026-12-21 |
| 4 — Отрисовка перевода | сделан | 2026-12-22 | 2026-12-22 |
| 5 — Линза: рамка, остановка курсора, статусы | сделан | 2026-12-22 | 2026-12-22 |
| 6 — Хоткеи, трей, окно настроек | сделан | 2026-12-22 | 2026-12-22 |
| 7 — Отдельный режим перевода | сделан | 2026-12-22 | 2026-12-22 |
| 7.5 — Рефакторинг структуры | сделан | 2026-12-22 | 2026-12-22 |
| 7.6 — Сверка функционала и исправление дефектов | в работе | 2026-12-22 | |
| 7.7 — Локальный перевод Argos Translate | не начат | | |
| 8 — Упаковка PyInstaller | не начат | | |
| 9 — Проверка в Tabletop Simulator | не начат | | |

## Задачи

### Этап 0 — Каркас проекта и конфигурация

- [x] 0.1 Зависимости в `pyproject.toml` и `uv.lock` — 2026-12-21, `7d18c5c`
- [x] 0.2 Пакет `babylonian_eye/` и точка входа `main.py` — 2026-12-21, `9db1bf1`
- [x] 0.3 `paths.py`: каталог данных и `BABYLONIAN_EYE_HOME` — 2026-12-21, `d9f6593`
- [x] 0.4 `config.py`: `config.toml` и DPAPI — 2026-12-21, `f087105`
- [x] 0.5 Логирование в файл — 2026-12-21, `ec5a5fa`
- [x] 0.6 `app.py`: `QApplication`, трей, скрытая линза, единственный экземпляр — 2026-12-21, `db5d5be`
- [x] 0.7 `pytest` и `ruff`, тесты `config.py` и `paths.py` — 2026-12-21, `8b07274`

### Этап 1 — Захват области и OCR

- [x] 1.1 Per-monitor DPI awareness v2 при старте — 2026-12-21, `a38f7ae`
- [x] 1.2 `capture.py`: захват области, BGR, SHA-256 хеш — 2026-12-21, `f45e7fc`
- [x] 1.3 `ocr.py`: RapidOCR, полигоны → прямоугольники, сортировка блоков — 2026-12-21, `da84e8e`
- [x] 1.4 Тесты OCR на синтетическом изображении, замер времени — 2026-12-21, `006e220`

### Этап 2 — Провайдеры перевода

- [x] 2.1 Интерфейс `TranslationProvider` и классы ошибок — 2026-12-21, `e39a846`
- [x] 2.2 `translate/google.py` через `deep-translator` — 2026-12-21, `e39a846`
- [x] 2.3 `translate/openai_compat.py` через `httpx` — 2026-12-21, `e39a846`
- [x] 2.4 Тесты провайдеров с моками HTTP — 2026-12-21, `e39a846`

### Этап 3 — Кэш переводов

- [x] 3.1 `cache.py`: SQLite-схема и JSON блоков — 2026-12-21, `2674f78`
- [x] 3.2 Лимит 200 МБ, LRU-вытеснение, очистка — 2026-12-21, `2674f78`
- [x] 3.3 Тесты кэша — 2026-12-21, `2674f78`

### Этап 4 — Отрисовка перевода

- [x] 4.1 Шрифт `NotoSans-Regular.ttf` и лицензия OFL — 2026-12-22, `a177c7d`
- [x] 4.2 `render.py`: заливка фона, контраст, перенос строк, подгонка кегля — 2026-12-22, `2cbad9f`
- [x] 4.3 Тесты раскладки без GUI — 2026-12-22, `8723a1d`

### Этап 5 — Линза: рамка, остановка курсора, статусы

- [x] 5.1 `lens.py`: прозрачное always-on-top окно, отрисовка блоков, заголовок — 2026-12-22, `a7a4fe4`
- [x] 5.2 Интерактивный бордюр и углы, click-through внутренней области — 2026-12-22, `c11f538`
- [x] 5.3 Остановка курсора (~500 мс), хоткей «обновить», конвейер перевода — 2026-12-22, `0ef0ed9`
- [x] 5.4 Статусы Q19 в заголовке рамки — 2026-12-22, `8648532`
- [x] 5.5 Сохранение геометрии рамки в `config.toml` — 2026-12-22, `cf98f1e`

### Этап 6 — Хоткеи, трей, окно настроек

- [x] 6.1 `hotkeys.py`: `RegisterHotKey`, дефолты `Ctrl+Alt+L/R/T` — 2026-12-22, `456c87b`
- [x] 6.2 Меню трея — 2026-12-22, `6c09201`
- [x] 6.3 `settings_window.py`: хоткеи, провайдер, dwell, геометрия, очистка кэша — 2026-12-22, `eb03be8`
- [x] 6.4 Сохранение настроек, ключ в DPAPI — 2026-12-22, `d0e9609`

### Этап 7 — Отдельный режим перевода

- [x] 7.1 `region.py`: выделение области, отмена по `Esc` — 2026-12-22
- [x] 7.2 Конвейер захват → кэш → OCR → перевод для выделенной области — 2026-12-22
- [x] 7.3 `panel.py`: оригинал, перевод, копирование — 2026-12-22

### Этап 7.5 — Рефакторинг структуры

- [x] 7.5.1 Каркас подпакетов и перенос `core/` (`models.py`, `constants.py`, `paths.py`, `config.py`, `capture.py`, `ocr.py`, `cache.py`, `render.py`, `logging_setup.py`, `translate/`), обновление импортов и `tests/core/` — 2026-12-22
- [x] 7.5.2 Выделение `pipeline/statuses.py` и `pipeline/pipeline.py` из `lens.py`, обновление импортов и `tests/pipeline/` — 2026-12-22
- [x] 7.5.3 Выделение `platform/dpapi.py` и `platform/win32.py`, перенос `dpi.py` и `single_instance.py`, удаление `ctypes` из `core/` и `ui/`, `tests/platform/` — 2026-12-22
- [x] 7.5.4 Разбиение UI на `ui/app.py`, `ui/tray.py`, `ui/settings_apply.py`, `ui/lens.py`, `ui/selection_overlay.py`, `ui/region_controller.py`, `ui/panel.py`, `ui/settings_window.py`, `ui/hotkeys.py`, `ui/constants.py`, обновление `tests/ui/` — 2026-12-22
- [x] 7.5.5 Обновление `AGENTS.md` и архитектурной схемы `agent/PLAN.md` — 2026-12-22
- [x] 7.5.6 Введение модели `Rect(NamedTuple)` в `core/models.py` и использование в `core/ocr.py`, `core/render.py`, `core/cache.py`, `pipeline/pipeline.py` и тестах — 2026-12-23

### Этап 7.6 — Сверка функционала и исправление дефектов

- [x] 7.6.1 Кэширование пустого результата OCR по хешу области — 2026-12-22
- [x] 7.6.2 Сохранение оригинала в панели при ошибке перевода — 2026-12-22
- [x] 7.6.3 Валидация настроек, минимальные размеры линзы, кнопка «Удалить ключ», пустое поле хоткея как значение по умолчанию — 2026-12-22
- [x] 7.6.4 Обработка отказа регистрации хоткеев с предупреждением — 2026-12-22
- [x] 7.6.5 Мьютекс вокруг инициализации OCR и `OcrEngine.recognize` — 2026-12-22
- [x] 7.6.6 Порядок `setup_logging` до DPI, атомарный `save_lens_geometry`, проверка значений `config.toml` с подстановкой default — 2026-12-22
- [x] 7.6.7 Статусы панели области, отмена выделения без открытия панели, хоткей обновления при скрытой линзе — 2026-12-22
- [ ] 7.6.8 Ручная проверка на Windows: хоткеи, настройки, DPAPI, панель — не выполнено: требуется ручная проверка на Windows
- [x] 7.6.9 Фиксация ограничений Q8/Q9/Q10 и итоговая проверка `pytest`/`ruff` — 2026-12-22
- [x] 7.6.10 Ротация лога: `RotatingFileHandler` с `LOG_MAX_BYTES = 5 МБ` и `LOG_BACKUP_COUNT = 1`, тесты `tests/core/test_logging_setup.py` — 2026-12-22

### Этап 7.7 — Локальный перевод Argos Translate

- [ ] 7.7.1 Удалить `core/translate/google.py` и зависимость `deep-translator`, обновить `PROVIDER_LABELS`, `create_provider`, настройки и тесты
- [ ] 7.7.2 Добавить `ctranslate2` + `sentencepiece`, реализовать `core/translate/argos.py` без `argostranslate`, `translate_batch`, настраиваемая пара в `Config`
- [ ] 7.7.3 Перевести `core/cache.py` на текстовый кэш: удалить таблицу `translations` при открытии, создать `text_translations` с ключом (провайдер, исходный язык, целевой язык, модель, нормализованный текст), нормализация `strip()` и схлопывание пробелов и переносов, лимит 100 МБ и LRU; в `TranslationPipeline` искать и записывать переводы, отправлять провайдеру только уникальные промахи, переводить дубликаты один раз, «Перевод…» только при промахах, ошибки не кэшировать; удалить `hash_image` и `CaptureResult`, `capture` возвращает `np.ndarray`
- [ ] 7.7.4 Добавить статус Q19 «Локальный перевод недоступен» и маппинг ошибок модели
- [ ] 7.7.5 Включить модель en → ru в one-folder поставку, проверить лицензию, атрибуцию и прирост размера не более +300 МБ
- [ ] 7.7.6 Тесты провайдера с заглушкой модели, текстового кэша (нормализация, дубликаты, LRU, миграция), ошибок без записи в кэш, `capture` без хеша и статусов; ручная офлайн-проверка поставки на Windows

### Этап 8 — Упаковка PyInstaller

- [ ] 8.1 Spec-файл one-folder: шрифт, модели RapidOCR, модель Argos Translate, `ctranslate2` и `sentencepiece`, исключения Qt
- [ ] 8.2 Сборка `dist/babylonian_eye/`, проверка `config.toml`, `cache/`, лога рядом с `.exe` и прироста размера не более +300 МБ
- [ ] 8.3 Проверка `.exe` на Windows, локального перевода без сети, DPI и нескольких мониторов

### Этап 9 — Проверка в Tabletop Simulator

- [ ] 9.1 Карточки в TTS: фон, поворот, размер
- [ ] 9.2 Хоткеи и клики сквозь линзу в TTS
- [ ] 9.3 Замер задержки и корректировка параметров
- [ ] 9.4 Исправление дефектов и повторная проверка

## Принятые ограничения этапа 7.6

- **ADR-0003/Q8 C**: устаревший перевод после перемещения или изменения размера линзы сохраняется до следующего запуска конвейера.
- **ADR-0003/Q9 B**: корректность физических координат при разных DPI мониторов не проверена; проверка перенесена на этапы 8.3 и 9.
- **ADR-0003/Q10 B**: fallback `QShortcut` на не-Windows не регистрируется при родителе `QApplication`; целевой механизм — `RegisterHotKey` на Windows.

## Принятые ограничения этапа 7.7

- **ADR-0007/Q1**: пустой результат OCR не кэшируется; OCR выполняется при каждом новом захвате.
- **ADR-0007/Q11**: одновременный промах линзы и панели области может дать дублирующий вызов провайдера.
- **ADR-0003/Q8 C**: устаревший перевод после перемещения или изменения размера линзы сохраняется до следующего запуска конвейера.

## Журнал сессий

| Дата | Сессия | Что сделано | Проверка |
|------|--------|-------------|----------|
| 2026-12-21 | Планирование | Созданы `AGENTS.md`, `agent/grilling/GRILLING.md`, `agent/PLAN.md`, `agent/PROGRESS.md` | Документы созданы, код не изменялся |
| 2026-12-21 | Этап 0.1 | Добавлены зависимости в `pyproject.toml`, создан `uv.lock` | `uv add` выполнен, импорт всех библиотек на Python 3.14.3 проверен |
| 2026-12-21 | Этап 0.2 | Создан пакет `babylonian_eye/` (`__init__.py`, `app.py`), `main.py` вызывает `babylonian_eye.app.main()` | `uv run python main.py` выполнен, `ruff check` без замечаний |
| 2026-12-21 | Этап 0.3 | Реализован `paths.py`: `get_data_dir`, `ensure_data_dir`, `get_config_path`, `get_cache_dir`, `get_log_path`; учтены frozen-сборка, корень репозитория и `BABYLONIAN_EYE_HOME` | Ручная проверка трёх режимов (dev, env, frozen) и `ruff check` пройдены |
| 2026-12-21 | Этап 0.4 | Реализован `config.py`: `Config`, `load_config`, `save_config`, `load_or_create_config`, DPAPI `encrypt_api_key`/`decrypt_api_key` через `ctypes` | На Linux проверены создание, чтение, запись и roundtrip; DPAPI-шифрование не проверено — требует Windows |
| 2026-12-21 | Настройка ruff | В `pyproject.toml` заданы `line-length = 180`, `target-version = "py314"`, `select = ["E", "F", "I", "D", "UP", "B"]`, `isort.known-first-party`, `lines-after-imports = 2`, `pydocstyle.convention = "google"`, настройки форматера | `ruff check` и `ruff format --check` по всем файлам без замечаний |
| 2026-12-21 | Этап 0.5 | Реализован `logging_setup.py` (`setup_logging`), лог пишется в `babylonian_eye.log` в каталоге данных; вызов добавлен в `app.main` | Проверена запись лога при запуске с `BABYLONIAN_EYE_HOME`; повторный `setup_logging` не дублирует обработчик; `ruff check` пройден |
| 2026-12-21 | Этап 0.6 | Реализованы `app.py` (QApplication, трей с иконкой и пунктом «Выход», скрытое окно-заглушка линзы, загрузка конфига) и `single_instance.py` (мьютекс Windows, `flock` на не-Windows, активация через `QLocalServer`) | Проверка в `QT_QPA_PLATFORM=offscreen`: `config.toml` создан, второй экземпляр завершился с кодом 0, первый получил активацию; на реальном трее Windows не проверено |
| 2026-12-21 | Этап 0.7 | В `pyproject.toml` добавлены `[tool.pytest.ini_options]` и `per-file-ignores` для тестов; созданы `tests/conftest.py`, `tests/test_paths.py`, `tests/test_config.py` | `uv run pytest`: 20 passed, 1 skipped (DPAPI-тест только для Windows); `ruff check` и `ruff format --check` без замечаний. Этап 0 завершён |
| 2026-12-21 | Этап 1.1 | Добавлен `dpi.py` (`enable_per_monitor_dpi_awareness`: `SetProcessDpiAwarenessContext` с fallback на `SetProcessDpiAwareness` и `SetProcessDPIAware`), вызов добавлен в `app.main` до `QApplication`; добавлен `tests/test_dpi.py` | На Linux функция возвращает `False` (тест пройден); на Windows не проверено |
| 2026-12-21 | Этап 1.2 | Реализован `capture.py`: `capture_region`, `hash_image`, `capture`, `CaptureResult`; захват через `mss.MSS`, преобразование BGRA → BGR, SHA-256 с размерами и байтами пикселей; добавлен `tests/test_capture.py` | `uv run pytest`: тесты захвата и хеша пройдены; `ruff check` без замечаний |
| 2026-12-21 | Этап 1.3 | Реализован `ocr.py`: `TextBlock`, `polygon_to_rect`, `blocks_from_output`, `OcrEngine`; фильтр по уверенности, обрезка по границам изображения, сортировка по строкам сверху вниз и слева направо | Юнит-тесты с подставным движком пройдены; `ruff check` без замечаний |
| 2026-12-21 | Этап 1.4 | Добавлен `tests/test_ocr.py`: синтетическая карточка 600×300 через PySide6 (`offscreen`), проверка текста, координат и времени распознавания; юнит-тесты фильтрации и сортировки | `uv run pytest`: 38 passed, 1 skipped; медиана распознавания на CPU — 0.738 с (3 замера, порог 1.5 с); `ruff check` и `ruff format --check` без замечаний. Этап 1 завершён |
| 2026-12-21 | Исправление 1.4 | Синтетическая карточка в `tests/test_ocr.py` генерируется через Pillow (`ImageFont.load_default(size=32)`, встроенный шрифт Aileron) вместо PySide6 `offscreen`: на Windows Qt не находит каталог шрифтов и текст не рисуется. `pillow` добавлен в dev-зависимости как явная запись уже существующей транзитивной зависимости `rapidocr`. Замер времени переведён на медиану трёх прогонов после прогрева | Linux: `uv run pytest` — 38 passed, 1 skipped; Windows (`D:\my_prj\babylonian_eye`): 36 passed, 3 skipped (два прогона подряд); `ruff check` и `ruff format --check` без замечаний |
| 2026-12-21 | Этап 2 | Реализованы `translate/__init__.py` (`TranslationProvider`, `TranslationError` с типами `network`, `auth`, `rate_limit`, `other`), `translate/google.py` (Google Translate через `deep-translator`, таймаут 10 с), `translate/openai_compat.py` (`httpx`, один запрос с нумерованным списком, JSON-массив в ответе, таймаут 10 с, один повтор при сетевой ошибке); добавлены `tests/test_translate_google.py` и `tests/test_translate_openai_compat.py` с моками HTTP | `uv run pytest`: 58 passed, 1 skipped; `uv run ruff check` и `ruff format --check` по изменённым файлам без замечаний. Этап 2 завершён |
| 2026-12-21 | Этап 3 | Реализован `cache.py`: `CachedBlock`, `TranslationCache` (SQLite `cache/translations.sqlite3`, схема `translations(hash, payload, last_used)`, JSON блоков, лимит 200 МБ, LRU-вытеснение по `last_used`, `auto_vacuum=FULL` для уменьшения файла, `clear`, удаление повреждённых записей); добавлен `tests/test_cache.py` (попадание, промах, перезапись, сохранение между экземплярами, LRU, лимит файла, очистка, путь по умолчанию, повреждённая запись) | `uv run pytest`: 69 passed, 1 skipped; `uv run ruff check` и `uv run ruff format --check` по `babylonian_eye/cache.py` и `tests/test_cache.py` без замечаний. Этап 3 завершён |
| 2026-12-22 | Этап 4.1 | Добавлены `assets/NotoSans-Regular.ttf` (569208 байт, SHA-256 `b85c38ecea8a7cfb39c24e395a4007474fa5a4fc864f6ee33309eb4948d232d5`) и лицензия `assets/OFL.txt` (SIL OFL 1.1) | Шрифт загружен через Pillow: русский и латинский текст отрисованы (bbox 348×33, 3091 ненулевых пикселей) |
| 2026-12-22 | Этап 4.2 | Реализован `render.py`: `choose_background_color` (медиана кольца вокруг блока в BGR), `choose_text_color` (чёрный или белый по яркости BT.601), `wrap_text` (перенос по словам и разбиение длинных слов), `fit_text` (перебор кеглей 64→8, обрезка строк с многоточием), `render_blocks` (заливка и отрисовка перевода через Pillow), `default_font_path`; `pillow` перенесён из dev-зависимостей в основные, так как используется в рантайме | Ручная проверка на синтетической карточке 600×300: фон совпал с (220, 230, 240), изменённые пиксели только внутри прямоугольников; `uv run pytest`: 69 passed, 1 skipped; `ruff check` и `ruff format --check` по `render.py` без замечаний |
| 2026-12-22 | Этап 4.3 | Добавлен `tests/test_render.py` (20 тестов): путь к шрифту, цвет фона с выбросами и fallback, выбор цвета текста на пороге яркости, перенос по словам и длинных слов, явные переводы строк, подгонка кегля, обрезка с многоточием, пустой текст, невалидный прямоугольник, заливка и отрисовка текста в блоке, белый текст на тёмном фоне, обрезка блоков за границами изображения, неверная форма массива. Расчёт яркости в `choose_text_color` переведён на целочисленную формулу `299*R + 587*G + 114*B` (порог 128000) — на (128,128,128) вещественная формула давала белый текст из-за погрешности | `uv run pytest`: 89 passed, 1 skipped; `uv run ruff check` и `uv run ruff format --check` по `babylonian_eye/render.py` и `tests/test_render.py` без замечаний. Этап 4 завершён |
| 2026-12-22 | Диагностика OCR-теста на Windows | Тест `test_ocr_recognizes_synthetic_card_and_meets_time_budget` падал по времени при внешней нагрузке: медиана 1.866 с, замеры 0.945, 1.866, 3.007 с. Замеры 7 конфигураций RapidOCR на Windows в простое (5 прогонов после прогрева): `default` — медиана 0.925 с (0.780–1.215); `limit_max` — 0.327 с; `no_cls` — 0.605 с; `limit_max_no_cls` — 0.189 с; `limit_320` — 0.479 с; `threads_2` — 0.694 с; `threads_4` — 0.465 с; тексты распознаны во всех конфигурациях. Код не изменялся, оставлен `default` | Повторный прогон теста на Windows пройден |
| 2026-12-22 | Этап 5.1 | Реализован `lens.py`: `LensWindow` (frameless, always-on-top, `WA_TranslucentBackground`, геометрия из `config`), заголовок со статусом, `set_status`, `set_translation`, `clear_translation`, `make_overlay` (RGBA-наложение только по прямоугольникам блоков); `app.py` переведён с окна-заглушки на `LensWindow`; добавлен `tests/test_lens.py` | `uv run pytest`: 95 passed, 1 skipped; `ruff check` и `ruff format --check` по изменённым файлам без замечаний; запуск `main.py` в `QT_QPA_PLATFORM=offscreen` с `BABYLONIAN_EYE_HOME` создаёт `config.toml` и лог |
| 2026-12-22 | Этап 5.2 | В `LensWindow` добавлены `hit_test` (углы, бордюр, заголовок, внутренняя область), перемещение мышью за заголовок, изменение размера за углы и бордюр с минимальным размером, сигнал `geometry_changed`; внутренняя область переводится в click-through опросом курсора каждые 50 мс: на Windows через `WS_EX_TRANSPARENT`, на остальных платформах через `WA_TransparentForMouseEvents`; добавлены тесты зон, перемещения, изменения размера и click-through | `uv run pytest`: 100 passed, 1 skipped; `ruff check` и `ruff format --check` по изменённым файлам без замечаний; click-through на Windows не проверен |
| 2026-12-22 | Этап 5.3 | Добавлены `TranslationPipeline` (захват → хеш → кэш → OCR → перевод → отрисовка), `PipelineResult`, `create_provider`, `status_for_error_kind`, `parse_hotkey`; в `LensWindow` добавлены остановка курсора (`dwell_ms`) внутри внутренней области, запуск конвейера в фоновом потоке с передачей статусов через Qt-сигналы, временный хоткей «обновить» (`RegisterHotKey` на Windows, `QShortcut` как fallback), `physical_content_rect`; `app.py` создаёт `TranslationCache` и `TranslationPipeline`; добавлены тесты конвейера, кэша, ошибок, dwell, парсера хоткея и запуска конвейера | `uv run pytest`: 111 passed, 1 skipped; `ruff check` и `ruff format --check` по изменённым файлам без замечаний; запуск `main.py` в `QT_QPA_PLATFORM=offscreen` создаёт `cache/`, `config.toml` и лог; глобальный хоткей и dwell на Windows не проверены |
| 2026-12-22 | Этап 5.4 | Добавлен кортеж `Q19_STATUSES` для всех статусов Q19 в заголовке; добавлены тесты отображения всех статусов Q19 в заголовке, сохранения оригинала до готовности перевода (статусы «Распознавание…» и «Перевод…»), скрытия перевода при «Текст не найден», «Нет сети», «Неверный ключ» и «Ошибка перевода» | `uv run pytest`: 114 passed, 1 skipped; `ruff check` и `ruff format --check` по изменённым файлам без замечаний |
| 2026-12-22 | Этап 5.5 | Добавлена `save_lens_geometry` в `app.py`: обновляет поля `lens_x`, `lens_y`, `lens_width`, `lens_height` и записывает `config.toml`; подключена к сигналу `LensWindow.geometry_changed` и `app.aboutToQuit`; `LensWindow` восстанавливает геометрию из конфигурации с ограничением минимального размера; добавлены тесты сохранения и восстановления геометрии и ограничения минимального размера | `uv run pytest`: 116 passed, 1 skipped; `ruff check` и `ruff format --check` по изменённым файлам без замечаний. Этап 5 завершён |
| 2026-12-22 | Этап 6.1 | Реализован `hotkeys.py`: `HotkeyManager` (`RegisterHotKey` с `hwnd = 0` и native event filter Qt на Windows, `QShortcut` с `ApplicationShortcut` как fallback на не-Windows), `parse_hotkey`, дефолты `DEFAULT_HOTKEYS` (`Ctrl+Alt+L/R/T`), перерегистрация при изменении, обработка некорректных и дублирующихся комбинаций; временный хоткей из `lens.py` удалён, `app.py` регистрирует три хоткея и подключает показ/скрытие линзы, обновление перевода и заглушку выделения области; добавлен `tests/test_hotkeys.py` | `uv run pytest`: 122 passed, 1 skipped; `ruff check` и `ruff format --check` по изменённым файлам без замечаний; глобальные хоткеи на Windows не проверены |
| 2026-12-22 | Этап 6.2 | Меню трея расширено пунктами «Показать/скрыть линзу», «Настройки» (заглушка до задачи 6.3), «Выход»; `_create_tray` принимает обработчики; добавлен `tests/test_tray.py` | `uv run pytest`: 124 passed, 1 skipped; `ruff check` и `ruff format --check` по изменённым файлам без замечаний; трей на Windows не проверен |
| 2026-12-22 | Этап 6.3 | Реализован `settings_window.py`: `SettingsWindow` с полями хоткеев, выбора провайдера (`google`/`openai_compat`) и параметров OpenAI-совместимого API (URL, модель, ключ в режиме пароля), времени остановки курсора, геометрии рамки, кнопкой «Очистить кэш» и подписью состояния кэша; `collect_config`, `validation_errors`, проверка хоткеев в `accept`; пункт трея «Настройки» открывает диалог; добавлен `tests/test_settings_window.py` | `uv run pytest`: 129 passed, 1 skipped; `ruff check` и `ruff format --check` по изменённым файлам без замечаний; диалог вручную на Windows не проверен |
| 2026-12-22 | Этап 6.4 | Добавлены `hotkey_bindings` и `apply_settings` в `app.py`: сохранение `config.toml` с ключом только в DPAPI-виде, обновление конфигурации в памяти, применение геометрии линзы с ограничением минимального размера, перерегистрация хоткеев; при ошибке сохранения конфигурация в памяти не изменяется; диалог настроек подключён к сохранению и предупреждению об ошибке; добавлен `tests/test_app_settings.py` | `uv run pytest`: 133 passed, 2 skipped (DPAPI-тесты только для Windows); `ruff check` и `ruff format --check` по изменённым файлам без замечаний; глобальные хоткеи, трей и DPAPI на Windows не проверены. Этап 6 завершён |
| 2026-12-22 | Опрос по рефакторингу | Проведён опрос Q1–Q10, создан `agent/grilling/refactoring.md`, этап 7.5 добавлен в `agent/PLAN.md` и `agent/PROGRESS.md` | Документы созданы, код не изменялся |
| 2026-12-22 | Опрос по исправлению дефектов | Проведён опрос Q1–Q16, создан `agent/grilling/bugfix.md`, этап 7.6 добавлен в `agent/PLAN.md` и `agent/PROGRESS.md` | Документы созданы, код не изменялся |
| 2026-12-22 | Этап 7 | Реализованы `region.py` (`SelectionOverlay`: полноэкранный оверлей, рамка выделения, отмена по `Esc`, физические координаты; `RegionTranslationController`: запуск конвейера в фоне, очередь выделений, статусы и результат), `panel.py` (`PanelWindow`: оригинал и перевод двумя блоками, статус, кнопка «Копировать перевод», окно поверх остальных); в `app.py` хоткей `Ctrl+Alt+T` открывает оверлей, результат перевода показывается в панели; добавлены `tests/test_region.py` и `tests/test_panel.py` | `uv run pytest`: 152 passed, 2 skipped; `ruff check` и `ruff format --check` по изменённым файлам без замечаний; запуск `main.py` в `QT_QPA_PLATFORM=offscreen` создаёт `config.toml`, `cache/` и лог; выделение области и панель на Windows вручную не проверены. Этап 7 завершён |
| 2026-12-22 | Перенос журналов опросов | Каталог `agent/grilling/` переименован в `agent/adr/`; файлы переименованы в `0001-requirements.md`, `0002-refactoring.md`, `0003-bugfix.md`; добавлены `agent/adr/README.md`, `docs/README.md`, `docs/ADR.md`; `/agent` удалён из `.gitignore`; ссылки в `AGENTS.md` и `agent/PLAN.md` обновлены | Документы созданы, код не изменялся |
| 2026-12-22 | Этап 7.5 | Пакет разделён на слои `core/`, `pipeline/`, `ui/`, `platform/`: созданы `core/models.py`, `core/constants.py`, `pipeline/statuses.py`, `pipeline/pipeline.py`, `platform/dpapi.py`, `platform/win32.py`, `ui/constants.py`, `ui/tray.py`, `ui/settings_apply.py`, `ui/selection_overlay.py`, `ui/region_controller.py`; перенесены `dpi.py`, `single_instance.py`, `lens.py`, `panel.py`, `settings_window.py`, `hotkeys.py`, `app.py`; удалены старые плоские модули; `ctypes` удалён из `core/` и `ui/`; тесты перенесены в `tests/core/`, `tests/pipeline/`, `tests/ui/`, `tests/platform/`; обновлены `AGENTS.md` и архитектурная схема `agent/PLAN.md` | `uv run pytest`: 151 passed, 2 skipped; `uv run ruff check` и `uv run ruff format --check` без замечаний; этап 7.5 завершён |
| 2026-12-22 | Этап 7.6 | Реализованы задачи 7.6.1–7.6.7 и 7.6.9: кэширование пустого OCR, `original_blocks` в `PipelineResult` и показ оригинала в панели при ошибке перевода, валидация настроек и кнопка «Удалить ключ», пустое поле хоткея как default, `ApplySettingsResult` с предупреждением о незарегистрированных хоткеях, мьютекс OCR в `TranslationPipeline`, `setup_logging` до DPI, атомарный `save_lens_geometry`, проверка значений `config.toml` с логом и default, показ панели по статусам области и пропуск обновления при скрытой линзе; ограничения Q8/Q9/Q10 зафиксированы в `docs/ADR.md`, `agent/adr/0003-bugfix.md` и `agent/PROGRESS.md`; задача 7.6.8 (ручная проверка на Windows) не выполнена — требуется Windows-сессия | `uv run pytest`: 169 passed, 2 skipped; `uv run ruff check .` и `uv run ruff format --check babylonian_eye tests` без замечаний; этап 7.6 остаётся в статусе `в работе` до выполнения 7.6.8 |
| 2026-12-22 | Этап 7.6.10 | Проведён опрос ADR-0004 (Q1–Q4), создан `agent/adr/0004-log-rotation.md`; требование добавлено в `docs/ADR.md`, задача — в `agent/PLAN.md`; `logging_setup.py` переведён на `RotatingFileHandler` с `LOG_MAX_BYTES = 5 МБ` и `LOG_BACKUP_COUNT = 1` из `core/constants.py`; добавлен `tests/core/test_logging_setup.py` (ротация, параметры обработчика, идемпотентность) | `uv run pytest`: 172 passed, 2 skipped; `uv run ruff check` и `uv run ruff format --check` по изменённым файлам без замечаний |
| 2026-12-22 | Уменьшение лимитов кэша и лога | В `core/constants.py` значения `DEFAULT_MAX_BYTES` уменьшено с 200 МБ до 100 МБ, `LOG_MAX_BYTES` — с 5 МБ до 1 МБ; обновлены `docs/ADR.md` (ADR-0001/Q17, ADR-0004/Q1–Q2), журналы `agent/adr/0001-requirements.md` и `agent/adr/0004-log-rotation.md` (раздел «Поправки»), `agent/PLAN.md` | `uv run pytest` и `ruff check` по изменённым файлам |
| 2026-12-23 | Модель прямоугольника блока | Проведён опрос ADR-0005 (Q1–Q5), создан `agent/adr/0005-rect-model.md`; добавлен `Rect(NamedTuple)` в `core/models.py`, использован в `core/ocr.py`, `core/render.py`, `core/cache.py` и тестах; обновлены `docs/ADR.md`, `agent/PLAN.md`, `agent/adr/README.md` | `uv run pytest`: 172 passed, 2 skipped; `uv run ruff check` и `uv run ruff format --check` по изменённым файлам без замечаний |
| 2026-12-23 | Опрос ADR-0006 | Проведён опрос Q1–Q11, Q13 (Q6 и Q12 закрыты Q1 A), создан `agent/adr/0006-local-translation.md`; решения перенесены в `docs/ADR.md` как ADR-0006/Q1–Q11, Q13; обновлены поправки `agent/adr/0001-requirements.md`, `agent/adr/README.md`, добавлен этап 7.7 в `agent/PLAN.md` и `agent/PROGRESS.md` | Документы обновлены, код не изменялся |
| 2026-12-23 | Опрос ADR-0007 | Проведён опрос Q1–Q12, создан `agent/adr/0007-text-cache-only.md`; решения перенесены в `docs/ADR.md` как ADR-0007/Q1–Q12; внесены поправки в `agent/adr/0001-requirements.md`, `agent/adr/0003-bugfix.md`, `agent/adr/0006-local-translation.md`; обновлены `agent/adr/README.md`, `agent/PLAN.md` (задача 7.7.3) и `agent/PROGRESS.md` | Документы обновлены, код не изменялся |
