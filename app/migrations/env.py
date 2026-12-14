from logging.config import fileConfig
from alembic import context
from sqlalchemy import create_engine
from backend.models import Base

config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name, disable_existing_loggers=False)
target_metadata = Base.metadata


def run_migrations_online():
    url = config.get_main_option("sqlalchemy.url")
    engine = create_engine(url, connect_args={"timeout": 30})
    with engine.connect() as conn:
        context.configure(connection=conn, target_metadata=target_metadata, render_as_batch=True, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
