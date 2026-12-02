import os
from alembic import context
from sqlalchemy import engine_from_config,pool
from mindmap.db import metadata
config=context.config
if os.getenv('DATABASE_URL'): config.set_main_option('sqlalchemy.url',os.environ['DATABASE_URL'].replace('%','%%'))
if context.is_offline_mode():
    context.configure(url=config.get_main_option('sqlalchemy.url'),target_metadata=metadata,literal_binds=True,dialect_opts={'paramstyle':'named'})
    with context.begin_transaction(): context.run_migrations()
else:
    engine=engine_from_config(config.get_section(config.config_ini_section),prefix='sqlalchemy.',poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection,target_metadata=metadata)
        with context.begin_transaction(): context.run_migrations()
