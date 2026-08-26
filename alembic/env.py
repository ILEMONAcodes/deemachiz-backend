import os
from logging.config import fileConfig

from sqlalchemy import engine_from_config
from sqlalchemy import pool
from sqlmodel import SQLModel

from alembic import context
from app.models.user import User
from app.models.order import Order
from app.models.product import Product
from app.models.cart import CartItem

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Override alembic.ini's hardcoded sqlalchemy.url with DATABASE_URL from the
# environment, if it's set. This lets `DATABASE_URL=... alembic upgrade head`
# actually target a different database, instead of silently always using
# whatever's hardcoded in alembic.ini.
db_url_override = os.getenv("DATABASE_URL")
if db_url_override:
    # configparser (which backs Alembic's Config) treats % as the start of
    # interpolation syntax (e.g. %(name)s). A percent-encoded password
    # (e.g. containing %23 for '#') breaks config.set_main_option() unless
    # we escape literal % characters as %% first.
    escaped_url = db_url_override.replace("%", "%%")
    config.set_main_option("sqlalchemy.url", escaped_url)

target_metadata = SQLModel.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection, target_metadata=target_metadata
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()