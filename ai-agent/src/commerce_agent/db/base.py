"""SQLAlchemy 声明式基类，供后续迁移的 autogenerate 使用。"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
