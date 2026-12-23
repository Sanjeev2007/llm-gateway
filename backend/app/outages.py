"""The outage switch: an admin marks a real company as down, or up again."""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.audit import add_audit_record
from app.dashboard_errors import bad_request, not_found, out_of_date
from app.errors import company_label
from app.models import Company


async def companies_down(session_factory: async_sessionmaker[AsyncSession]) -> dict[str, bool]:
    """Every company in the database, and whether it's marked down."""
    async with session_factory() as session:
        return dict((await session.execute(select(Company.name, Company.is_down))).all())


async def set_company_down(
    session_factory: async_sessionmaker[AsyncSession], name: str, down: bool, who: str, now: datetime
) -> None:
    """Mark a company down or up, with its audit record."""
    if name == "northwind":
        raise bad_request("Northwind AI can't be marked down: it has its own modes")
    new, old = ("down", "up") if down else ("up", "down")
    async with session_factory() as session, session.begin():
        # Locked, so that of two admins pressing at once, the second sees what the first did.
        company = await session.get(Company, name, with_for_update=True)
        if company is None:
            raise not_found("There is no such company")
        if company.is_down == down:
            raise out_of_date(f"{company_label(name)} is already {new}")
        company.is_down = down
        add_audit_record(
            session, who=who, what=f"company marked {new}", company=name, old_value=old, new_value=new, when=now
        )
