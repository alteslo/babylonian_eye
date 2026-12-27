# Журнал опроса: модель прямоугольника блока

- Статус: действует

Дата: 2026-12-23. Формат: один вопрос — один ответ. Журнал фиксирует ход опроса и принятые решения; задачи и прогресс ведутся в `agent/PLAN.md` (этап 8) и `agent/PROGRESS.md`.

## Исходное состояние

Поле `rect` в `TextBlock` и `CachedBlock` (`babylonian_eye/core/models.py`) имеет тип `tuple[int, int, int, int]`; порядок элементов `(left, top, right, bottom)` описан только в docstring. Модули `core/ocr.py`, `core/render.py`, `core/cache.py` и тесты обращаются к элементам по индексу и распаковывают кортеж. В `platform/win32.py` и `ui/` используется другая конвенция прямоугольника области экрана — `(left, top, width, height)`.

## Решения

| № | Вопрос | Ответ | Решение |
|---|--------|-------|---------|
| Q1 | Форма типа прямоугольника | B | `Rect(NamedTuple)` в `core/models.py` с полями `left`, `top`, `right`, `bottom`. |
| Q2 | Область применения `Rect` | B | `Rect` во всех функциях слоя `core`, работающих с блоками (`ocr.py`, `render.py`, `cache.py`, `pipeline.py`); `platform/` и `ui/` не меняются; `TranslationPipeline.process(left, top, width, height)` остаётся с четырьмя аргументами. |
| Q3 | Формат `rect` в JSON-кэше | A | Список `[left, top, right, bottom]`; `_decode_blocks` создаёт `Rect(*rect)`. |
| Q4 | Свойства и проверки `Rect` | B | Свойства `width` и `height`; проверок в конструкторе нет. |
| Q5 | Фиксация решения | A | Журнал `agent/adr/0005-rect-model.md`, раздел `ADR-0005` в `docs/ADR.md`, задача `8.6` в `agent/PLAN.md` и `agent/PROGRESS.md`. |

## Поправки

Изменения решений Q1–Q5 вносятся сюда в формате: дата, номер вопроса, новое решение, причина.

## Последствия

`Rect(NamedTuple)` используется в `core/models.py`, `core/ocr.py`, `core/render.py`, `core/cache.py` и тестах; JSON-формат кэша не изменился.
