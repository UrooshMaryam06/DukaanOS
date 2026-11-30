from .database import SessionLocal, Base, engine
from .models import Supplier, Product, Inventory, Order, OrderItem

SUPPLIERS = {
    "frozen": ("Bismillah Frozen Foods", "0300-1111111", 20),
    "snacks": ("Karachi Snack Distributors", "0300-2222222", 24),
    "drinks": ("Al-Madina Beverages", "0300-3333333", 12),
    "basics": ("Sufi Oil and General Traders", "0300-4444444", 6),
}

# name, sku, category, unit, price, cost, perishable, supplier, stock, reorder_level
PRODUCTS = [
    ("Frozen Samosa Pack (24 pcs)", "FRZ-SAM-24", "Frozen", "pack of 24", 800, 650, True, "frozen", 4, 10),
    ("Chicken Spring Rolls (20 pcs)", "FRZ-SPR-20", "Frozen", "pack of 20", 900, 700, True, "frozen", 15, 8),
    ("Chicken Nuggets 1kg", "FRZ-NUG-1K", "Frozen", "1 kg", 1100, 900, True, "frozen", 12, 8),
    ("Seekh Kabab (12 pcs)", "FRZ-KAB-12", "Frozen", "pack of 12", 950, 780, True, "frozen", 9, 8),
    ("French Fries 2.5kg", "FRZ-FRY-25", "Frozen", "2.5 kg", 1200, 980, True, "frozen", 14, 6),
    ("Masala Chips", "SNK-CHP-12", "Snacks", "pack of 12", 600, 480, False, "snacks", 30, 12),
    ("Nimko Mix 400g", "SNK-NIM-400", "Snacks", "400 g", 250, 190, False, "snacks", 25, 10),
    ("Chana Chaat Mix 350g", "SNK-CHA-350", "Snacks", "350 g", 220, 170, False, "snacks", 18, 10),
    ("Cream Biscuits", "BIS-CRM-12", "Biscuits", "pack of 12", 360, 290, False, "snacks", 22, 10),
    ("Chocolate Wafers", "BIS-WAF-24", "Biscuits", "box of 24", 480, 380, False, "snacks", 16, 8),
    ("Cola 1.5L", "DRK-COL-6", "Drinks", "pack of 6", 780, 650, False, "drinks", 20, 10),
    ("Juice Boxes 200ml", "DRK-JUI-24", "Drinks", "pack of 24", 960, 800, False, "drinks", 10, 8),
    ("Mineral Water 500ml", "DRK-WAT-12", "Drinks", "pack of 12", 420, 330, False, "drinks", 40, 15),
    ("Cooking Oil 5L", "BAS-OIL-5L", "Basics", "5 L", 3200, 2900, False, "basics", 8, 6),
    ("Tea 430g", "BAS-TEA-430", "Basics", "430 g", 1100, 950, False, "basics", 16, 8),
    ("Sugar 1kg", "BAS-SUG-1K", "Basics", "1 kg", 190, 165, False, "basics", 35, 15),
]

# customer, [(sku, qty), ...]
ORDERS = [
    ("Ali Traders", [("FRZ-SAM-24", 3), ("SNK-CHP-12", 2)]),
    ("Zubair Canteen", [("FRZ-SAM-24", 4), ("DRK-COL-6", 3)]),
    ("Fatima Bakery", [("FRZ-SAM-24", 2), ("BIS-CRM-12", 2)]),
    ("Hira Cafe", [("FRZ-SAM-24", 2), ("FRZ-FRY-25", 1)]),
    ("Bilal General Store", [("BAS-OIL-5L", 2), ("BAS-TEA-430", 3)]),
    ("Noor Mart", [("DRK-WAT-12", 5), ("SNK-NIM-400", 4)]),
]

def seed():
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        if db.query(Supplier).count():
            print("Already seeded")
            return
        sups = {}
        for key, (name, contact, moq) in SUPPLIERS.items():
            s = Supplier(name=name, contact=contact, minimum_order_quantity=moq)
            db.add(s)
            sups[key] = s
        db.flush()
        prods = {}
        for name, sku, cat, unit, price, cost, per, sup, stock, reorder in PRODUCTS:
            p = Product(name=name, sku=sku, category=cat, unit=unit, price=price,
                        cost_price=cost, perishable=per, supplier_id=sups[sup].id)
            db.add(p)
            db.flush()
            db.add(Inventory(product_id=p.id, quantity=stock, reorder_level=reorder))
            prods[sku] = p
        for customer, items in ORDERS:
            o = Order(customer_name=customer, status="pending", total_amount=0)
            db.add(o)
            db.flush()
            total = 0
            for sku, qty in items:
                db.add(OrderItem(order_id=o.id, product_id=prods[sku].id, quantity=qty))
                total += prods[sku].price * qty
            o.total_amount = total
        db.commit()
        print("Seeded:", len(SUPPLIERS), "suppliers,", len(PRODUCTS), "products,", len(ORDERS), "orders")
    finally:
        db.close()

if __name__ == "__main__":
    seed()
