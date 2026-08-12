"""Экспорт данных трекера в Excel для тренера."""

from __future__ import annotations

import io
from datetime import date, datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from constants import (
    CORE_METRICS,
    CORE_METRICS_LABELS,
    DESTRUCTION_FACTOR_LABELS,
    LAB_MARKER_LABELS,
)
from models import LabResult, User, WeeklyCheckin
from services.cohort import format_cohort_label, format_progress, get_program_day, get_week_number

LAB_BATCH_LABELS = {
    "start": "Старт",
    "tracking_30": "30 день трекинга",
    "tracking_60": "60 день трекинга",
    "tracking_90": "90 день трекинга",
}

# --- Палитра ---
C_NAVY = "1F4E79"
C_BLUE = "2F5597"
C_SUMMARY = "D6E4F0"
C_POINT_A = "4472C4"
C_CHECKIN = "548235"
C_DYNAMICS = "7030A0"
C_LABS = "BF8F00"
C_KV_LABEL = "F2F2F2"
C_KV_ALT = "FAFAFA"
C_WHITE = "FFFFFF"
C_ZEBRA = "EBF3FB"

THIN = Side(style="thin", color="B4B4B4")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)

MAIN_HEADERS = [
    "№",
    "Участник",
    "Email",
    "Когорта",
    "Прогресс",
    "Неделя",
    "Check-in",
    "Сон",
    "Энергия",
    "Либидо",
    "Вес",
    "Талия",
    "Главный запрос",
]
NCOLS = len(MAIN_HEADERS)

COL_WIDTHS = {
    1: 5,
    2: 22,
    3: 28,
    4: 20,
    5: 18,
    6: 8,
    7: 10,
    8: 7,
    9: 9,
    10: 8,
    11: 9,
    12: 9,
    13: 38,
}


class _SheetWriter:
    def __init__(self, ws) -> None:
        self.ws = ws
        self.row = 1

    def _style(self, r: int, c: int, *, fill=None, font=None, border=True, align=WRAP) -> None:
        cell = self.ws.cell(r, c)
        if fill:
            cell.fill = fill
        if font:
            cell.font = font
        if border:
            cell.border = BORDER
        cell.alignment = align

    def _style_row(self, r: int, *, fill=None, font=None, ncols: int = NCOLS) -> None:
        for c in range(1, ncols + 1):
            self._style(r, c, fill=fill, font=font)

    def _section(self, title: str, color: str) -> None:
        r = self.row
        self.ws.cell(r, 1, "")
        self.ws.cell(r, 2, title)
        self.ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=NCOLS)
        fill = PatternFill("solid", fgColor=color)
        font = Font(bold=True, color=C_WHITE, size=10)
        for c in range(1, NCOLS + 1):
            self._style(r, c, fill=fill, font=font, align=CENTER if c == 2 else WRAP)
        self.ws.row_dimensions[r].outlineLevel = 1
        self.row += 1

    def _kv(self, label: str, value, *, alt: bool = False) -> None:
        r = self.row
        fill_label = PatternFill("solid", fgColor=C_KV_ALT if alt else C_KV_LABEL)
        fill_val = PatternFill("solid", fgColor=C_KV_ALT if alt else C_WHITE)
        self.ws.cell(r, 2, label)
        self.ws.cell(r, 3, value if value not in (None, "") else "—")
        self.ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=NCOLS)
        self._style(r, 1, border=False)
        self._style(r, 2, fill=fill_label, font=Font(bold=True, size=10))
        for c in range(3, NCOLS + 1):
            self._style(r, c, fill=fill_val, font=Font(size=10))
        self.ws.row_dimensions[r].outlineLevel = 1
        self.row += 1

    def _table_header(self, headers: list[str], start_col: int = 2) -> None:
        r = self.row
        fill = PatternFill("solid", fgColor="D9D9D9")
        font = Font(bold=True, size=10)
        for i, h in enumerate(headers):
            c = start_col + i
            self.ws.cell(r, c, h)
            self._style(r, c, fill=fill, font=font, align=CENTER)
        self.ws.row_dimensions[r].outlineLevel = 1
        self.row += 1

    def _table_row(self, values: list, *, start_col: int = 2, alt: bool = False) -> None:
        r = self.row
        fill = PatternFill("solid", fgColor=C_KV_ALT if alt else C_WHITE)
        for i, val in enumerate(values):
            c = start_col + i
            self.ws.cell(r, c, val if val not in (None, "") else "—")
            self._style(r, c, fill=fill, font=Font(size=10))
        self.ws.row_dimensions[r].outlineLevel = 1
        self.row += 1

    def _blank_detail(self) -> None:
        r = self.row
        self.ws.row_dimensions[r].outlineLevel = 1
        self.row += 1


def _fmt_delta(start, end) -> str:
    if start is None and end is None:
        return "—"
    if start is None:
        return f"→ {end}"
    if end is None:
        return f"{start} →"
    diff = end - start
    sign = "+" if diff > 0 else ""
    if isinstance(diff, float) and diff != int(diff):
        return f"{start} → {end} ({sign}{diff:.1f})"
    return f"{start} → {end} ({sign}{int(diff)})"


def _fmt_change(start, end) -> str:
    if start is None or end is None:
        return "—"
    diff = end - start
    sign = "+" if diff > 0 else ""
    return f"{sign}{diff}"


def _alcohol(val: bool | None) -> str:
    if val is True:
        return "Да"
    if val is False:
        return "Нет"
    return "—"


def _factors(factors: list | None) -> str:
    if not factors:
        return "—"
    return ", ".join(DESTRUCTION_FACTOR_LABELS.get(f, f) for f in factors)


def _latest_checkin(user: User) -> WeeklyCheckin | None:
    if not user.checkins:
        return None
    return max(user.checkins, key=lambda c: (c.week_number, c.created_at or datetime.min))


def _checkin_date(c: WeeklyCheckin) -> str:
    if c.updated_at:
        return c.updated_at.strftime("%d.%m.%Y")
    if c.created_at:
        return c.created_at.strftime("%d.%m.%Y")
    return "—"


def _setup_sheet(ws) -> None:
    ws.sheet_properties.outlinePr.summaryBelow = False
    ws.sheet_properties.outlinePr.applyStyles = True
    ws.sheet_view.showOutlineSymbols = True
    for col, width in COL_WIDTHS.items():
        ws.column_dimensions[get_column_letter(col)].width = width


def _write_participants_sheet(ws, users: list[User]) -> None:
    ws.title = "Участники"
    _setup_sheet(ws)

    # Подсказка
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=NCOLS)
    hint = ws.cell(1, 1, "▶ Нажмите «+» слева от участника, чтобы раскрыть точку А, check-in, динамику и анализы")
    hint.font = Font(italic=True, color="666666", size=10)
    hint.alignment = WRAP
    ws.row_dimensions[1].height = 22

    # Шапка
    header_row = 2
    for col, title in enumerate(MAIN_HEADERS, 1):
        ws.cell(header_row, col, title)
    fill = PatternFill("solid", fgColor=C_NAVY)
    font = Font(bold=True, color=C_WHITE, size=11)
    for col in range(1, NCOLS + 1):
        cell = ws.cell(header_row, col)
        cell.fill = fill
        cell.font = font
        cell.border = BORDER
        cell.alignment = CENTER
    ws.freeze_panes = "A3"
    ws.auto_filter.ref = f"A2:{get_column_letter(NCOLS)}2"

    w = _SheetWriter(ws)
    w.row = 3

    for idx, user in enumerate(users, 1):
        profile = user.profile
        latest = _latest_checkin(user)
        matrix = profile.state_matrix if profile else {}
        week = get_week_number(user)
        checkins_n = len({c.week_number for c in user.checkins})

        # --- Строка участника (сводка) ---
        summary_r = w.row
        summary_values = [
            idx,
            profile.name if profile else "—",
            user.email or "—",
            format_cohort_label(user.cohort_week_start),
            format_progress(user),
            week,
            f"{checkins_n} / {week}",
            getattr(latest, "sleep", None) or matrix.get("sleep", "—"),
            getattr(latest, "energy", None) or matrix.get("energy", "—"),
            getattr(latest, "libido", None) or matrix.get("libido", "—"),
            _fmt_delta(profile.weight if profile else None, latest.weight if latest else None),
            _fmt_delta(profile.waist if profile else None, latest.waist if latest else None),
            profile.main_request if profile else "—",
        ]
        for col, val in enumerate(summary_values, 1):
            ws.cell(summary_r, col, val)
        summary_fill = PatternFill("solid", fgColor=C_SUMMARY)
        for col in range(1, NCOLS + 1):
            cell = ws.cell(summary_r, col)
            cell.fill = summary_fill
            cell.font = Font(bold=True, size=11)
            cell.border = BORDER
            cell.alignment = WRAP if col >= 2 else CENTER
        w.row += 1

        detail_start = w.row

        # --- Точка А ---
        name = profile.name if profile else "—"
        start_date = user.tracker_started_at.strftime("%d.%m.%Y") if user.tracker_started_at else "—"
        w._section(f"📍  ТОЧКА А  —  {name}  ·  {start_date}", C_POINT_A)

        alt = False
        for key in CORE_METRICS:
            w._kv(CORE_METRICS_LABELS[key], matrix.get(key), alt=alt)
            alt = not alt
        if profile:
            w._kv("Вес, кг", profile.weight, alt=alt)
            alt = not alt
            w._kv("Талия, см", profile.waist, alt=alt)
            alt = not alt
            w._kv("Главный запрос", profile.main_request, alt=alt)
            alt = not alt
            w._kv("Цель на 3 месяца", profile.goal_3_months, alt=alt)

        w._blank_detail()

        # --- Check-in по неделям ---
        for checkin in sorted(user.checkins, key=lambda c: c.week_number):
            edited = " · редактирован" if checkin.updated_at else ""
            w._section(
                f"📋  CHECK-IN  —  Неделя {checkin.week_number}  ·  {_checkin_date(checkin)}{edited}",
                C_CHECKIN,
            )
            alt = False
            for key in CORE_METRICS:
                w._kv(CORE_METRICS_LABELS[key], getattr(checkin, key), alt=alt)
                alt = not alt
            w._kv("Вес, кг", checkin.weight, alt=alt)
            alt = not alt
            w._kv("Талия, см", checkin.waist, alt=alt)
            alt = not alt
            w._kv("Тренировки", checkin.training, alt=alt)
            alt = not alt
            w._kv("Питание", checkin.nutrition, alt=alt)
            alt = not alt
            w._kv("Алкоголь", _alcohol(checkin.alcohol), alt=alt)
            alt = not alt
            w._kv("Самочувствие", checkin.overall_wellbeing, alt=alt)
            alt = not alt
            w._kv("Стало лучше", checkin.improved, alt=alt)
            alt = not alt
            w._kv("Стало хуже", checkin.worsened, alt=alt)
            alt = not alt
            w._kv("Вопрос", checkin.main_question, alt=alt)
            alt = not alt
            w._kv("Факторы", _factors(checkin.factors), alt=alt)
            alt = not alt
            drops = ", ".join(CORE_METRICS_LABELS.get(d, d) for d in (checkin.drops_detected or []))
            w._kv("Просадки", drops if drops else "—", alt=alt)
            w._blank_detail()

        # --- Динамика ---
        if profile and (latest or matrix):
            w._section(
                f"📈  ДИНАМИКА  —  старт → неделя {latest.week_number if latest else '—'}",
                C_DYNAMICS,
            )
            w._table_header(["Показатель", "Старт", "Сейчас", "Δ"], start_col=2)
            for i, key in enumerate(CORE_METRICS):
                start = matrix.get(key)
                end = getattr(latest, key, None) if latest else None
                w._table_row(
                    [CORE_METRICS_LABELS[key], start, end, _fmt_change(start, end)],
                    alt=i % 2 == 1,
                )
            w._table_row(
                [
                    "Вес, кг",
                    profile.weight,
                    latest.weight if latest else None,
                    _fmt_change(profile.weight, latest.weight if latest else None),
                ],
                alt=True,
            )
            w._table_row(
                [
                    "Талия, см",
                    profile.waist,
                    latest.waist if latest else None,
                    _fmt_change(profile.waist, latest.waist if latest else None),
                ],
                alt=False,
            )
            w._blank_detail()

        # --- Анализы ---
        labs = sorted(user.lab_results, key=lambda l: (l.lab_batch or "", l.created_at or datetime.min, l.id))
        if labs:
            w._section(f"🧪  АНАЛИЗЫ  —  {len(labs)} показателей", C_LABS)
            w._table_header(["Показатель", "Значение", "Ед.", "Дата", "Этап"], start_col=2)
            for i, lab in enumerate(labs):
                w._table_row(
                    [
                        LAB_MARKER_LABELS.get(lab.marker, lab.marker),
                        lab.value,
                        lab.units,
                        lab.test_date.strftime("%d.%m.%Y") if lab.test_date else "—",
                        LAB_BATCH_LABELS.get(lab.lab_batch or "start", lab.lab_batch or ""),
                    ],
                    alt=i % 2 == 1,
                )
            w._blank_detail()

        # Скрыть детали (свёрнуто по умолчанию)
        detail_end = w.row - 1
        if detail_end >= detail_start:
            for r in range(detail_start, detail_end + 1):
                ws.row_dimensions[r].hidden = True

        # Разделитель между участниками
        sep_r = w.row
        for col in range(1, NCOLS + 1):
            ws.cell(sep_r, col, "")
            ws.cell(sep_r, col).border = Border(bottom=Side(style="medium", color=C_BLUE))
        ws.row_dimensions[sep_r].height = 6
        w.row += 1


def _write_overview_sheet(ws, users: list[User]) -> None:
    ws.title = "Сводка"
    headers = [
        "№", "Участник", "Email", "Когорта", "День", "Прогресс", "Неделя",
        "Check-in", "Анализы", "Сон Δ", "Энергия Δ", "Либидо Δ",
        "Вес", "Талия", "Запрос",
    ]
    ws.append(headers)
    fill = PatternFill("solid", fgColor=C_NAVY)
    font = Font(bold=True, color=C_WHITE, size=11)
    for col in range(1, len(headers) + 1):
        cell = ws.cell(1, col)
        cell.fill = fill
        cell.font = font
        cell.border = BORDER
        cell.alignment = CENTER
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}1"

    for idx, user in enumerate(users, 1):
        profile = user.profile
        matrix = profile.state_matrix if profile else {}
        latest = _latest_checkin(user)
        week = get_week_number(user)
        row = [
            idx,
            profile.name if profile else "—",
            user.email or "—",
            format_cohort_label(user.cohort_week_start),
            get_program_day(user) or "—",
            format_progress(user),
            week,
            f"{len({c.week_number for c in user.checkins})} / {week}",
            len(user.lab_results),
            _fmt_delta(matrix.get("sleep"), getattr(latest, "sleep", None) if latest else None),
            _fmt_delta(matrix.get("energy"), getattr(latest, "energy", None) if latest else None),
            _fmt_delta(matrix.get("libido"), getattr(latest, "libido", None) if latest else None),
            _fmt_delta(profile.weight if profile else None, latest.weight if latest else None),
            _fmt_delta(profile.waist if profile else None, latest.waist if latest else None),
            profile.main_request if profile else "—",
        ]
        ws.append(row)
        r = ws.max_row
        zebra = PatternFill("solid", fgColor=C_ZEBRA) if idx % 2 == 0 else None
        for col in range(1, len(headers) + 1):
            cell = ws.cell(r, col)
            if zebra:
                cell.fill = zebra
            cell.font = Font(size=10)
            cell.border = BORDER
            cell.alignment = WRAP

    for col_idx in range(1, len(headers) + 1):
        letter = get_column_letter(col_idx)
        max_len = max(len(str(ws.cell(r, col_idx).value or "")) for r in range(1, ws.max_row + 1))
        ws.column_dimensions[letter].width = min(max(max_len + 2, 8), 40)


async def build_export_workbook(
    session: AsyncSession,
    *,
    cohort_week: date | None = None,
) -> bytes:
    query = (
        select(User)
        .options(
            selectinload(User.profile),
            selectinload(User.checkins),
            selectinload(User.lab_results),
        )
        .where(User.point_a_created.is_(True))
        .order_by(User.cohort_week_start, User.email)
    )
    if cohort_week:
        query = query.where(User.cohort_week_start == cohort_week)

    result = await session.execute(query)
    users = list(result.scalars().all())

    wb = Workbook()
    ws_main = wb.active
    _write_participants_sheet(ws_main, users)

    ws_overview = wb.create_sheet("Сводка")
    _write_overview_sheet(ws_overview, users)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
