"""Alembic 迁移环境。数据库位置由 db/engine.py 决定。"""

from alembic import context

from db.engine import make_engine

with make_engine(create=True).connect() as connection:
    # 重建表要先删旧表，外键检查开着时会连带删掉引用它的数据。所以迁移期间关掉
    # （只能在事务开始前关），提交前再整体检查一遍。
    connection.connection.driver_connection.execute("PRAGMA foreign_keys = OFF")
    # 整个迁移放在一个事务里，中途失败时全部撤销。
    context.configure(connection=connection, target_metadata=None, transactional_ddl=True)
    with context.begin_transaction():
        context.run_migrations()
        broken = connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
        if broken:
            raise RuntimeError(f"迁移后有 {len(broken)} 处外键对不上，已撤销")
