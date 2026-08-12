"""Импорт пользователей GetCourse из CSV-выгрузки (без API)."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from constants import (
    GETCOURSE_FACTOR_MAP,
    GETCOURSE_FIELD_MAP,
    GETCOURSE_METRIC_MAP,
    STATE_METRICS_LABELS,
)
from services.survey_import import (
    dedupe_survey_users,
    is_survey_export,
    survey_header_mapping,
    survey_row_to_gc_user,
)

# Заголовки CSV GetCourse → ключ поля в GetCourse
HEADER_TO_GC_KEY: dict[str, str] = {}

for _tracker, gc_key in GETCOURSE_FIELD_MAP.items():
    HEADER_TO_GC_KEY[gc_key.lower()] = gc_key
    HEADER_TO_GC_KEY[_tracker.lower()] = gc_key

for metric, gc_key in GETCOURSE_METRIC_MAP.items():
    HEADER_TO_GC_KEY[gc_key.lower()] = gc_key
    HEADER_TO_GC_KEY[metric.lower()] = gc_key
    HEADER_TO_GC_KEY[STATE_METRICS_LABELS[metric].lower()] = gc_key

for factor, gc_key in GETCOURSE_FACTOR_MAP.items():
    HEADER_TO_GC_KEY[gc_key.lower()] = gc_key
    HEADER_TO_GC_KEY[factor.lower()] = gc_key

EMAIL_HEADERS = {
    "email",
    "e-mail",
    "эл. почта",
    "эл.почта",
    "эл. адрес",
    "электронная почта",
    "почта",
}

NAME_HEADERS = {"имя", "name", "first_name", "first name", "пользователь"}

ID_HEADERS = {"id", "user_id", "getcourse_user_id"}


def _read_csv_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    raw = path.read_bytes()
    text = None
    for encoding in ("utf-8-sig", "cp1251", "utf-8", "latin-1"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError(f"Не удалось прочитать кодировку файла: {path}")

    for delimiter in (";", ",", "\t"):
        try:
            rows = list(csv.DictReader(text.splitlines(), delimiter=delimiter))
            if rows and len(rows[0]) > 1:
                headers = list(rows[0].keys())
                return headers, [{k: (v or "").strip() for k, v in row.items()} for row in rows]
        except csv.Error:
            continue

    raise ValueError(f"Не удалось разобрать CSV: {path}")


def csv_row_to_gc_user(row: dict[str, str]) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    email = ""
    first_name = ""
    user_id = None

    for header, value in row.items():
        if not header or not value:
            continue
        h = header.strip().lower()

        if h in EMAIL_HEADERS:
            email = value.strip().lower()
            continue
        if h in NAME_HEADERS:
            first_name = value.strip()
            continue
        if h in ID_HEADERS:
            user_id = value.strip()
            continue

        gc_key = HEADER_TO_GC_KEY.get(h, header.strip())
        fields[gc_key] = value

    return {
        "id": user_id,
        "email": email,
        "first_name": first_name,
        "fields": fields,
        **fields,
    }


def _rows_to_users(headers: list[str], rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    if is_survey_export(headers):
        users = [survey_row_to_gc_user(row) for row in rows]
        return dedupe_survey_users(users)
    return [csv_row_to_gc_user(row) for row in rows]


def load_users_from_csv(path: Path) -> list[dict[str, Any]]:
    headers, rows = _read_csv_rows(path)
    return _rows_to_users(headers, rows)


def show_csv_columns(path: Path) -> None:
    headers, rows = _read_csv_rows(path)
    print(f"Файл: {path}")
    print(f"Строк: {len(rows)}")
    print(f"Колонок: {len(headers)}\n")

    if is_survey_export(headers):
        print("Формат: экспорт анкет GetCourse (surveyanswer_export)\n")
        print("Сопоставление колонок:")
        for i, (header, mapped) in enumerate(survey_header_mapping(headers), 1):
            mark = mapped if mapped else "—"
            print(f"  {i:2}. {header!r}  →  {mark}")
        if rows:
            user = survey_row_to_gc_user(rows[0])
        else:
            user = {}
    else:
        print("Заголовки CSV:")
        for i, h in enumerate(headers, 1):
            mapped = HEADER_TO_GC_KEY.get(h.strip().lower(), "—")
            print(f"  {i:2}. {h!r}  →  {mapped}")
        user = csv_row_to_gc_user(rows[0]) if rows else {}

    if rows and user:
        print("\nПример первой строки (ключевые поля):")
        for key in ("email", "first_name", "age", "weight", "main_request", "questionnaire_submitted"):
            val = user.get(key) or (user.get("fields") or {}).get(key)
            if val:
                print(f"  {key}: {val}")
        fields = user.get("fields") or {}
        metrics = [k for k in fields if k.startswith("metric_")]
        if metrics:
            print(f"  metrics: {len(metrics)} шт.")


def load_users_from_xlsx(path: Path) -> list[dict[str, Any]]:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise ValueError("Для XLSX установите openpyxl: pip install openpyxl") from exc

    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = workbook.active
        rows_iter = sheet.iter_rows(values_only=True)
        header_row = next(rows_iter, None)
        if not header_row:
            return []

        headers = [str(cell).strip() if cell is not None else "" for cell in header_row]
        row_dicts: list[dict[str, str]] = []
        for row in rows_iter:
            if not row or not any(cell is not None and str(cell).strip() for cell in row):
                continue
            row_dicts.append(
                {
                    headers[i]: ("" if row[i] is None else str(row[i]).strip())
                    for i in range(len(headers))
                    if headers[i]
                }
            )
        return _rows_to_users(headers, row_dicts)
    finally:
        workbook.close()


def load_users_from_file(path: Path) -> list[dict[str, Any]]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return load_users_from_csv(path)
    if suffix in {".xlsx", ".xlsm", ".xltx", ".xltm"}:
        return load_users_from_xlsx(path)

    text = path.read_text(encoding="utf-8-sig")
    data = json.loads(text)
    if isinstance(data, list):
        return [u for u in data if isinstance(u, dict)]
    if isinstance(data, dict):
        for key in ("users", "items", "info", "data"):
            val = data.get(key)
            if isinstance(val, list):
                return [u for u in val if isinstance(u, dict)]
            if isinstance(val, dict) and "items" in val:
                items = val["items"]
                if isinstance(items, str):
                    items = json.loads(items)
                if isinstance(items, list):
                    return [u for u in items if isinstance(u, dict)]
    raise ValueError(f"Не удалось разобрать файл: {path}")
