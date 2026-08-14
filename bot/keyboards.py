from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

from config import settings
from constants import (
    DESTRUCTION_FACTOR_LABELS,
    LAB_BIOCHEMISTRY_MARKERS,
    LAB_MARKER_GROUPS,
    LAB_MARKER_LABELS,
    WEAK_SPOT_LABELS,
)


def main_menu(*, show_admin: bool = False) -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()
    builder.row(KeyboardButton(text="📊 Моя динамика"))
    builder.row(KeyboardButton(text="✅ Недельный check-in"))
    builder.row(KeyboardButton(text="🧪 Анализы"), KeyboardButton(text="📋 Отчёт"))
    if show_admin:
        builder.row(KeyboardButton(text="⚙️ Админ-панель"))
    return builder.as_markup(resize_keyboard=True)


def admin_menu(telegram_id: int | None = None) -> ReplyKeyboardMarkup:
    from bot.utils.admin import is_super_admin

    builder = ReplyKeyboardBuilder()
    builder.row(KeyboardButton(text="📥 Импорт анкет"))
    builder.row(KeyboardButton(text="📤 Экспорт Excel"))
    builder.row(KeyboardButton(text="👥 Участники"))
    if is_super_admin(telegram_id):
        builder.row(KeyboardButton(text="🛡️ Админы"))
    builder.row(KeyboardButton(text="◀️ Назад"))
    return builder.as_markup(resize_keyboard=True)


def admin_manage_menu() -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()
    builder.row(KeyboardButton(text="➕ Добавить админа"))
    builder.row(KeyboardButton(text="➖ Удалить админа"))
    builder.row(KeyboardButton(text="◀️ Назад"))
    return builder.as_markup(resize_keyboard=True)


def remove_admin_inline(admin_ids: list[int]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for tg_id in admin_ids:
        builder.row(
            InlineKeyboardButton(
                text=f"Удалить {tg_id}",
                callback_data=f"admin_remove:{tg_id}",
            )
        )
    builder.row(InlineKeyboardButton(text="◀️ Отмена", callback_data="admin_remove_cancel"))
    return builder.as_markup()


def admin_panel_inline() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="📥 Импорт", callback_data="admin_action:import"),
        InlineKeyboardButton(text="📤 Экспорт", callback_data="admin_action:export"),
    )
    builder.row(
        InlineKeyboardButton(text="👥 Участники", callback_data="admin_action:users"),
    )
    builder.row(
        InlineKeyboardButton(text="◀️ Назад", callback_data="admin_back"),
    )
    return builder.as_markup()


def scale_keyboard() -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()
    for i in range(1, 11):
        builder.add(KeyboardButton(text=str(i)))
    builder.adjust(5, 5)
    builder.row(KeyboardButton(text="❌ Отмена"))
    return builder.as_markup(resize_keyboard=True)


def yes_no_keyboard() -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()
    builder.row(KeyboardButton(text="Да"), KeyboardButton(text="Нет"))
    builder.row(KeyboardButton(text="❌ Отмена"))
    return builder.as_markup(resize_keyboard=True)


def skip_keyboard() -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()
    builder.row(KeyboardButton(text="Пропустить"))
    builder.row(KeyboardButton(text="❌ Отмена"))
    return builder.as_markup(resize_keyboard=True)


def cancel_keyboard() -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()
    builder.row(KeyboardButton(text="❌ Отмена"))
    return builder.as_markup(resize_keyboard=True)


def questionnaire_not_found() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if settings.getcourse_questionnaire_url:
        builder.row(
            InlineKeyboardButton(
                text="Перейти к анкете",
                url=settings.getcourse_questionnaire_url,
            )
        )
    return builder.as_markup()


def sync_failed() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="Обновить данные", callback_data="refresh_data"))
    if settings.support_url:
        builder.row(InlineKeyboardButton(text="Написать в поддержку", url=settings.support_url))
    return builder.as_markup()


def fresh_labs_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="Да, сдавал базовые", callback_data="labs_basic")
    )
    builder.row(
        InlineKeyboardButton(text="Да, сдавал расширенные", callback_data="labs_extended")
    )
    builder.row(InlineKeyboardButton(text="Нет, не сдавал", callback_data="labs_no"))
    builder.row(InlineKeyboardButton(text="◀️ Назад", callback_data="labs_back_panel"))
    return builder.as_markup()


def lab_update_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="Да, загружу новые", callback_data="labs_update_yes"))
    builder.row(InlineKeyboardButton(text="Нет, пока не сдавал", callback_data="labs_update_no"))
    builder.row(InlineKeyboardButton(text="Планирую позже", callback_data="labs_update_later"))
    builder.row(InlineKeyboardButton(text="◀️ Назад", callback_data="labs_update_back"))
    return builder.as_markup()


def lab_biochemistry_keyboard(*, show_back: bool = True) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for key in LAB_BIOCHEMISTRY_MARKERS:
        label = LAB_MARKER_LABELS.get(key, key)
        builder.row(InlineKeyboardButton(text=label, callback_data=f"lab_marker:{key}"))
    builder.row(InlineKeyboardButton(text="Готово", callback_data="lab_done"))
    if show_back:
        builder.row(InlineKeyboardButton(text="◀️ Назад", callback_data="lab_group_back"))
    return builder.as_markup()


def lab_markers_keyboard(
    markers: list[str] | None = None,
    *,
    show_back: bool = False,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    items = markers or list(LAB_MARKER_LABELS.keys())
    for key in items:
        label = LAB_MARKER_LABELS.get(key, key)
        if key in LAB_MARKER_GROUPS:
            builder.row(InlineKeyboardButton(text=label, callback_data=f"lab_group:{key}"))
        else:
            builder.row(InlineKeyboardButton(text=label, callback_data=f"lab_marker:{key}"))
    builder.row(InlineKeyboardButton(text="Готово", callback_data="lab_done"))
    if show_back:
        builder.row(InlineKeyboardButton(text="◀️ Назад", callback_data="labs_back_choice"))
    return builder.as_markup()


def weak_spot_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for key, label in WEAK_SPOT_LABELS.items():
        builder.row(InlineKeyboardButton(text=label, callback_data=f"weak_spot:{key}"))
    return builder.as_markup()


def factors_keyboard(selected: list[str] | None = None) -> InlineKeyboardMarkup:
    selected = selected or []
    builder = InlineKeyboardBuilder()
    for key, label in DESTRUCTION_FACTOR_LABELS.items():
        mark = "✓ " if key in selected else ""
        builder.row(
            InlineKeyboardButton(
                text=f"{mark}{label}",
                callback_data=f"factor:{key}",
            )
        )
    builder.row(InlineKeyboardButton(text="Готово", callback_data="factors_done"))
    return builder.as_markup()
