"""Парсинг экспорта результатов анкетирования GetCourse (CSV/XLSX)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from constants import GETCOURSE_FIELD_MAP, GETCOURSE_METRIC_MAP

# Порядок важен: более специфичные фразы выше.
SURVEY_HEADER_RULES: tuple[tuple[str, str], ...] = (
    ("эл. адрес", "email"),
    ("электронная почта", "email"),
    ("пользователь", "name"),
    ("дата создания", "start_questionnaire_submitted_at"),
    ("номер", "survey_id"),
    ("сколько тебе лет", "age"),
    ("в каком городе", "city"),
    ("кем ты работаешь", "job"),
    ("опиши свой главный запрос", "main_request"),
    ("какая главная задача на 3 месяца", "goal_3_months"),
    ("выбери до 3 главных просадок", "weakest_area"),
    ("оцени сон:", "sleep"),
    ("оцени энергию", "energy"),
    ("оцени сексуальное желание", "libido"),
    ("оцени стабильность эрекции", "morning_erection"),
    ("оцени восстановление после", "recovery"),
    ("оцени драйв", "motivation"),
    ("оцени ясность головы", "concentration"),
    ("оцени устойчивость настроения", "mood"),
    ("оцени силовые показатели", "strength"),
    ("оцени форму:", "fitness"),
    ("оцени контроль веса", "belly_weight"),
    ("оцени общее состояние в течение дня", "daytime_wellbeing"),
    ("оцени стресс за последние 2 недели", "stress"),
    ("рост, см", "height"),
    ("вес сейчас", "weight"),
    ("талия сейчас", "waist"),
    ("есть ли анализы за последние 3 месяца", "has_fresh_labs"),
    ("что ближе к твоей ситуации", "has_trt"),
    ("как сейчас с тренировками", "workout_quality"),
)

SURVEY_FACTOR_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("snoring", ("храп",)),
    ("daytime_sleepiness", ("сонлив", "клевать носом")),
    ("sleep_deprivation", ("недосып", "мало сплю", "меньше 5", "разбит", "просыпаюсь", "засыпаю")),
    ("sweet_cravings", ("сладк", "тяга")),
    ("work_overload", ("перегруз", "переработ")),
    ("stress", ("стресс", "тревог", "нерв")),
    ("training_without_recovery", ("перетрен", "нет восстанов", "добивает")),
    ("hard_calorie_deficit", ("дефицит", "голод", "мало ем")),
    ("excess_weight", ("лишн", "живот", "талия раст")),
    ("supplements_without_reason", ("банки", "бад", "добавки")),
)

NEGATIVE_MARKERS = ("не ", "нет", "никогда", "без ", "неупотреб")


def normalize_header(header: str) -> str:
    return " ".join(header.strip().lower().split())


def is_survey_export(headers: list[str]) -> bool:
    normalized = {normalize_header(header) for header in headers if header}
    if "эл. адрес" in normalized:
        return True
    return any("оцени сон" in header for header in normalized)


def match_survey_field(header: str) -> str | None:
    normalized = normalize_header(header)
    for prefix, field_key in SURVEY_HEADER_RULES:
        if normalized.startswith(prefix) or prefix in normalized:
            return field_key
    return None


def _parse_survey_date(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%d.%m.%Y %H:%M:%S", "%d.%m.%Y"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def _contains_positive_keyword(text: str, keywords: tuple[str, ...]) -> bool:
    lowered = text.lower()
    for keyword in keywords:
        if keyword not in lowered:
            continue
        idx = lowered.find(keyword)
        window = lowered[max(0, idx - 8): idx + len(keyword) + 8]
        if any(marker in window for marker in NEGATIVE_MARKERS):
            continue
        return True
    return False


def _apply_factor_flags(mapped: dict[str, Any], row: dict[str, str]) -> None:
    texts: list[str] = []
    for header, value in row.items():
        if not value:
            continue
        normalized = normalize_header(header)
        if any(
            key in normalized
            for key in (
                "сон",
                "алкоголь",
                "трениров",
                "питан",
                "стресс",
                "ухудш",
                "пробовал",
                "список",
            )
        ):
            texts.append(str(value))

    blob = " ".join(texts).lower()
    for factor, keywords in SURVEY_FACTOR_RULES:
        if factor == "alcohol":
            alcohol_text = ""
            for header, value in row.items():
                if value and "алкоголь" in normalize_header(header):
                    alcohol_text = str(value).lower()
                    break
            if alcohol_text and "не употреб" not in alcohol_text and alcohol_text.strip() not in {"нет", "-"}:
                mapped[f"factor_{factor}"] = "1"
            continue

        if _contains_positive_keyword(blob, keywords):
            mapped[f"factor_{factor}"] = "1"


def map_survey_row(row: dict[str, str]) -> dict[str, Any]:
    mapped: dict[str, Any] = {}
    for header, value in row.items():
        if value is None or str(value).strip() == "":
            continue
        field_key = match_survey_field(header)
        if field_key:
            mapped[field_key] = str(value).strip()

    _apply_factor_flags(mapped, row)
    return mapped


def build_gc_user_from_survey(mapped: dict[str, Any]) -> dict[str, Any]:
    fields: dict[str, Any] = {}

    for tracker_key, gc_key in GETCOURSE_FIELD_MAP.items():
        if tracker_key in mapped and mapped[tracker_key] not in (None, ""):
            fields[gc_key] = mapped[tracker_key]

    for metric, gc_key in GETCOURSE_METRIC_MAP.items():
        if metric in mapped and mapped[metric] not in (None, ""):
            fields[gc_key] = mapped[metric]

    for key, value in mapped.items():
        if key.startswith("factor_"):
            fields[key] = value

    email = str(mapped.get("email", "")).strip().lower()
    submitted_at = mapped.get("start_questionnaire_submitted_at")
    if submitted_at:
        fields["questionnaire_submitted"] = submitted_at

    return {
        "id": mapped.get("survey_id"),
        "email": email,
        "first_name": mapped.get("name"),
        "fields": fields,
        **fields,
    }


def survey_row_to_gc_user(row: dict[str, str]) -> dict[str, Any]:
    mapped = map_survey_row(row)
    return build_gc_user_from_survey(mapped)


def survey_submitted_at(user: dict[str, Any]) -> datetime | None:
    fields = user.get("fields") or {}
    raw = (
        fields.get("questionnaire_submitted")
        or user.get("questionnaire_submitted")
        or fields.get("start_questionnaire_submitted_at")
    )
    return _parse_survey_date(raw)


def dedupe_survey_users(users: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Оставляет самую свежую запись на email (важно при повторных строках в экспорте)."""
    best: dict[str, tuple[datetime | None, dict[str, Any]]] = {}
    no_email: list[dict[str, Any]] = []

    for user in users:
        email = str(user.get("email") or "").strip().lower()
        if not email or "@" not in email:
            no_email.append(user)
            continue

        submitted = survey_submitted_at(user)
        current = best.get(email)
        if current is None:
            best[email] = (submitted, user)
            continue

        prev_date, _prev_user = current
        if prev_date is None and submitted is not None:
            best[email] = (submitted, user)
        elif prev_date is not None and submitted is not None and submitted > prev_date:
            best[email] = (submitted, user)
        elif prev_date is None and submitted is None:
            best[email] = (submitted, user)

    return no_email + [item[1] for item in best.values()]


def survey_header_mapping(headers: list[str]) -> list[tuple[str, str | None]]:
    result: list[tuple[str, str | None]] = []
    for header in headers:
        field = match_survey_field(header)
        if field:
            gc_key = GETCOURSE_FIELD_MAP.get(field) or GETCOURSE_METRIC_MAP.get(field) or field
            result.append((header, gc_key))
        elif header.strip().lower() in {"номер", "другое", "выбор"}:
            result.append((header, "—"))
        else:
            result.append((header, None))
    return result
