"""Точка входа бота-трекера «Код тестостерона»."""

import asyncio
import logging
import sys

from aiohttp import web

from bot import create_bot, create_dispatcher
from config import settings
from database import init_db
from scheduler import setup_scheduler
from webhook import create_webhook_app

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)


async def main() -> None:
    if not settings.bot_token:
        logger.error("BOT_TOKEN не задан. Скопируй .env.example → .env и заполни переменные.")
        sys.exit(1)

    await init_db()
    from database import async_session
    from services.admin_store import refresh_admin_cache

    async with async_session() as session:
        await refresh_admin_cache(session)
    logger.info("База данных инициализирована")

    bot = create_bot()
    dp = create_dispatcher()
    scheduler = setup_scheduler(bot)
    scheduler.start()
    logger.info("Планировщик запущен")

    webhook_app = create_webhook_app(bot, storage=dp.storage)
    runner = web.AppRunner(webhook_app)
    await runner.setup()
    site = web.TCPSite(runner, settings.webhook_host, settings.webhook_port)
    await site.start()
    logger.info(
        "Webhook-сервер: http://%s:%s/health",
        settings.webhook_host,
        settings.webhook_port,
    )
    if settings.webhook_public_url:
        logger.info("Публичный URL: %s/webhook/getcourse/questionnaire", settings.webhook_public_url.rstrip("/"))

    if settings.dev_mode:
        logger.info("Режим DEV: GetCourse mock включён")

    if not settings.webhook_secret:
        logger.warning("WEBHOOK_SECRET не задан — webhook без защиты!")

    logger.info("Бот запущен")
    try:
        await dp.start_polling(bot)
    finally:
        scheduler.shutdown(wait=False)
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
