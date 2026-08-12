import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from services.getcourse import get_getcourse_client


async def main() -> None:
    gc = get_getcourse_client()
    data = await gc.get_custom_fields()
    fields = data.get("info") or []
    user_fields = [f for f in fields if isinstance(f, dict) and f.get("context_type") == "user"]
    print(f"Всего полей пользователя: {len(user_fields)}")
    custom = [f for f in user_fields if not str(f.get("title", "")).startswith("gc_system")]
    print(f"Пользовательских (не UTM): {len(custom)}\n")
    for f in custom:
        print(f"  id={f.get('id')}  title={f.get('title')!r}  type={f.get('type')}")
    if not custom:
        print("⚠ В GetCourse НЕТ доп. полей под анкету — только системные UTM.")
        print("  Анкета, скорее всего, не сохраняет ответы в поля пользователя.")


if __name__ == "__main__":
    asyncio.run(main())
