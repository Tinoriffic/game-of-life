from sqlalchemy import Column, Date, ForeignKey, Index, Integer, JSON, String, text

from ..database import Base


class DeskItem(Base):
    __tablename__ = "desk_items"
    __table_args__ = (
        Index("uq_desk_water", "user_id", unique=True,
              postgresql_where=text("kind = 'water'"), sqlite_where=text("kind = 'water'")),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(12), nullable=False)
    name = Column(String(80), nullable=False)
    start_date = Column(Date)
    time = Column(String(5))
    weekdays = Column(JSON)
    goal = Column(Integer, nullable=False, default=1)
    progress_date = Column(Date)
    count = Column(Integer, nullable=False, default=0)
    revision = Column(Integer, nullable=False)
    __mapper_args__ = {"version_id_col": revision}
