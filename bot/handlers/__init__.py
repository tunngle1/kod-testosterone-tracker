from aiogram import Router

from . import admin_admins, admin_export, admin_import, admin_panel, lessons, start, tracking

router = Router()
router.include_router(admin_panel.router)
router.include_router(admin_admins.router)
router.include_router(admin_import.router)
router.include_router(admin_export.router)
router.include_router(start.router)
router.include_router(tracking.router)
router.include_router(lessons.router)
