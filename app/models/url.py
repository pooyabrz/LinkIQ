from sqlalchemy import Column, Integer, String, DateTime, Boolean, func
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.schema import Index

Base = declarative_base()

class URL(Base):
    __tablename__ = "urls"

    id = Column(Integer, primary_key=True, index=True)
    original_url = Column(String, nullable=False)
    short_code = Column(String(10), nullable=False, unique=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    is_expired = Column(Boolean, default=False, index=True)

    __table_args__ = (Index('ix_short_code', 'short_code', unique=True),
                      Index('ix_is_expired', 'is_expired'))