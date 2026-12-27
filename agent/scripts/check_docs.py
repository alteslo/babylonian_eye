#!/usr/bin/env python3
"""Валидатор документов каталога agent/.

Проверяет инварианты PLAN.md, PROGRESS.md, ARCHIVE.md, JOURNAL.md, BACKLOG.md и ADR.
Скрипт использует только стандартную библиотеку и переносится копированием в другой проект;
имена файлов, словарь статусов, заголовки и колонки таблиц задаются константами ниже,
пути — аргументами CLI.

Запуск:
    python3 agent/scripts/check_docs.py
    python3 agent/scripts/check_docs.py --root /path/to/project --agent-dir agent
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

# --- Константы проекта (меняются при переносе в другой проект) ---

PLAN_FILE = "PLAN.md"
PROGRESS_FILE = "PROGRESS.md"
ARCHIVE_FILE = "ARCHIVE.md"
JOURNAL_FILE = "JOURNAL.md"
BACKLOG_FILE = "BACKLOG.md"
ADR_DIR = "adr"
ADR_README = "README.md"

STAGE_STATUSES = ("не начат", "в работе", "выполнен", "отменён")
ACTIVE_STATUSES = ("не начат", "в работе")
CLOSED_STATUSES = ("выполнен", "отменён")
ADR_STATUSES = ("действует", "заменён")

CURRENT_STAGE_FIELD = "- Текущий этап:"
NEXT_STEP_FIELD = "- Следующий шаг:"

STAGES_TABLE_HEADING = "## Статусы этапов"
STAGES_TABLE_HEADER = "| Этап |"
CONSEQUENCES_HEADING = "## Последствия"
BACKLOG_COLUMNS = ("источник", "описание", "приоритет", "связь с этапом")

# Регулярные выражения форматов.

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
STAGE_ROW_RE = re.compile(r"^\|\s*(\d+)\s*—\s*(?P<name>[^|]*?)\s*\|\s*(?P<status>[^|]*?)\s*\|\s*(?P<start>[^|]*?)\s*\|\s*(?P<end>[^|]*?)\s*\|$")
PLAN_STAGE_RE = re.compile(r"^##\s+Этап\s+(\d+)\s+—\s+(?P<title>.+?)(?:\s+\((?P<note>[^()]*)\))?\s*$")
PLAN_TASK_RE = re.compile(r"^-\s+(\d+)\.(\d+)\s+")
PROGRESS_TASK_RE = re.compile(r"^-\s+\[(?P<mark>[ x])\]\s+(?P<stage>\d+)\.(?P<task>\d+)(?P<rest>.*)$")
PROGRESS_DONE_DATE_RE = re.compile(r"^ \((\d{4}-\d{2}-\d{2})\)")
ARCHIVE_TASK_RE = re.compile(r"^-\s+(\d+)\.(\d+)\s+")
JOURNAL_ROW_RE = re.compile(r"^\|\s*(\d{4}-\d{2}-\d{2})\s*\|")
ADR_README_ROW_RE = re.compile(r"^\|\s*ADR-(\d{4})\s*\|.*\|\s*(?P<status>[^|]*?)\s*\|\s*$")
ADR_STATUS_FIELD_RE = re.compile(r"^-\s+Статус:\s*(?P<value>.+?)\s*$")
ADR_LINK_RE = re.compile(r"ADR-(\d{4})/((?:Q\d+(?:[–-]Q\d+)?)(?:,\s*Q\d+(?:[–-]Q\d+)?)*)")
Q_ITEM_RE = re.compile(r"Q(\d+)(?:[–-]Q(\d+))?")
ADR_FILE_RE = re.compile(r"^(\d{4})-.+\.md$")
ADR_QUESTION_RE = re.compile(r"\bQ(\d+)\b")

# --- Вспомогательные структуры и функции ---


@dataclass(frozen=True)
class Error:
    """Ошибка проверки."""

    path: Path
    line: int
    message: str

    def format(self, root: Path) -> str:
        """Возвращает строку ошибки в формате path:line: message."""
        try:
            shown = self.path.relative_to(root)
        except ValueError:
            shown = self.path
        if self.line > 0:
            return f"{shown}:{self.line}: {self.message}"
        return f"{shown}: {self.message}"


def read_lines(path: Path, errors: list[Error]) -> list[str]:
    """Читает файл построчно; при отсутствии добавляет ошибку."""
    if not path.is_file():
        errors.append(Error(path, 0, "файл не найден"))
        return []
    return path.read_text(encoding="utf-8").splitlines()


def is_valid_date(value: str) -> bool:
    """Проверяет формат и корректность даты YYYY-MM-DD."""
    if not DATE_RE.match(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def stage_status_from_note(note: str | None) -> str:
    """Определяет статус этапа из примечания в заголовке PLAN.md."""
    if not note:
        return "не начат"
    for status in STAGE_STATUSES:
        if status in note:
            return status
    return "не начат"


def parse_plan_stages(lines: list[str]) -> dict[int, tuple[int, str, str]]:
    """Возвращает этапы PLAN.md: номер -> (строка, заголовок, статус)."""
    stages: dict[int, tuple[int, str, str]] = {}
    for number, line in enumerate(lines, start=1):
        match = PLAN_STAGE_RE.match(line)
        if match:
            stages[int(match.group(1))] = (
                number,
                match.group("title").strip(),
                stage_status_from_note(match.group("note")),
            )
    return stages


def parse_plan_tasks(lines: list[str]) -> dict[str, int]:
    """Возвращает задачи PLAN.md: 'N.M' -> номер строки."""
    tasks: dict[str, int] = {}
    for number, line in enumerate(lines, start=1):
        match = PLAN_TASK_RE.match(line)
        if match:
            tasks[f"{match.group(1)}.{match.group(2)}"] = number
    return tasks


def parse_progress_tasks(lines: list[str], errors: list[Error], path: Path) -> dict[str, tuple[int, str, str]]:
    """Возвращает задачи PROGRESS.md: 'N.M' -> (строка, отметка, дата)."""
    tasks: dict[str, tuple[int, str, str]] = {}
    for number, line in enumerate(lines, start=1):
        match = PROGRESS_TASK_RE.match(line)
        if not match:
            continue
        key = f"{match.group('stage')}.{match.group('task')}"
        if key in tasks:
            errors.append(Error(path, number, f"задача {key} повторяется"))
        mark = match.group("mark")
        rest = match.group("rest")
        task_date = ""
        if mark == "x":
            date_match = PROGRESS_DONE_DATE_RE.match(rest)
            if not date_match:
                errors.append(Error(path, number, f"у задачи {key} нет даты выполнения"))
            else:
                task_date = date_match.group(1)
                if not is_valid_date(task_date):
                    errors.append(Error(path, number, f"у задачи {key} некорректная дата {task_date}"))
        tasks[key] = (number, mark, task_date)
    return tasks


def parse_archive_tasks(lines: list[str], errors: list[Error], path: Path) -> dict[str, int]:
    """Возвращает задачи ARCHIVE.md: 'N.M' -> номер строки."""
    tasks: dict[str, int] = {}
    for number, line in enumerate(lines, start=1):
        match = ARCHIVE_TASK_RE.match(line)
        if not match:
            continue
        key = f"{match.group(1)}.{match.group(2)}"
        if key in tasks:
            errors.append(Error(path, number, f"задача {key} повторяется в архиве"))
        tasks[key] = number
    return tasks


def parse_progress_statuses(lines: list[str], errors: list[Error], path: Path) -> dict[int, tuple[int, str, str, str]]:
    """Возвращает статусы этапов PROGRESS.md: номер -> (строка, статус, начало, завершение)."""
    statuses: dict[int, tuple[int, str, str, str]] = {}
    in_table = False
    found_table = False
    for number, line in enumerate(lines, start=1):
        if line.strip() == STAGES_TABLE_HEADING:
            in_table = True
            continue
        if in_table and line.startswith("## "):
            break
        if not in_table:
            continue
        if line.strip().startswith(STAGES_TABLE_HEADER):
            found_table = True
            continue
        match = STAGE_ROW_RE.match(line)
        if not match:
            continue
        stage = int(match.group(1))
        status = match.group("status").strip()
        start = match.group("start").strip()
        end = match.group("end").strip()
        if status not in STAGE_STATUSES:
            errors.append(Error(path, number, f"неизвестный статус этапа {stage}: {status!r}"))
        if stage in statuses:
            errors.append(Error(path, number, f"этап {stage} повторяется в таблице статусов"))
        statuses[stage] = (number, status, start, end)
    if not found_table:
        errors.append(Error(path, 0, "не найдена таблица статусов этапов"))
    return statuses


# --- Проверки ---


def check_required_fields(lines: list[str], path: Path, errors: list[Error]) -> None:
    """Проверяет поля «Текущий этап» и «Следующий шаг» в PROGRESS.md."""
    for field in (CURRENT_STAGE_FIELD, NEXT_STEP_FIELD):
        found = False
        for number, line in enumerate(lines, start=1):
            if line.startswith(field):
                found = True
                if not line[len(field) :].strip():
                    errors.append(Error(path, number, f"пустое поле {field}"))
                break
        if not found:
            errors.append(Error(path, 0, f"не найдено поле {field}"))


def check_stage_table(statuses: dict[int, tuple[int, str, str, str]], path: Path, errors: list[Error]) -> None:
    """Проверяет даты начала и завершения в таблице статусов."""
    for stage, (line, status, start, end) in statuses.items():
        if status == "в работе" and not start:
            errors.append(Error(path, line, f"у этапа {stage} в работе нет даты начала"))
        if status in CLOSED_STATUSES and not end:
            errors.append(Error(path, line, f"у этапа {stage} ({status}) нет даты завершения"))
        if status == "не начат" and (start or end):
            errors.append(Error(path, line, f"у этапа {stage} (не начат) указаны даты"))
        for value in (start, end):
            if value and not is_valid_date(value):
                errors.append(Error(path, line, f"у этапа {stage} некорректная дата {value}"))


def check_stages_consistency(
    plan_stages: dict[int, tuple[int, str, str]],
    progress_statuses: dict[int, tuple[int, str, str, str]],
    plan_path: Path,
    progress_path: Path,
    errors: list[Error],
) -> None:
    """Сверяет этапы и статусы между PLAN.md и PROGRESS.md."""
    for stage, (plan_line, _title, plan_status) in plan_stages.items():
        if stage not in progress_statuses:
            errors.append(Error(plan_path, plan_line, f"этап {stage} отсутствует в таблице статусов PROGRESS.md"))
            continue
        progress_line, progress_status, _start, _end = progress_statuses[stage]
        if plan_status != progress_status:
            errors.append(
                Error(
                    plan_path,
                    plan_line,
                    f"статус этапа {stage} в PLAN.md ({plan_status}) не совпадает со статусом в PROGRESS.md ({progress_status}, строка {progress_line})",
                )
            )
    for stage, (progress_line, _status, _start, _end) in progress_statuses.items():
        if stage not in plan_stages:
            errors.append(Error(progress_path, progress_line, f"этап {stage} отсутствует в PLAN.md"))


def check_tasks(
    plan_tasks: dict[str, int],
    progress_tasks: dict[str, tuple[int, str, str]],
    archive_tasks: dict[str, int],
    progress_statuses: dict[int, tuple[int, str, str, str]],
    plan_path: Path,
    progress_path: Path,
    archive_path: Path,
    errors: list[Error],
) -> None:
    """Сверяет задачи PLAN.md, PROGRESS.md и ARCHIVE.md."""
    # Задачи активных этапов должны совпадать в PLAN.md и PROGRESS.md.
    for key, plan_line in plan_tasks.items():
        stage = int(key.split(".")[0])
        if key not in progress_tasks:
            errors.append(Error(plan_path, plan_line, f"задача {key} отсутствует в PROGRESS.md"))
            continue
        if stage in progress_statuses:
            status = progress_statuses[stage][1]
            if status in CLOSED_STATUSES:
                errors.append(Error(plan_path, plan_line, f"задача {key} относится к этапу {stage} со статусом {status}; этап должен быть свёрнут"))
    for key, (progress_line, _mark, _date) in progress_tasks.items():
        stage = int(key.split(".")[0])
        status = progress_statuses.get(stage, (0, "", "", ""))[1]
        if status in ACTIVE_STATUSES and key not in plan_tasks:
            errors.append(Error(progress_path, progress_line, f"задача {key} отсутствует в PLAN.md"))
        if status in CLOSED_STATUSES and key in plan_tasks:
            errors.append(Error(progress_path, progress_line, f"задача {key} этапа {stage} ({status}) не должна быть в PLAN.md"))
        if status in CLOSED_STATUSES and key not in archive_tasks:
            errors.append(Error(progress_path, progress_line, f"задача {key} этапа {stage} ({status}) отсутствует в ARCHIVE.md"))

    # Задачи архива должны быть отмечены в PROGRESS.md и относиться к закрытым этапам.
    for key, archive_line in archive_tasks.items():
        stage = int(key.split(".")[0])
        if key not in progress_tasks:
            errors.append(Error(archive_path, archive_line, f"задача {key} отсутствует в PROGRESS.md"))
        else:
            progress_line, mark, _date = progress_tasks[key]
            if mark != "x":
                errors.append(Error(archive_path, archive_line, f"задача {key} в PROGRESS.md (строка {progress_line}) не отмечена [x]"))
        if stage not in progress_statuses:
            errors.append(Error(archive_path, archive_line, f"этап {stage} задачи {key} отсутствует в PROGRESS.md"))
        elif progress_statuses[stage][1] not in CLOSED_STATUSES:
            errors.append(Error(archive_path, archive_line, f"задача {key} относится к этапу {stage} со статусом {progress_statuses[stage][1]}; архив только для выполненных и отменённых этапов"))


def check_journal(
    progress_lines: list[str],
    progress_path: Path,
    journal_path: Path,
    errors: list[Error],
) -> None:
    """Проверяет JOURNAL.md: даты не возрастают, ссылка есть в PROGRESS.md."""
    lines = read_lines(journal_path, errors)
    if not lines:
        return
    previous: str | None = None
    for number, line in enumerate(lines, start=1):
        match = JOURNAL_ROW_RE.match(line)
        if not match:
            continue
        value = match.group(1)
        if not is_valid_date(value):
            errors.append(Error(journal_path, number, f"некорректная дата {value}"))
            continue
        if previous is not None and value > previous:
            errors.append(Error(journal_path, number, f"дата {value} больше предыдущей {previous}; записи должны идти от нового к старому"))
        previous = value
    if not any(JOURNAL_FILE in line for line in progress_lines):
        errors.append(Error(progress_path, 0, f"нет ссылки на {JOURNAL_FILE}"))


def check_adr_files(
    adr_dir: Path,
    errors: list[Error],
) -> dict[int, str]:
    """Проверяет ADR: поля «Статус» и «Последствия», состав в README.md."""
    readme_path = adr_dir / ADR_README
    readme_lines = read_lines(readme_path, errors)
    readme_statuses: dict[int, tuple[int, str]] = {}
    for number, line in enumerate(readme_lines, start=1):
        match = ADR_README_ROW_RE.match(line)
        if not match:
            continue
        adr_number = int(match.group(1))
        status = match.group("status").strip()
        if not status.startswith(ADR_STATUSES):
            errors.append(Error(readme_path, number, f"неизвестный статус ADR-{adr_number:04d}: {status!r}"))
        readme_statuses[adr_number] = (number, status)

    files: dict[int, Path] = {}
    if adr_dir.is_dir():
        for path in sorted(adr_dir.glob("*.md")):
            match = ADR_FILE_RE.match(path.name)
            if match:
                files[int(match.group(1))] = path
    for adr_number, path in files.items():
        lines = read_lines(path, errors)
        status_value = ""
        has_consequences = False
        for number, line in enumerate(lines, start=1):
            status_match = ADR_STATUS_FIELD_RE.match(line)
            if status_match:
                status_value = status_match.group("value").strip()
                if not status_value.startswith(ADR_STATUSES):
                    errors.append(Error(path, number, f"неизвестный статус ADR: {status_value!r}"))
            if line.strip() == CONSEQUENCES_HEADING:
                has_consequences = True
        if not status_value:
            errors.append(Error(path, 0, "нет поля «- Статус:»"))
        if not has_consequences:
            errors.append(Error(path, 0, "нет раздела «## Последствия»"))
        if adr_number not in readme_statuses:
            errors.append(Error(readme_path, 0, f"ADR-{adr_number:04d} отсутствует в таблице состава"))
        elif status_value:
            readme_status = readme_statuses[adr_number][1]
            if status_value.split()[0] != readme_status.split()[0]:
                errors.append(
                    Error(
                        readme_path,
                        readme_statuses[adr_number][0],
                        f"статус ADR-{adr_number:04d} в README ({readme_status}) не совпадает со статусом в файле ({status_value})",
                    )
                )
    for adr_number, (readme_line, _status) in readme_statuses.items():
        if adr_number not in files:
            errors.append(Error(readme_path, readme_line, f"ADR-{adr_number:04d} не найден файлом в {adr_dir.name}/"))
    return {number: path.name for number, path in files.items()}


def check_adr_links(
    agent_dir: Path,
    adr_files: dict[int, str],
    adr_dir: Path,
    errors: list[Error],
) -> None:
    """Проверяет ссылки ADR-000N/Qn во всех Markdown-файлах agent/."""
    adr_questions: dict[int, set[int]] = {}
    for adr_number, file_name in adr_files.items():
        path = adr_dir / file_name
        text = path.read_text(encoding="utf-8")
        adr_questions[adr_number] = {int(match) for match in ADR_QUESTION_RE.findall(text)}

    for path in sorted(agent_dir.rglob("*.md")):
        lines = path.read_text(encoding="utf-8").splitlines()
        for number, line in enumerate(lines, start=1):
            for link in ADR_LINK_RE.finditer(line):
                adr_number = int(link.group(1))
                if adr_number not in adr_files:
                    errors.append(Error(path, number, f"ссылка {link.group(0)}: файл ADR-{adr_number:04d} не найден"))
                    continue
                for item in Q_ITEM_RE.finditer(link.group(2)):
                    start = int(item.group(1))
                    end = int(item.group(2)) if item.group(2) else start
                    for question in range(start, end + 1):
                        if question not in adr_questions.get(adr_number, set()):
                            errors.append(Error(path, number, f"ссылка {link.group(0)}: вопрос Q{question} отсутствует в ADR-{adr_number:04d}"))


def check_backlog(agent_dir: Path, errors: list[Error]) -> None:
    """Проверяет BACKLOG.md, если файл существует."""
    path = agent_dir / BACKLOG_FILE
    if not path.is_file():
        return
    lines = read_lines(path, errors)
    header = None
    for line in lines:
        if line.strip().startswith("|") and BACKLOG_COLUMNS[0] in line.lower():
            header = line.lower()
            break
    if header is None:
        columns = "», «".join(BACKLOG_COLUMNS)
        errors.append(Error(path, 0, f"не найдена таблица с колонками «{columns}»"))
        return
    for column in BACKLOG_COLUMNS:
        if column not in header:
            errors.append(Error(path, 0, f"в таблице BACKLOG.md нет колонки «{column}»"))


# --- Точка входа ---


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Разбирает аргументы командной строки; без --root требует каталог agent на два уровня выше скрипта."""
    default_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Проверка документов каталога agent/")
    parser.add_argument("--root", type=Path, default=None, help="корень репозитория (по умолчанию — на два уровня выше скрипта)")
    parser.add_argument("--agent-dir", type=Path, default=None, help="каталог agent (по умолчанию <root>/agent)")
    args = parser.parse_args(argv)
    if args.root is None:
        if args.agent_dir is None and not (default_root / "agent").is_dir():
            parser.error(f"каталог agent не найден в {default_root}; передайте --root <корень проекта>")
        args.root = default_root
    return args


def main(argv: list[str] | None = None) -> int:
    """Выполняет проверки и возвращает код 0 при успехе, 1 при ошибках."""
    args = parse_args(argv or sys.argv[1:])
    root = args.root.resolve()
    agent_dir = args.agent_dir
    if agent_dir is None:
        agent_dir = root / "agent"
    elif not agent_dir.is_absolute():
        agent_dir = root / agent_dir

    errors: list[Error] = []
    plan_path = agent_dir / PLAN_FILE
    progress_path = agent_dir / PROGRESS_FILE
    archive_path = agent_dir / ARCHIVE_FILE
    journal_path = agent_dir / JOURNAL_FILE
    adr_dir = agent_dir / ADR_DIR

    plan_lines = read_lines(plan_path, errors)
    progress_lines = read_lines(progress_path, errors)
    archive_lines = read_lines(archive_path, errors)

    plan_stages = parse_plan_stages(plan_lines)
    plan_tasks = parse_plan_tasks(plan_lines)
    progress_statuses = parse_progress_statuses(progress_lines, errors, progress_path)
    progress_tasks = parse_progress_tasks(progress_lines, errors, progress_path)
    archive_tasks = parse_archive_tasks(archive_lines, errors, archive_path)

    check_required_fields(progress_lines, progress_path, errors)
    check_stage_table(progress_statuses, progress_path, errors)
    check_stages_consistency(plan_stages, progress_statuses, plan_path, progress_path, errors)
    check_tasks(
        plan_tasks,
        progress_tasks,
        archive_tasks,
        progress_statuses,
        plan_path,
        progress_path,
        archive_path,
        errors,
    )
    check_journal(progress_lines, progress_path, journal_path, errors)
    adr_files = check_adr_files(adr_dir, errors)
    check_adr_links(agent_dir, adr_files, adr_dir, errors)
    check_backlog(agent_dir, errors)

    if errors:
        for error in errors:
            print(error.format(root))
        print(f"Ошибок: {len(errors)}")
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
