from config import settings
from services.admin_store import is_admin, is_super_admin

__all__ = ["is_admin", "is_super_admin", "menu_for", "telegram_id_from"]


def menu_for(telegram_id: int | None):
    from bot.keyboards import main_menu

    return main_menu(show_admin=is_admin(telegram_id))


def telegram_id_from(event) -> int | None:
    """ID пользователя из Message или CallbackQuery."""
    user = getattr(event, "from_user", None)
    if user:
        return user.id
    msg = getattr(event, "message", None)
    if msg and msg.from_user and not msg.from_user.is_bot:
        return msg.from_user.id
    return None
