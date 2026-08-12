from datetime import date, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    getcourse_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)

    user_start_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    lesson_1_completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    start_questionnaire_submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    tracker_started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    cohort_week_start: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    tracking_90_days_started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    tracking_90_days_finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    tracker_connected: Mapped[bool] = mapped_column(Boolean, default=False)
    point_a_created: Mapped[bool] = mapped_column(Boolean, default=False)
    labs_uploaded: Mapped[bool] = mapped_column(Boolean, default=False)

    current_lesson: Mapped[int] = mapped_column(Integer, default=0)
    weak_spot: Mapped[str | None] = mapped_column(String(64), nullable=True)
    analysis_chain_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    chat_question: Mapped[str | None] = mapped_column(Text, nullable=True)

    last_checkin_reminder_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_weekly_checkin_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    checkin_reminder_sent: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    profile: Mapped["StartProfile | None"] = relationship(back_populates="user", uselist=False)
    checkins: Mapped[list["WeeklyCheckin"]] = relationship(back_populates="user")
    lab_results: Mapped[list["LabResult"]] = relationship(back_populates="user")


class StartProfile(Base):
    __tablename__ = "start_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)

    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    city: Mapped[str | None] = mapped_column(String(255), nullable=True)
    height: Mapped[float | None] = mapped_column(Float, nullable=True)
    weight: Mapped[float | None] = mapped_column(Float, nullable=True)
    waist: Mapped[float | None] = mapped_column(Float, nullable=True)
    job: Mapped[str | None] = mapped_column(String(255), nullable=True)
    main_request: Mapped[str | None] = mapped_column(Text, nullable=True)
    goal_3_months: Mapped[str | None] = mapped_column(Text, nullable=True)
    has_trt: Mapped[str | None] = mapped_column(String(64), nullable=True)
    has_fresh_labs: Mapped[str | None] = mapped_column(String(64), nullable=True)
    weakest_area: Mapped[str | None] = mapped_column(Text, nullable=True)

    state_matrix: Mapped[dict] = mapped_column(JSON, default=dict)
    destruction_factors: Mapped[list] = mapped_column(JSON, default=list)
    raw_getcourse_data: Mapped[dict] = mapped_column(JSON, default=dict)

    synced_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="profile")


class WeeklyCheckin(Base):
    __tablename__ = "weekly_checkins"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    week_number: Mapped[int] = mapped_column(Integer)

    sleep: Mapped[int | None] = mapped_column(Integer, nullable=True)
    energy: Mapped[int | None] = mapped_column(Integer, nullable=True)
    libido: Mapped[int | None] = mapped_column(Integer, nullable=True)
    morning_erection: Mapped[int | None] = mapped_column(Integer, nullable=True)
    recovery: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stress: Mapped[int | None] = mapped_column(Integer, nullable=True)
    training: Mapped[int | None] = mapped_column(Integer, nullable=True)
    nutrition: Mapped[int | None] = mapped_column(Integer, nullable=True)
    alcohol: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    weight: Mapped[float | None] = mapped_column(Float, nullable=True)
    waist: Mapped[float | None] = mapped_column(Float, nullable=True)
    overall_wellbeing: Mapped[int | None] = mapped_column(Integer, nullable=True)

    improved: Mapped[str | None] = mapped_column(Text, nullable=True)
    worsened: Mapped[str | None] = mapped_column(Text, nullable=True)
    main_question: Mapped[str | None] = mapped_column(Text, nullable=True)
    factors: Mapped[list] = mapped_column(JSON, default=list)
    drops_detected: Mapped[list] = mapped_column(JSON, default=list)

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    user: Mapped["User"] = relationship(back_populates="checkins")


class LabResult(Base):
    __tablename__ = "lab_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)

    marker: Mapped[str] = mapped_column(String(64), index=True)
    value: Mapped[str | None] = mapped_column(String(64), nullable=True)
    units: Mapped[str | None] = mapped_column(String(32), nullable=True)
    test_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    laboratory: Mapped[str | None] = mapped_column(String(255), nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    source: Mapped[str] = mapped_column(String(32), default="manual")
    lab_batch: Mapped[str] = mapped_column(String(32), default="start")

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="lab_results")


class BotAdmin(Base):
    """Дополнительные админы, добавленные главным админом через бота."""

    __tablename__ = "bot_admins"

    telegram_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    added_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class QuestionnaireCache(Base):
    """Кэш анкеты из webhook GetCourse (до регистрации в Telegram)."""

    __tablename__ = "questionnaire_cache"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    getcourse_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    gc_user: Mapped[dict] = mapped_column(JSON, default=dict)
    is_complete: Mapped[bool] = mapped_column(Boolean, default=False)
    received_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )
