"""Team-based bot access. Demo users can read every bot, and DemoReadOnlyMiddleware blocks their writes."""

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.database import AdminUser, BotConfig


def team_root_id(admin: AdminUser) -> str:
    """Root admins have no team_owner_id, so their own id is the team id."""
    return admin.team_owner_id or admin.id


def can_access_bot(bot: BotConfig, admin: AdminUser) -> bool:
    if admin.role == "demo":
        return True
    return bot.owner_id == team_root_id(admin)


def get_owned_bot(bot_id: str, db: Session, admin: AdminUser) -> BotConfig:
    bot = db.query(BotConfig).filter(BotConfig.bot_id == bot_id).first()
    # 404 rather than 403, so other teams can't tell the bot exists
    if not bot or not can_access_bot(bot, admin):
        raise HTTPException(status_code=404, detail="Bot not found")
    return bot


def ensure_bot_accessible(bot_id: str, db: Session, admin: AdminUser) -> None:
    """Cheaper than get_owned_bot when the caller only needs the access check."""
    if admin.role == "demo":
        return
    owned = (
        db.query(BotConfig.bot_id)
        .filter(BotConfig.bot_id == bot_id, BotConfig.owner_id == team_root_id(admin))
        .first()
    )
    if not owned:
        raise HTTPException(status_code=404, detail="Bot not found")


def owned_bot_ids(db: Session, admin: AdminUser) -> list[str] | None:
    """Returns None when the admin may see every bot (demo role)."""
    if admin.role == "demo":
        return None
    return [
        b[0]
        for b in db.query(BotConfig.bot_id).filter(BotConfig.owner_id == team_root_id(admin)).all()
    ]
