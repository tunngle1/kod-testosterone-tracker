"""Бизнес-логика трекера."""

from __future__ import annotations

import html
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from constants import (
    CORE_METRICS,
    CORE_METRICS_LABELS,
    DESTRUCTION_FACTOR_LABELS,
    DROP_THRESHOLD,
    LAB_BIOCHEMISTRY_MARKERS,
    LAB_MARKER_LABELS,
    LAB_MARKERS,
    STATE_METRICS_LABELS,
    TRACKING_DAYS,
    TRAINING_DAYS,
    expand_lab_markers,
)
from models import LabResult, StartProfile, User, WeeklyCheckin
from services.cohort import (
    format_cohort_label,
    format_progress,
    get_phase_info,
    get_program_day,
    get_tracking_day,
    get_week_number,
    is_in_training_period,
)


class TrackerService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_user_by_telegram(self, telegram_id: int) -> User | None:
        result = await self.session.execute(
            select(User)
            .options(
                selectinload(User.profile),
                selectinload(User.checkins),
                selectinload(User.lab_results),
            )
            .where(User.telegram_id == telegram_id)
        )
        return result.scalar_one_or_none()

    async def get_or_create_user(self, telegram_id: int) -> User:
        user = await self.get_user_by_telegram(telegram_id)
        if user:
            return user
        user = User(telegram_id=telegram_id, tracker_connected=True)
        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)
        return user

    def get_tracking_day(self, user: User) -> int | None:
        return get_tracking_day(user)

    def get_program_day(self, user: User) -> int | None:
        return get_program_day(user)

    def get_week_number(self, user: User) -> int:
        return get_week_number(user)

    def format_progress(self, user: User) -> str:
        return format_progress(user)

    def is_in_training_period(self, user: User) -> bool:
        return is_in_training_period(user)

    def format_point_a(self, profile: StartProfile) -> str:
        matrix = profile.state_matrix or {}
        lines = [
            "Я подтянул твою стартовую анкету из GetCourse.\nЭто твоя <b>точка А</b>.\n",
        ]
        for key in CORE_METRICS:
            val = matrix.get(key)
            if val is not None:
                lines.append(f"{CORE_METRICS_LABELS[key]}: {val}/10")
        if profile.weight:
            lines.append(f"Вес: {profile.weight}")
        if profile.waist:
            lines.append(f"Талия: {profile.waist}")
        if profile.main_request:
            lines.append(f"Главный запрос: {html.escape(profile.main_request)}")
        lines.append("\nТеперь мы будем смотреть не ощущения, а динамику.")
        return "\n".join(lines)

    def detect_drops(
        self,
        current: dict[str, int | None],
        previous: dict[str, int | None],
    ) -> list[str]:
        drops: list[str] = []
        for key in CORE_METRICS:
            cur = current.get(key)
            prev = previous.get(key)
            if cur is None or prev is None:
                continue
            if key == "stress":
                if cur - prev >= DROP_THRESHOLD:
                    drops.append(key)
            elif prev - cur >= DROP_THRESHOLD:
                drops.append(key)
        return drops

    def format_drop_alert(self, drops: list[str]) -> str:
        if not drops:
            return ""
        labels = [CORE_METRICS_LABELS.get(d, d) for d in drops]
        return (
            "<b>Вижу просадку. Не игнорируй.</b>\n"
            f"Просели: {', '.join(labels)}.\n\n"
            "Напиши в чат, что изменилось за неделю: "
            "сон, стресс, тренировки, питание, вес, анализы."
        )

    async def get_checkin_for_week(self, user: User, week: int | None = None) -> WeeklyCheckin | None:
        week = week if week is not None else self.get_week_number(user)
        result = await self.session.execute(
            select(WeeklyCheckin).where(
                WeeklyCheckin.user_id == user.id,
                WeeklyCheckin.week_number == week,
            )
        )
        return result.scalar_one_or_none()

    async def get_metrics_before_week(self, user: User, week: int) -> dict[str, int | None]:
        if week <= 1:
            if user.profile:
                return user.profile.state_matrix or {}
            return {}
        result = await self.session.execute(
            select(WeeklyCheckin).where(
                WeeklyCheckin.user_id == user.id,
                WeeklyCheckin.week_number == week - 1,
            )
        )
        checkin = result.scalar_one_or_none()
        if checkin:
            return {
                "sleep": checkin.sleep,
                "energy": checkin.energy,
                "libido": checkin.libido,
                "morning_erection": checkin.morning_erection,
                "recovery": checkin.recovery,
                "stress": checkin.stress,
            }
        if user.profile:
            return user.profile.state_matrix or {}
        return {}

    async def get_previous_checkin_metrics(self, user: User) -> dict[str, int | None]:
        week = self.get_week_number(user)
        return await self.get_metrics_before_week(user, week)

    def checkin_to_dict(self, checkin: WeeklyCheckin) -> dict:
        return {
            "sleep": checkin.sleep,
            "energy": checkin.energy,
            "libido": checkin.libido,
            "morning_erection": checkin.morning_erection,
            "recovery": checkin.recovery,
            "stress": checkin.stress,
            "training": checkin.training,
            "nutrition": checkin.nutrition,
            "alcohol": checkin.alcohol,
            "weight": checkin.weight,
            "waist": checkin.waist,
            "overall_wellbeing": checkin.overall_wellbeing,
            "improved": checkin.improved,
            "worsened": checkin.worsened,
            "main_question": checkin.main_question,
            "factors": list(checkin.factors or []),
        }

    async def save_checkin(self, user: User, data: dict) -> tuple[WeeklyCheckin, bool]:
        """Сохранить check-in. Одна неделя — одна запись; повтор = редактирование."""
        week = self.get_week_number(user)
        previous = await self.get_metrics_before_week(user, week)
        current = {k: data.get(k) for k in CORE_METRICS}
        drops = self.detect_drops(current, previous)
        existing = await self.get_checkin_for_week(user, week)

        if existing:
            existing.sleep = data.get("sleep")
            existing.energy = data.get("energy")
            existing.libido = data.get("libido")
            existing.morning_erection = data.get("morning_erection")
            existing.recovery = data.get("recovery")
            existing.stress = data.get("stress")
            existing.training = data.get("training")
            existing.nutrition = data.get("nutrition")
            existing.alcohol = data.get("alcohol")
            existing.weight = data.get("weight")
            existing.waist = data.get("waist")
            existing.overall_wellbeing = data.get("overall_wellbeing")
            existing.improved = data.get("improved")
            existing.worsened = data.get("worsened")
            existing.main_question = data.get("main_question")
            existing.factors = data.get("factors", [])
            existing.drops_detected = drops
            existing.updated_at = datetime.utcnow()
            checkin = existing
            created = False
        else:
            checkin = WeeklyCheckin(
                user_id=user.id,
                week_number=week,
                sleep=data.get("sleep"),
                energy=data.get("energy"),
                libido=data.get("libido"),
                morning_erection=data.get("morning_erection"),
                recovery=data.get("recovery"),
                stress=data.get("stress"),
                training=data.get("training"),
                nutrition=data.get("nutrition"),
                alcohol=data.get("alcohol"),
                weight=data.get("weight"),
                waist=data.get("waist"),
                overall_wellbeing=data.get("overall_wellbeing"),
                improved=data.get("improved"),
                worsened=data.get("worsened"),
                main_question=data.get("main_question"),
                factors=data.get("factors", []),
                drops_detected=drops,
            )
            self.session.add(checkin)
            user.last_weekly_checkin_at = datetime.utcnow()
            created = True

        user.checkin_reminder_sent = False
        await self.session.commit()
        await self.session.refresh(checkin)
        return checkin, created

    async def get_lab_status(self, user: User, *, panel_markers: list[str] | None = None) -> dict:
        from constants import get_lab_panel_markers

        if panel_markers is None and user.profile:
            panel_markers = get_lab_panel_markers(user.profile.has_fresh_labs)
        markers = expand_lab_markers(panel_markers or LAB_MARKERS)

        result = await self.session.execute(
            select(LabResult).where(LabResult.user_id == user.id)
        )
        labs = result.scalars().all()
        by_marker: dict[str, list[LabResult]] = {}
        for lab in labs:
            by_marker.setdefault(lab.marker, []).append(lab)

        legacy_biochemistry = bool(
            by_marker.get("biochemistry") and any(l.value for l in by_marker["biochemistry"])
        )

        filled = []
        missing = []
        for marker in markers:
            if marker in by_marker and any(l.value for l in by_marker[marker]):
                filled.append(marker)
            elif marker in LAB_BIOCHEMISTRY_MARKERS and legacy_biochemistry:
                filled.append(marker)
            else:
                missing.append(marker)

        return {
            "filled": filled,
            "missing": missing,
            "total_results": len(labs),
            "by_marker": by_marker,
            "panel_markers": markers,
        }

    def format_lab_status(self, status: dict, *, panel_markers: list[str] | None = None) -> str:
        markers = (
            expand_lab_markers(panel_markers)
            if panel_markers
            else (status.get("panel_markers") or expand_lab_markers(LAB_MARKERS))
        )
        lines = ["<b>Проверь анализы.</b>\nНам важно видеть не просто цифры, а дату, условия сдачи и динамику.\n"]
        if status["filled"]:
            lines.append("Заполнено:")
            for m in status["filled"]:
                if m in markers:
                    lines.append(f"  ✓ {LAB_MARKER_LABELS.get(m, m)}")
        missing = [m for m in status["missing"] if m in markers]
        if missing:
            lines.append("\nНе хватает:")
            for m in missing:
                lines.append(f"  ✗ {LAB_MARKER_LABELS.get(m, m)}")
        return "\n".join(lines)

    def _report_intro(self, user: User) -> str:
        info = get_phase_info(user)
        progress = format_progress(user)
        if not info:
            return "<b>Твой прогресс в программе.</b>\n"
        phase, current, total = info
        if phase == "training":
            return (
                f"<b>Твой прогресс — {progress}.</b>\n"
                "Сейчас этап <b>обучения</b>. Полный <b>90-дневный трекинг</b> "
                f"начнётся с {TRAINING_DAYS + 1}-го дня программы.\n"
                "Ниже — изменения от точки А до последнего check-in.\n"
            )
        return (
            f"<b>Твоя динамика — {progress}.</b>\n"
            "Этап <b>90-дневного трекинга</b>. Смотри изменения, а не ощущения.\n"
        )

    async def build_90_day_report(self, user: User) -> str:
        if not user.profile:
            return "Точка А не создана. Отчёт недоступен."

        profile = user.profile
        result = await self.session.execute(
            select(WeeklyCheckin)
            .where(WeeklyCheckin.user_id == user.id)
            .order_by(WeeklyCheckin.created_at)
        )
        checkins = list(result.scalars().all())
        lab_status = await self.get_lab_status(user)

        def metric_dynamics(key: str) -> str:
            start_val = (profile.state_matrix or {}).get(key)
            if not checkins:
                return f"{STATE_METRICS_LABELS.get(key, key)}: {start_val or '—'} → нет данных"
            end_val = getattr(checkins[-1], key, None)
            arrow = "→"
            if start_val and end_val:
                diff = end_val - start_val
                arrow = f"→ ({'+' if diff > 0 else ''}{diff})"
            return f"{CORE_METRICS_LABELS.get(key, key)}: {start_val or '—'} {arrow} {end_val or '—'}"

        lines = [
            self._report_intro(user),
            format_cohort_label(user.cohort_week_start),
            f"День программы: {get_program_day(user) or '—'}",
            f"Дата старта курса: {user.user_start_at.strftime('%d.%m.%Y') if user.user_start_at else '—'}",
            f"Точка А создана: {user.tracker_started_at.strftime('%d.%m.%Y') if user.tracker_started_at else '—'}",
            "",
            "<b>Динамика состояния</b> (точка А → сейчас):",
        ]
        for key in CORE_METRICS:
            lines.append(metric_dynamics(key))

        if profile.weight or checkins:
            start_w = profile.weight or "—"
            end_w = checkins[-1].weight if checkins and checkins[-1].weight else "—"
            lines.append(f"\nВес: {start_w} → {end_w}")
            start_waist = profile.waist or "—"
            end_waist = checkins[-1].waist if checkins and checkins[-1].waist else "—"
            lines.append(f"Талия: {start_waist} → {end_waist}")

        lines.append("\n<b>Анализы на старте:</b>")
        if lab_status["filled"]:
            for m in lab_status["filled"]:
                lines.append(f"  • {LAB_MARKER_LABELS.get(m, m)}")
        else:
            lines.append("  Нет загруженных анализов")

        if lab_status["missing"]:
            lines.append("\n<b>Не хватает:</b>")
            for m in lab_status["missing"][:5]:
                lines.append(f"  • {LAB_MARKER_LABELS.get(m, m)}")

        lines.append(f"\nНедельных check-in: {len({c.week_number for c in checkins})}")
        if profile.main_request:
            lines.append(f"\nСтартовый запрос: {html.escape(profile.main_request)}")

        return "\n".join(lines)

    def should_send_lab_reminder(self, user: User) -> str | None:
        program_day = get_program_day(user)
        if not program_day:
            return None
        if program_day == TRAINING_DAYS:
            return "week3"
        tracking_day = get_tracking_day(user)
        if not tracking_day:
            return None
        if tracking_day == 30:
            return "day30"
        if tracking_day == 60:
            return "day60"
        if tracking_day >= TRACKING_DAYS and user.tracking_90_days_finished_at is None:
            return "day90"
        return None

    async def needs_weekly_checkin(self, user: User) -> bool:
        if not user.point_a_created:
            return False
        week = self.get_week_number(user)
        if week <= 0:
            return False
        existing = await self.get_checkin_for_week(user, week)
        return existing is None
