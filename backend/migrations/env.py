"""Runs migrations against the same database the app uses."""

from alembic import context

from app import models  # noqa: F401  (importing it registers the tables)
from app.db import Base, engine


def render_item(kind, item, _autogen_context):
    # Write our custom time column as a plain one, so old migrations keep
    # working even if the app code changes.
    if kind == "type" and type(item).__name__ == "UTCDateTime":
        return "sa.DateTime(timezone=True)"
    return False


with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, render_item=render_item)
    with context.begin_transaction():
        context.run_migrations()
