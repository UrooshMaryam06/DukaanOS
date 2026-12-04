import hashlib
from datetime import datetime, timedelta
from .database import SessionLocal, Base, engine
from .models import Supplier, Product, Inventory, Order, OrderItem, PurchaseOrder, PurchaseOrderItem, AgentAction
from .models_v2 import Shop, User, Customer, CashPosition, Policy, Decision, WhatsAppMessage, LedgerEntry

SUPPLIERS = {
    "basics": ("Sufi Oil and General Traders", "0300-4444444", 6),
    "metro": ("Metro Wholesale Pakistan", "0300-7777777", 12),
    "frozen": ("Bismillah Frozen Foods", "0300-1111111", 15),
    "snacks": ("Karachi Snack Distributors", "0300-2222222", 20),
    "drinks": ("Al-Madina Beverages", "0300-3333333", 12),
}

# (name, sku, category, unit, retail_price, cost_price, perishable, supplier_key, stock_quantity, reorder_level)
PRODUCTS = [
    ("Cooking Oil 5L (Dalda / Sufi)", "BAS-OIL-5L", "Basics", "5 L tin", 3200, 2900, False, "basics", 6, 10),    # Critically low (6 left)
    ("Sugar 1kg", "BAS-SUG-1K", "Basics", "1 kg pack", 190, 165, False, "basics", 48, 15),                       # Healthy (48 left)
    ("Tapal Danedar Tea 430g", "BAS-TEA-430", "Basics", "430 g box", 1100, 950, False, "basics", 11, 10),        # Nearing low (11 left)
    ("Surf Excel Detergent 1kg", "BAS-SRF-1K", "Basics", "1 kg pack", 720, 610, False, "metro", 24, 12),         # Healthy (24 left)
    ("Shan Biryani Masala", "SNK-SHN-MAS", "Spices", "pack of 12", 850, 720, False, "metro", 28, 10),            # Healthy (28 left)
    ("Frozen Samosa Pack (24 pcs)", "FRZ-SAM-24", "Frozen", "pack of 24", 790, 650, True, "frozen", 8, 10),      # Low stock (8 left)
    ("Chicken Nuggets 1kg", "FRZ-NUG-1K", "Frozen", "1 kg pack", 1150, 920, True, "frozen", 14, 8),              # Healthy (14 left)
    ("French Fries 2.5kg", "FRZ-FRY-25", "Frozen", "2.5 kg bag", 1250, 980, True, "frozen", 12, 6),              # Healthy (12 left)
    ("Masala Chips (Box)", "SNK-CHP-12", "Snacks", "pack of 12", 580, 480, False, "snacks", 32, 12),             # Healthy (32 left)
    ("Nimko Mix 400g", "SNK-NIM-400", "Snacks", "400 g pack", 240, 190, False, "snacks", 22, 10),               # Healthy (22 left)
    ("Cola 1.5L Pack", "DRK-COL-6", "Drinks", "pack of 6", 780, 650, False, "drinks", 18, 10),                  # Healthy (18 left)
    ("Mineral Water 500ml", "DRK-WAT-12", "Drinks", "pack of 12", 420, 330, False, "drinks", 35, 15),             # Healthy (35 left)
]

# (name, phone, credit_limit, balance_owed, days_overdue, on_time_rate)
CUSTOMERS = [
    ("Zubair Canteen", "0321-9988776", 20000, 35500, 45, 0.40),       # High Risk: 45d overdue, limit exceeded
    ("Ali Traders", "0301-4455667", 80000, 12450, 0, 0.95),           # Prime customer, excellent credit history
    ("Fatima Bakery", "0333-1122334", 40000, 4320, 0, 0.98),          # Reliable cash/low-credit customer
    ("Bilal General Store", "0300-8877665", 100000, 18500, 4, 0.92),  # Regular wholesale client (Healthy, high limit)
    ("Hira Cafe", "0312-5544332", 30000, 8650, 18, 0.75),             # Overdue watch
    ("Noor Mart", "0345-2233445", 50000, 14200, 0, 0.92),             # Healthy retail client
    ("Tariq Snacks", "0322-7711223", 25000, 1850, 0, 0.96),           # Small reliable client
]

# Orders seeded for realistic store activity:
# Orders 1-5 are pending (supporting 4 clear outcomes: Hold overdue, Approve wholesale, Partial stock shortage, Approve safe retail)
# Orders 6-7 are completed earlier today (populating Today's Sales realistically from the start)
ORDERS = [
    # 1. Zubair Canteen: High Risk overdue -> AI Recommends HOLD
    ("Zubair Canteen", [("BAS-OIL-5L", 3), ("FRZ-SAM-24", 5)], "whatsapp", "pending"),
    # 2. Bilal General Store: Large wholesale order -> AI Recommends APPROVE
    ("Bilal General Store", [("BAS-OIL-5L", 3), ("BAS-TEA-430", 4), ("BAS-SRF-1K", 3), ("FRZ-FRY-25", 2)], "direct", "pending"),
    # 3. Hira Cafe: Scarce stock (Oil shortage after Bilal) -> AI Recommends PARTIAL
    ("Hira Cafe", [("BAS-OIL-5L", 4), ("FRZ-SAM-24", 4)], "parchi", "pending"),
    # 4. Noor Mart: Safe retail order -> AI Recommends APPROVE
    ("Noor Mart", [("DRK-WAT-12", 6), ("SNK-NIM-400", 5), ("SNK-CHP-12", 4)], "whatsapp", "pending"),
    # 5. Tariq Snacks: Small cash order -> AI Recommends APPROVE
    ("Tariq Snacks", [("SNK-CHP-12", 2), ("SNK-SHN-MAS", 3)], "voice_note", "pending"),
    # 6. Fatima Bakery: Completed earlier today -> Dispatched
    ("Fatima Bakery", [("BAS-SUG-1K", 10), ("BAS-TEA-430", 2), ("SNK-NIM-400", 1)], "voice_note", "approved"),
    # 7. Ali Traders: Completed earlier today -> Dispatched
    ("Ali Traders", [("BAS-SRF-1K", 4), ("DRK-WAT-12", 3), ("SNK-SHN-MAS", 2), ("SNK-CHP-12", 3)], "whatsapp", "approved"),
]

SAMPLE_WHATSAPP = [
    ("Zubair Canteen", "0321-9988776", "customer", "Salam bhai! 3 oil ke can aur 5 samosa pack bhej dein urgent.", "order"),
    ("Bilal General Store", "0300-8877665", "customer", "Bhai wholesale order note karein: 3 Dalda Oil, 4 Tapal tea, 3 Surf Excel aur 2 french fries.", "order"),
    ("Fatima Bakery", "0333-1122334", "customer", "Assalam o alaikum, 10 packet cheeni aur 2 dabba Tapal chai shaam tak bhijwa dein.", "order"),
    ("Ali Traders", "0301-4455667", "customer", "Bhai pichla Rs. 15,000 transfer kar diya hai, 4 surf excel aur 3 masala chips bhej dein.", "order"),
]

def seed(force_refresh=False):
    if force_refresh:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        # 1. Shop Setup
        shop = db.query(Shop).filter_by(name="Ahmed General Store").first()
        if not shop:
            shop = Shop(
                name="Ahmed General Store",
                shop_type="Kiryana & Wholesale",
                city="Islamabad",
                phone="0300-5551234",
                address="Shop #14, F-10 Markaz, Islamabad",
                currency="PKR",
                default_credit_limit=25000.0,
            )
            db.add(shop)
            db.flush()
        else:
            shop.city = "Islamabad"
            shop.address = "Shop #14, F-10 Markaz, Islamabad"
            shop.shop_type = "Kiryana & Wholesale"

        # 2. Demo User Setup
        demo_pwd_hash = hashlib.sha256("demo123".encode("utf-8")).hexdigest()
        user = db.query(User).filter_by(email="ahmed@dukaanos.pk").first()
        if not user:
            user = User(
                email="ahmed@dukaanos.pk",
                phone="0300-5551234",
                password_hash=demo_pwd_hash,
                full_name="Ahmed Khan",
                shop_id=shop.id
            )
            db.add(user)
            db.flush()
        else:
            user.shop_id = shop.id
            user.password_hash = demo_pwd_hash

        # 3. Suppliers
        sups = {}
        for key, (name, contact, moq) in SUPPLIERS.items():
            s = db.query(Supplier).filter_by(name=name).first()
            if not s:
                s = Supplier(name=name, contact=contact, minimum_order_quantity=moq, shop_id=shop.id)
                db.add(s)
                db.flush()
            else:
                s.shop_id = shop.id
                s.contact = contact
                s.minimum_order_quantity = moq
            sups[key] = s

        # 4. Products & Inventory
        prods = {}
        for name, sku, cat, unit, price, cost, per, sup, stock, reorder in PRODUCTS:
            p = db.query(Product).filter_by(sku=sku).first()
            if not p:
                p = Product(name=name, sku=sku, category=cat, unit=unit, price=price,
                            cost_price=cost, perishable=per, supplier_id=sups[sup].id, shop_id=shop.id)
                db.add(p)
                db.flush()
                db.add(Inventory(product_id=p.id, quantity=stock, reorder_level=reorder))
            else:
                p.name = name
                p.price = price
                p.cost_price = cost
                p.supplier_id = sups[sup].id
                p.shop_id = shop.id
                if p.inventory:
                    p.inventory.quantity = stock
                    p.inventory.reorder_level = reorder
                else:
                    db.add(Inventory(product_id=p.id, quantity=stock, reorder_level=reorder))
            prods[sku] = p

        # 5. Orders (if force refresh or empty)
        if db.query(Order).count() == 0 or force_refresh:
            base_time = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)
            for idx, order_data in enumerate(ORDERS):
                customer, items, src, status = order_data
                o_time = base_time + timedelta(minutes=idx * 25)
                o = Order(customer_name=customer, status=status, total_amount=0, source=src, shop_id=shop.id, order_date=o_time)
                db.add(o)
                db.flush()
                total = 0
                for sku, qty in items:
                    if sku in prods:
                        db.add(OrderItem(order_id=o.id, product_id=prods[sku].id, quantity=qty))
                        total += prods[sku].price * qty
                o.total_amount = total

        # 6. Customers & Khata Balances
        for name, phone, lim, owes, late, ontime in CUSTOMERS:
            cu = db.query(Customer).filter_by(name=name).first()
            if not cu:
                cu = Customer(name=name, phone=phone, credit_limit=lim, balance_owed=owes,
                              days_overdue=late, on_time_rate=ontime, shop_id=shop.id)
                db.add(cu)
            else:
                cu.phone = phone
                cu.credit_limit = lim
                cu.balance_owed = owes
                cu.days_overdue = late
                cu.on_time_rate = ontime
                cu.shop_id = shop.id

        # 7. Cash Position (Rs. 84,650 for realistic merchant liquidity)
        cp = db.query(CashPosition).first()
        if not cp:
            db.add(CashPosition(cash_on_hand=84650.0, shop_id=shop.id))
        else:
            cp.cash_on_hand = 84650.0
            cp.shop_id = shop.id

        # 8. Purchase Orders (Restock Intelligence Drafts)
        if db.query(PurchaseOrder).count() == 0 or force_refresh:
            # PO 1: Sufi Oil and General Traders (for Cooking Oil critical low stock)
            po1 = PurchaseOrder(
                supplier_id=sups["basics"].id,
                status="draft",
                total_cost=43500.0,
                shop_id=shop.id
            )
            db.add(po1)
            db.flush()
            oil_prod = prods["BAS-OIL-5L"]
            db.add(PurchaseOrderItem(
                purchase_order_id=po1.id,
                product_id=oil_prod.id,
                quantity=15,
                unit_cost=oil_prod.cost_price
            ))

            # PO 2: Bismillah Frozen Foods (for Frozen Samosa low stock)
            po2 = PurchaseOrder(
                supplier_id=sups["frozen"].id,
                status="draft",
                total_cost=13000.0,
                shop_id=shop.id
            )
            db.add(po2)
            db.flush()
            samosa_prod = prods["FRZ-SAM-24"]
            db.add(PurchaseOrderItem(
                purchase_order_id=po2.id,
                product_id=samosa_prod.id,
                quantity=20,
                unit_cost=samosa_prod.cost_price
            ))

        # 9. Customer Payments & Ledger History
        if db.query(LedgerEntry).count() == 0 or force_refresh:
            db.add(LedgerEntry(customer="Ali Traders", amount=-15000.0, note="Bank transfer payment received against Khata", shop_id=shop.id))
            db.add(LedgerEntry(customer="Bilal General Store", amount=-20000.0, note="Cash payment received at shop counter", shop_id=shop.id))
            db.add(LedgerEntry(customer="Fatima Bakery", amount=-5000.0, note="Cash repayment for previous balance", shop_id=shop.id))
            db.add(LedgerEntry(customer="Fatima Bakery", amount=4340.0, note="Order #6 dispatched (10x Sugar, 2x Tea, 1x Nimko)", shop_id=shop.id))
            db.add(LedgerEntry(customer="Ali Traders", amount=7580.0, note="Order #7 dispatched (4x Surf, 3x Water, 2x Masala, 3x Chips)", shop_id=shop.id))

        # 10. WhatsApp Messages
        if db.query(WhatsAppMessage).count() == 0 or force_refresh:
            for cname, ph, snd, msg, mtype in SAMPLE_WHATSAPP:
                db.add(WhatsAppMessage(customer_name=cname, phone=ph, sender=snd, message=msg, message_type=mtype, shop_id=shop.id))

        # 11. Smart Khata Default Policies
        if db.query(Policy).count() == 0 or force_refresh:
            db.add(Policy(
                text_original="Agar kisi customer ka udhaar 30 din se zyada ho to order hold kar do",
                rule_type="max_days_overdue",
                rule_value=30.0,
                target="all",
                action="hold",
                active=True,
                shop_id=shop.id
            ))
            db.add(Policy(
                text_original="Kisi customer ka total udhaar 25,000 se zyada ho to naya order hold karo",
                rule_type="max_balance",
                rule_value=25000.0,
                target="all",
                action="hold",
                active=True,
                shop_id=shop.id
            ))

        # 12. Recent Agent Actions Log
        if db.query(AgentAction).count() == 0 or force_refresh:
            db.add(AgentAction(tool_name="restock_intelligence", status="warning", description="Critical low stock on Cooking Oil 5L (6 left). Draft PO #1 generated for Sufi Oil (Rs. 43,500)."))
            db.add(AgentAction(tool_name="restock_intelligence", status="warning", description="Low stock on Frozen Samosa (8 left). Draft PO #2 generated for Bismillah Foods (Rs. 13,000)."))
            db.add(AgentAction(tool_name="triage_orders", status="success", description="Triaged 5 pending orders: 3 safe, 1 partial stock shortage, 1 held (Rs. 13,550 risk avoided)."))
            db.add(AgentAction(tool_name="approve_order", status="success", description="Order #7 for Ali Traders approved & dispatched (Rs. 7,580)."))
            db.add(AgentAction(tool_name="approve_order", status="success", description="Order #6 for Fatima Bakery approved & dispatched (Rs. 4,340)."))
            db.add(AgentAction(tool_name="record_payment", status="success", description="Recorded payment of Rs. 15,000 for Ali Traders. Khata updated."))

        db.commit()
        print(f"Database seeded successfully for shop: {shop.name} (User: {user.full_name})")
    finally:
        db.close()

if __name__ == "__main__":
    seed(force_refresh=True)
