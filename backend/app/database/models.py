from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from .database import Base

class Supplier(Base):
    __tablename__ = "suppliers"
    id = Column(Integer, primary_key=True)
    shop_id = Column(Integer, ForeignKey("shops.id"), nullable=True)
    name = Column(String, nullable=False)
    contact = Column(String)
    minimum_order_quantity = Column(Integer, default=1)

class Product(Base):
    __tablename__ = "products"
    id = Column(Integer, primary_key=True)
    shop_id = Column(Integer, ForeignKey("shops.id"), nullable=True)
    name = Column(String, nullable=False)
    sku = Column(String, unique=True)
    category = Column(String)
    unit = Column(String)
    price = Column(Float)
    cost_price = Column(Float)
    perishable = Column(Boolean, default=False)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"))
    supplier = relationship("Supplier")
    inventory = relationship("Inventory", uselist=False, back_populates="product")

class Inventory(Base):
    __tablename__ = "inventory"
    id = Column(Integer, primary_key=True)
    product_id = Column(Integer, ForeignKey("products.id"), unique=True)
    quantity = Column(Integer, default=0)
    reorder_level = Column(Integer, default=10)
    product = relationship("Product", back_populates="inventory")

class Order(Base):
    __tablename__ = "orders"
    id = Column(Integer, primary_key=True)
    shop_id = Column(Integer, ForeignKey("shops.id"), nullable=True)
    customer_name = Column(String)
    status = Column(String, default="pending")
    flag_reason = Column(Text)
    order_date = Column(DateTime, default=datetime.utcnow)
    total_amount = Column(Float, default=0)
    fulfilled_amount = Column(Float, nullable=True)
    source_image = Column(Text, nullable=True)
    source_filename = Column(String, nullable=True)
    source = Column(String, default="direct") # direct, whatsapp, voice_note, parchi
    notes = Column(Text, nullable=True)
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"
    id = Column(Integer, primary_key=True)
    order_id = Column(Integer, ForeignKey("orders.id"))
    product_id = Column(Integer, ForeignKey("products.id"))
    quantity = Column(Integer)
    fulfilled_quantity = Column(Integer, nullable=True)
    order = relationship("Order", back_populates="items")
    product = relationship("Product")

class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    id = Column(Integer, primary_key=True)
    shop_id = Column(Integer, ForeignKey("shops.id"), nullable=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"))
    status = Column(String, default="draft")
    created_at = Column(DateTime, default=datetime.utcnow)
    total_cost = Column(Float, default=0)
    items = relationship("PurchaseOrderItem", back_populates="purchase_order")

class PurchaseOrderItem(Base):
    __tablename__ = "purchase_order_items"
    id = Column(Integer, primary_key=True)
    purchase_order_id = Column(Integer, ForeignKey("purchase_orders.id"))
    product_id = Column(Integer, ForeignKey("products.id"))
    quantity = Column(Integer)
    unit_cost = Column(Float)
    purchase_order = relationship("PurchaseOrder", back_populates="items")
    product = relationship("Product")

class AgentAction(Base):
    __tablename__ = "agent_actions"
    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
    tool_name = Column(String)
    status = Column(String)
    description = Column(Text)
