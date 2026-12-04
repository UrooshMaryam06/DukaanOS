from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, Text, ForeignKey
from sqlalchemy.orm import relationship
from .database import Base


class Shop(Base):
    __tablename__ = "shops"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False, default="Ahmed General Store")
    shop_type = Column(String, default="Kiryana") # Kiryana, Wholesale, General Store
    city = Column(String, default="Islamabad")
    phone = Column(String, default="0300-1234567")
    address = Column(String, default="F-10 Markaz, Islamabad")
    currency = Column(String, default="PKR")
    default_credit_limit = Column(Float, default=20000.0)
    created_at = Column(DateTime, default=datetime.utcnow)
    users = relationship("User", back_populates="shop")


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    full_name = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=False)
    phone = Column(String, nullable=False)
    password_hash = Column(String, nullable=False)
    shop_id = Column(Integer, ForeignKey("shops.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    shop = relationship("Shop", back_populates="users")


class Customer(Base):
    __tablename__ = "customers"
    id = Column(Integer, primary_key=True)
    shop_id = Column(Integer, ForeignKey("shops.id"), nullable=True)
    name = Column(String, unique=True, nullable=False)
    phone = Column(String, default="0300-1234567")
    credit_limit = Column(Float, default=0)
    balance_owed = Column(Float, default=0)
    days_overdue = Column(Integer, default=0)
    on_time_rate = Column(Float, default=1.0)  # share of invoices paid on time, 0 to 1
    preferred_language = Column(String, default="ur")


class LedgerEntry(Base):
    __tablename__ = "ledger"
    id = Column(Integer, primary_key=True)
    shop_id = Column(Integer, ForeignKey("shops.id"), nullable=True)
    customer = Column(String, nullable=False)
    amount = Column(Float, nullable=False)  # positive = sale on credit, negative = payment
    note = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)


class Policy(Base):
    __tablename__ = "policies"
    id = Column(Integer, primary_key=True)
    shop_id = Column(Integer, ForeignKey("shops.id"), nullable=True)
    text_original = Column(Text)          # what the owner said
    rule_type = Column(String)            # max_days_overdue, max_balance, min_on_time, customer_hold
    rule_value = Column(Float, default=0) # numeric threshold e.g. 30 (days), 50000 (PKR), 0.70 (rate)
    target = Column(String, default="all")# "all" or specific customer name e.g. "Zubair Canteen"
    action = Column(String, default="hold")# "hold", "require_cash"
    active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Decision(Base):
    __tablename__ = "decisions"
    id = Column(Integer, primary_key=True)
    shop_id = Column(Integer, ForeignKey("shops.id"), nullable=True)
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
    shop_id = Column(Integer, ForeignKey("shops.id"), nullable=True)
    cash_on_hand = Column(Float, default=0)


class WhatsAppMessage(Base):
    __tablename__ = "whatsapp_messages"
    id = Column(Integer, primary_key=True)
    shop_id = Column(Integer, ForeignKey("shops.id"), nullable=True)
    customer_name = Column(String, nullable=False)
    phone = Column(String, default="0300-1234567")
    sender = Column(String, nullable=False) # "customer" or "dukaanos"
    message = Column(Text, nullable=False)
    message_type = Column(String, default="chat") # "order", "alert", "khata_reminder", "dispatch", "chat"
    created_at = Column(DateTime, default=datetime.utcnow)

