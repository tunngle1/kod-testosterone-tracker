r"""
Проверка подключения к GetCourse и просмотр полей пользователя.

Запуск:
  .venv\Scripts\python scripts\getcourse_probe.py
  .venv\Scripts\python scripts\getcourse_probe.py user@example.com
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config import settings
from constants import GETCOURSE_FACTOR_MAP, GETCOURSE_FIELD_MAP, GETCOURSE_METRIC_MAP
from services.getcourse import GetCourseError, GetCourseNetworkError, GetCourseRateLimitError, get_getcourse_client


async def main() -> None:
    email = sys.argv[1] if len(sys.argv) > 1 else None

    print("=== Настройки ===")
    print(f"Аккаунт:     {settings.getcourse_account or '(не задан)'}")
    print(f"API key:     {'***' + settings.getcourse_api_key[-4:] if settings.getcourse_api_key else '(не задан)'}")
    print(f"DEV_MODE:    {settings.dev_mode}")
    print()

    gc = get_getcourse_client()

    print("=== Дополнительные поля GetCourse ===")
    fields_resp = await gc.get_custom_fields()
    if fields_resp.get("success") is False:
        print("Ошибка:", fields_resp)
    else:
        info = fields_resp.get("info")
        if isinstance(info, dict):
            fields = fields_resp.get("fields") or info.get("fields") or info
        else:
            fields = fields_resp.get("fields") or fields_resp
        print(json.dumps(fields, ensure_ascii=False, indent=2)[:4000])
    print()

    print("=== Ожидаемый маппинг в constants.py ===")
    print("GETCOURSE_FIELD_MAP:", json.dumps(GETCOURSE_FIELD_MAP, ensure_ascii=False, indent=2))
    print()
    print("GETCOURSE_METRIC_MAP:", json.dumps(GETCOURSE_METRIC_MAP, ensure_ascii=False, indent=2))
    print()
    print("GETCOURSE_FACTOR_MAP:", json.dumps(GETCOURSE_FACTOR_MAP, ensure_ascii=False, indent=2))
    print()

    if not email:
        print("Чтобы проверить конкретного пользователя:")
        print("  .venv\\Scripts\\python scripts\\getcourse_probe.py user@example.com")
        return

    print(f"=== Экспорт пользователя: {email} ===")
    print("Запрос экспорта (может занять до 2 мин)...", flush=True)
    try:
        user = await gc.export_user_by_email(email, timeout=120)
    except GetCourseRateLimitError as exc:
        print(f"Лимит GetCourse (903): {exc}")
        return
    except GetCourseNetworkError as exc:
        print(f"Сеть: {exc}")
        print("Экспорт мог быть запущен на стороне GetCourse — повторите через минуту.")
        return
    except GetCourseError as exc:
        print(f"Ошибка GetCourse: {exc}")
        return

    if not user:
        print("Пользователь не найден, экспорт не готов или таймаут опроса.")
        print("В аккаунте нет полей анкеты — даже успешный экспорт не даст ответы опросника.")
        return

    print("Сырые данные (первые 4000 символов):")
    print(json.dumps(user, ensure_ascii=False, indent=2)[:4000])
    print()

    parsed = gc.parse_questionnaire(user)
    print("=== После парсинга ===")
    print(json.dumps(
        {
            "dates": {k: str(v) for k, v in parsed["dates"].items()},
            "profile": parsed["profile"],
            "questionnaire_complete": gc.is_questionnaire_complete(parsed),
            "start_date": str(gc.resolve_start_date(parsed["dates"])),
        },
        ensure_ascii=False,
        indent=2,
    ))


if __name__ == "__main__":
    asyncio.run(main())
