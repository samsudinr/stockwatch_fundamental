import os
from datetime import datetime
from sqlalchemy import create_engine, Column, String, JSON, DateTime, Integer, Text, Date, Boolean

from sqlalchemy.orm import declarative_base, sessionmaker

engine = create_engine(os.getenv("DATABASE_URL", "sqlite:///./stock.db"), pool_pre_ping=True)
Session = sessionmaker(engine)
Base = declarative_base()

class Fundamental(Base):
    __tablename__ = "fundamentals"
    ticker = Column(String, primary_key=True)
    auto = Column(JSON, default=dict)      # dari yfinance
    manual = Column(JSON, default=dict)    # override manual/CSV (prioritas lebih tinggi)
    updated_at = Column(DateTime, default=datetime.utcnow)

class Snapshot(Base):
    __tablename__ = "snapshots"
    ticker = Column(String, primary_key=True)
    data = Column(JSON)
    updated_at = Column(DateTime, default=datetime.utcnow)

class Insight(Base):
    __tablename__ = "insights"
    ticker = Column(String, primary_key=True)
    data = Column(JSON, default=dict)      # hasil otomatis: owners, actions, news
    manual = Column(JSON, default=dict)    # koreksi manual (prioritas lebih tinggi)
    updated_at = Column(DateTime, default=datetime.utcnow)

class Digest(Base):
    __tablename__ = "digests"
    id = Column(Integer, primary_key=True, autoincrement=True)
    market = Column(String, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    data = Column(JSON)
    text = Column(Text)

class Event(Base):
    __tablename__ = "events"
    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(Date, index=True)
    end_date = Column(Date, nullable=True)
    type = Column(String, index=True)
    title = Column(String)
    markets = Column(String, default="ID,US")   # pasar yang relevan, dipisah koma
    scope = Column(String, default="market")    # "market" atau ticker
    confirmed = Column(Boolean, default=True)
    source = Column(String, nullable=True)
    url = Column(String, nullable=True)
    note = Column(Text, nullable=True)
    impact = Column(String, nullable=True)
    origin = Column(String, default="yaml")     # yaml | rule | auto

def init():
    Base.metadata.create_all(engine)
