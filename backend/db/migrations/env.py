"""Alembic 迁移环境。数据库位置由 db/engine.py 决定。"""

from alembic import context

from db.engine import make_engine

with make_engine(create=True).connect() as connection:
    # 整个迁移放在一个事务里，中途失败时全部撤销。
    context.configure(connection=connection, target_metadata=None, transactional_ddl=True)
    with context.begin_transaction():
        context.run_migrations()
