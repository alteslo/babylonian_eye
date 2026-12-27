# Журнал опроса: рефакторинг структуры

- Статус: действует

Дата: 2026-12-22. Формат: один вопрос — один ответ. Журнал фиксирует ход опроса и принятые решения; задачи и прогресс ведутся в `agent/PLAN.md` (этап 8) и `agent/PROGRESS.md`.

## Исходное состояние

- Пакет `babylonian_eye/` плоский: 15 модулей верхнего уровня и подпакет `translate/`.
- `lens.py` (735 строк) смешивает конвейер перевода, статусы Q19, Win32 click-through и окно Qt.
- `region.py` и `lens.py` дублируют расчёт физических координат; `panel.py` и `region.py` импортируют статусы из `lens.py`.
- Константы провайдеров, цветов, хоткеев и размеров размазаны по модулям.
- Базовая проверка до изменений: `uv run pytest` — 152 passed, 2 skipped; `uv run ruff check .` — без замечаний.

## Решения

| № | Вопрос | Ответ | Решение |
|---|--------|-------|---------|
| Q1 | Целевая структура пакета | A | Слоистые подпакеты `core/`, `pipeline/`, `ui/`, `platform/` с переносом файлов. |
| Q2 | Размещение общих моделей и статусов | A | `core/models.py` — `TextBlock`, `CachedBlock`; `pipeline/statuses.py` — статусы Q19 и `status_for_error_kind`; `pipeline/pipeline.py` — `PipelineResult`, `TranslationPipeline`, `create_provider`; `ui/lens.py` — только окно. |
| Q3 | Размещение констант | B | Константы по слоям: `core/constants.py` (провайдеры, дефолтные хоткеи, значения конфигурации, таймауты, лимит кэша), `pipeline/statuses.py`, `ui/constants.py` (цвета, размеры, заголовки), `platform/win32.py` (флаги Win32). |
| Q4 | Объём OS-специфичного кода в `platform/` | B | В `platform/` переносится весь OS-специфичный код: `dpi.py`, `single_instance.py`, `dpapi.py`, `win32.py`; `core/` и `ui/` не содержат `ctypes`. |
| Q5 | Гранулярность разбиения крупных модулей | A | `app.py` → `ui/app.py`, `ui/tray.py`, `ui/settings_apply.py`; `region.py` → `ui/selection_overlay.py`, `ui/region_controller.py`; `lens.py` → `ui/lens.py`; `hotkeys.py` → `ui/hotkeys.py`. `LensWindow` остаётся единым классом. |
| Q6 | Старые пути импорта | A | Старые модули удаляются; все импорты в коде, тестах и `main.py` обновляются на новые пути; реэкспортов не остаётся. |
| Q7 | Структура тестов | A | Тесты зеркалируют подпакеты: `tests/core/`, `tests/pipeline/`, `tests/ui/`, `tests/platform/`; `tests/conftest.py` остаётся в корне. |
| Q8 | Журналы опроса и планы с прогрессом | B | Журналы — `agent/adr/0002-refactoring.md` и `agent/adr/0003-bugfix.md`; задачи, чекбоксы и прогресс — в `agent/PLAN.md` и `agent/PROGRESS.md`. |
| Q9 | Нумерация новых этапов | A | Добавить этапы 8 «Рефакторинг структуры» и 9 «Сверка функционала и исправление дефектов»; порядок `8 → 9 → 11`. |
| Q10 | Объём изменений в `AGENTS.md` | A | Обновить раздел «Структура и код» под подпакеты и дополнить «Обязательные документы» ссылками на журналы в `agent/adr/`; остальные разделы не менять. |

## Итоговая структура

```text
babylonian_eye/
├── __init__.py
├── core/
│   ├── constants.py
│   ├── models.py
│   ├── paths.py
│   ├── config.py
│   ├── capture.py
│   ├── ocr.py
│   ├── cache.py
│   ├── render.py
│   ├── logging_setup.py
│   └── translate/
│       ├── __init__.py
│       ├── google.py
│       └── openai_compat.py
├── pipeline/
│   ├── statuses.py
│   └── pipeline.py
├── ui/
│   ├── constants.py
│   ├── app.py
│   ├── tray.py
│   ├── settings_apply.py
│   ├── lens.py
│   ├── selection_overlay.py
│   ├── region_controller.py
│   ├── panel.py
│   ├── settings_window.py
│   └── hotkeys.py
└── platform/
    ├── dpi.py
    ├── single_instance.py
    ├── dpapi.py
    └── win32.py

tests/
├── conftest.py
├── core/
├── pipeline/
├── ui/
└── platform/

agent/adr/
├── 0002-refactoring.md
└── 0003-bugfix.md
```

## Поправки

| Дата | Вопрос | Новое решение | Причина |
|------|--------|---------------|---------|
| 2026-12-27 | Q9 | Этапы перенумерованы: 7.5 → 8, 7.6 → 9, 7.7 → 10, 8 → 11, 9 → 12; порядок `8 → 9 → 10 → 11 → 12`. | Валидатор `agent/scripts/check_docs.py` поддерживает только целочисленные номера этапов и двухуровневые задачи. |

## Последствия

Пакет разделён на слои `core/`, `pipeline/`, `ui/`, `platform/`; старые плоские модули удалены, тесты зеркалируют подпакеты. Задачи этапа 8 и чекбоксы прогресса — в `agent/PLAN.md`, `agent/ARCHIVE.md` и `agent/PROGRESS.md`.
