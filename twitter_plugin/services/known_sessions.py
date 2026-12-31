"""Read the session sources recorded by AstrBot's session selector."""

from typing import Any


async def recorded_groups(context: Any, platform_id: str) -> list[dict]:
    """Return known group UMOs for one platform, including their display names."""
    from sqlmodel import col, func, select
    from astrbot.core.db.po import ConversationV3, UmoAlias, UmoSender

    db = context.get_db()
    sources = (
        select(col(ConversationV3.umo).label("umo"))
        .union_all(select(UmoSender.umo), select(UmoAlias.umo))
        .subquery()
    )
    prefix = f"{platform_id}:GroupMessage:"
    async with db.get_db() as session:
        result = await session.execute(
            select(sources.c.umo).where(sources.c.umo.startswith(prefix, autoescape=True)).distinct()
        )
        umos = [str(row[0]) for row in result.fetchall()]
    aliases = {alias.umo: alias for alias in await db.get_umo_aliases(umos)} if umos else {}
    groups = []
    for umo in umos:
        group_id = umo[len(prefix):]
        if not group_id:
            continue
        alias = aliases.get(umo)
        name = (getattr(alias, "user_alias", None) or getattr(alias, "auto_name", None)
                or f"群聊 {group_id}")
        groups.append({"group_id": group_id, "group_name": str(name)})
    return groups
