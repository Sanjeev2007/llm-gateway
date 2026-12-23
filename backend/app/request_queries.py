"""What the Requests pages read: each saved request with its app and its parts added up."""
from sqlalchemy import Select, case, cast, func, select, true
from sqlalchemy.dialects.postgresql import JSONB, aggregate_order_by, array_agg

from app.models import App, Key, Part, Request


def request_rows() -> Select:
    """One row per request: its app (none for a made-up key), its parts added up and the model it asked for."""
    parts = (
        select(
            func.sum(Part.tokens_in).label("tokens_in"),
            func.sum(Part.tokens_out).label("tokens_out"),
            func.sum(Part.real_cost).label("real_cost"),
            func.sum(Part.demo_cost).label("demo_cost"),
            # The company tried last: the one that answered, or the one being waited for.
            array_agg(aggregate_order_by(Part.company, Part.id.desc()))[1].label("company"),
        )
        .where(Part.request_id == Request.request_id)
        .lateral()
    )
    # The model the app asked for is only in the saved prompt. It's read only for a request that reached a company,
    # whose prompt the gateway could read. A refused one may be any text, and PostgreSQL stops with an error on text
    # nested deeply enough. Python also takes some JSON that PostgreSQL doesn't (NaN, \u0000): no model then.
    asked_model = case(
        (parts.c.company.is_(None), None),
        (func.pg_input_is_valid(Request.prompt, "jsonb"), cast(Request.prompt, JSONB)["model"].astext),
    )
    return (
        select(
            Request.request_id,
            Request.status,
            Request.reason,
            Request.sent_at,
            Request.received_at,
            App.id.label("app_id"),
            App.name.label("app_name"),
            App.deleted.label("app_deleted"),
            *parts.c,
            asked_model.label("asked_model"),
        )
        .outerjoin(Key, Key.id == Request.key_id)
        .outerjoin(App, App.id == Key.app_id)
        .join(parts, true())  # always one row, of empty values when there's no part
    )
