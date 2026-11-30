from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, Text
from .database import Base


class Customer(Base):
    __tablename__ = "customers"
    id = Column(Integer, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    credit_limit = Column(Float, default=0)
    balance_owed = Column(Float, default=0)
    days_overdue = Column(Integer, default=0)
    on_time_rate = Column(Float, default=1.0)  # share of invoices paid on time, 0 to 1
    preferred_language = Column(String, default="ur")


class LedgerEntry(Base):
    __tablename__ = "ledger"
    id = Column(Integer, primary_key=True)
    customer = Column(String, nullable=False)
    amount = Column(Float, nullable=False)  # positive = sale on credit, negative = payment
    note = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)


class Policy(Base):
    __tablename__ = "policies"
    id = Column(Integer, primary_key=True)
    text_original = Column(Text)          # what the owner said
    rule_type = Column(String)            # e.g. max_days_overdue
    rule_value = Column(Float)            # e.g. 30
    active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Decision(Base):
    __tablename__ = "decisions"
    id = Column(Integer, primary_key=True)
    order_id = Column(Integer)
    customer = Column(String)
    action = Column(String)               # serve / partial / hold
    reason = Column(Text)
    policy_cited = Column(String)
    risk_amount = Column(Float, default=0)
    dry_run = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class CashPosition(Base):
    __tablename__ = "cash_position"
    id = Column(Integer, primary_key=True)
    cash_on_hand = Column(Float, default=0)
