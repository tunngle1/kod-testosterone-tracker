from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from config import settings

engine = create_async_engine(settings.database_url, echo=False)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with async_session() as session:
        yield session


async def init_db() -> None:
    from models import Base

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_migrate_columns)


def _migrate_columns(conn) -> None:
    from sqlalchemy import inspect, text

    inspector = inspect(conn)
    if "users" in inspector.get_table_names():
        user_cols = {c["name"] for c in inspector.get_columns("users")}
        if "cohort_week_start" not in user_cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN cohort_week_start DATE"))
    if "lab_results" in inspector.get_table_names():
        lab_cols = {c["name"] for c in inspector.get_columns("lab_results")}
        if "lab_batch" not in lab_cols:
            conn.execute(text("ALTER TABLE lab_results ADD COLUMN lab_batch VARCHAR(32) DEFAULT 'start'"))
    if "weekly_checkins" in inspector.get_table_names():
        checkin_cols = {c["name"] for c in inspector.get_columns("weekly_checkins")}
        if "updated_at" not in checkin_cols:
            conn.execute(text("ALTER TABLE weekly_checkins ADD COLUMN updated_at DATETIME"))
        indexes = {idx["name"] for idx in inspector.get_indexes("weekly_checkins")}
        if "ix_weekly_checkins_user_week" not in indexes:
            conn.execute(
                text(
                    "DELETE FROM weekly_checkins WHERE id NOT IN ("
                    "SELECT MAX(id) FROM weekly_checkins GROUP BY user_id, week_number"
                    ")"
                )
            )
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS ix_weekly_checkins_user_week "
                    "ON weekly_checkins (user_id, week_number)"
                )
            )
