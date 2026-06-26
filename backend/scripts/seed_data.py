#!/usr/bin/env python3
"""Initialize and seed two sample SQLite databases for the SQL Agent.

  * small.db  - a coherent 10-table e-commerce schema (exercises full-schema mode)
  * large.db  - a 100-table enterprise ERP-style schema (exercises Schema RAG)

Both are populated with deterministic dummy data (fixed RNG seed) so results are
reproducible. Uses only the Python standard library.

Usage:
    python scripts/seed_data.py                 # writes to $DATA_DIR (default ./data)
    python scripts/seed_data.py --data-dir /tmp/db
    python scripts/seed_data.py --force         # overwrite existing db files

In Docker:
    docker compose run --rm backend python scripts/seed_data.py
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import random
import sqlite3

RNG = random.Random(42)

# --------------------------------------------------------------------------- #
# Shared dummy-data vocabularies
# --------------------------------------------------------------------------- #
FIRST_NAMES = [
    "Ava", "Liam", "Noah", "Emma", "Olivia", "Ethan", "Mia", "Lucas", "Sophia",
    "Mason", "Isabella", "Logan", "Amelia", "James", "Harper", "Benjamin",
    "Evelyn", "Henry", "Aria", "Jack", "Layla", "Daniel", "Chloe", "Owen",
]
LAST_NAMES = [
    "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller",
    "Davis", "Rodriguez", "Martinez", "Hernandez", "Lopez", "Wilson", "Lee",
    "Patel", "Nguyen", "Kim", "Khan", "Singh", "Ali", "Chen", "Gupta",
]
CITIES = [
    ("New York", "USA"), ("London", "UK"), ("Toronto", "Canada"),
    ("Berlin", "Germany"), ("Paris", "France"), ("Sydney", "Australia"),
    ("Mumbai", "India"), ("Tokyo", "Japan"), ("Dubai", "UAE"),
    ("Singapore", "Singapore"), ("Lahore", "Pakistan"), ("Madrid", "Spain"),
]
COMPANIES = [
    "Globex", "Initech", "Umbrella", "Soylent", "Acme", "Hooli", "Vandelay",
    "Stark", "Wayne", "Wonka", "Cyberdyne", "Tyrell", "Aperture", "Massive",
]
ADJ = ["Pro", "Max", "Ultra", "Mini", "Smart", "Eco", "Prime", "Lite", "Plus", "Neo"]
NOUN = ["Widget", "Gadget", "Gizmo", "Device", "Module", "Kit", "Tool", "Panel",
        "Sensor", "Adapter", "Charger", "Speaker", "Monitor", "Drive", "Cable"]
ORDER_STATUS = ["pending", "paid", "shipped", "delivered", "cancelled", "refunded"]
PAY_METHODS = ["credit_card", "paypal", "bank_transfer", "wallet"]
GENERIC_STATUS = ["active", "inactive", "pending", "closed", "archived"]

# Dates are relative to "today" so relative-time questions ("last month",
# "this quarter", "year to date") always have data to return.
END_DATE = dt.date.today()
START_DATE = END_DATE - dt.timedelta(days=730)  # ~2 years of history up to today
_SPAN_DAYS = (END_DATE - START_DATE).days


def rand_date() -> str:
    return (START_DATE + dt.timedelta(days=RNG.randint(0, _SPAN_DAYS))).isoformat()


def money(low: float, high: float) -> float:
    return round(RNG.uniform(low, high), 2)


# --------------------------------------------------------------------------- #
# Small e-commerce database (10 tables)
# --------------------------------------------------------------------------- #
def build_small(conn: sqlite3.Connection) -> None:
    c = conn.cursor()
    c.executescript(
        """
        DROP TABLE IF EXISTS shipments;
        DROP TABLE IF EXISTS reviews;
        DROP TABLE IF EXISTS payments;
        DROP TABLE IF EXISTS order_items;
        DROP TABLE IF EXISTS orders;
        DROP TABLE IF EXISTS employees;
        DROP TABLE IF EXISTS customers;
        DROP TABLE IF EXISTS products;
        DROP TABLE IF EXISTS suppliers;
        DROP TABLE IF EXISTS categories;

        CREATE TABLE categories (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            description TEXT
        );
        CREATE TABLE suppliers (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            country TEXT,
            email TEXT
        );
        CREATE TABLE products (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            category_id INTEGER REFERENCES categories(id),
            supplier_id INTEGER REFERENCES suppliers(id),
            price REAL NOT NULL,
            stock_qty INTEGER NOT NULL,
            created_at TEXT
        );
        CREATE TABLE customers (
            id INTEGER PRIMARY KEY,
            first_name TEXT NOT NULL,
            last_name TEXT NOT NULL,
            email TEXT,
            city TEXT,
            country TEXT,
            signup_date TEXT
        );
        CREATE TABLE employees (
            id INTEGER PRIMARY KEY,
            first_name TEXT NOT NULL,
            last_name TEXT NOT NULL,
            role TEXT,
            hire_date TEXT,
            manager_id INTEGER REFERENCES employees(id)
        );
        CREATE TABLE orders (
            id INTEGER PRIMARY KEY,
            customer_id INTEGER REFERENCES customers(id),
            employee_id INTEGER REFERENCES employees(id),
            order_date TEXT NOT NULL,
            status TEXT,
            total_amount REAL DEFAULT 0
        );
        CREATE TABLE order_items (
            id INTEGER PRIMARY KEY,
            order_id INTEGER REFERENCES orders(id),
            product_id INTEGER REFERENCES products(id),
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL
        );
        CREATE TABLE payments (
            id INTEGER PRIMARY KEY,
            order_id INTEGER REFERENCES orders(id),
            amount REAL NOT NULL,
            method TEXT,
            paid_at TEXT,
            status TEXT
        );
        CREATE TABLE reviews (
            id INTEGER PRIMARY KEY,
            product_id INTEGER REFERENCES products(id),
            customer_id INTEGER REFERENCES customers(id),
            rating INTEGER,
            comment TEXT,
            created_at TEXT
        );
        CREATE TABLE shipments (
            id INTEGER PRIMARY KEY,
            order_id INTEGER REFERENCES orders(id),
            carrier TEXT,
            tracking_no TEXT,
            shipped_at TEXT,
            delivered_at TEXT,
            status TEXT
        );
        """
    )

    # categories
    cats = ["Electronics", "Books", "Clothing", "Home", "Toys", "Sports",
            "Beauty", "Grocery", "Automotive", "Garden"]
    c.executemany(
        "INSERT INTO categories (id, name, description) VALUES (?,?,?)",
        [(i + 1, name, f"{name} products") for i, name in enumerate(cats)],
    )

    # suppliers
    suppliers = []
    for i in range(15):
        comp = RNG.choice(COMPANIES) + " " + RNG.choice(["Inc", "LLC", "Co", "Ltd"])
        country = RNG.choice(CITIES)[1]
        suppliers.append((i + 1, comp, country, f"sales{i}@{comp.split()[0].lower()}.com"))
    c.executemany(
        "INSERT INTO suppliers (id, name, country, email) VALUES (?,?,?,?)", suppliers
    )

    # products
    products = []
    for i in range(80):
        name = f"{RNG.choice(ADJ)} {RNG.choice(NOUN)}"
        products.append((
            i + 1, name, RNG.randint(1, len(cats)), RNG.randint(1, 15),
            money(5, 900), RNG.randint(0, 500), rand_date(),
        ))
    c.executemany(
        "INSERT INTO products (id, name, category_id, supplier_id, price, stock_qty, created_at) "
        "VALUES (?,?,?,?,?,?,?)", products,
    )

    # customers
    customers = []
    for i in range(200):
        fn, ln = RNG.choice(FIRST_NAMES), RNG.choice(LAST_NAMES)
        city, country = RNG.choice(CITIES)
        customers.append((
            i + 1, fn, ln, f"{fn.lower()}.{ln.lower()}{i}@example.com",
            city, country, rand_date(),
        ))
    c.executemany(
        "INSERT INTO customers (id, first_name, last_name, email, city, country, signup_date) "
        "VALUES (?,?,?,?,?,?,?)", customers,
    )

    # employees (with self-referencing manager)
    roles = ["Sales Rep", "Account Manager", "Support", "Manager", "Director"]
    employees = []
    for i in range(20):
        fn, ln = RNG.choice(FIRST_NAMES), RNG.choice(LAST_NAMES)
        manager = None if i < 3 else RNG.randint(1, 3)
        employees.append((i + 1, fn, ln, RNG.choice(roles), rand_date(), manager))
    c.executemany(
        "INSERT INTO employees (id, first_name, last_name, role, hire_date, manager_id) "
        "VALUES (?,?,?,?,?,?)", employees,
    )

    # orders + order_items + payments + shipments
    order_id = 0
    item_id = 0
    pay_id = 0
    ship_id = 0
    for _ in range(600):
        order_id += 1
        cust = RNG.randint(1, 200)
        emp = RNG.randint(1, 20)
        odate = rand_date()
        status = RNG.choice(ORDER_STATUS)
        c.execute(
            "INSERT INTO orders (id, customer_id, employee_id, order_date, status, total_amount) "
            "VALUES (?,?,?,?,?,0)", (order_id, cust, emp, odate, status),
        )
        total = 0.0
        for _ in range(RNG.randint(1, 5)):
            item_id += 1
            pid = RNG.randint(1, 80)
            qty = RNG.randint(1, 8)
            unit = money(5, 900)
            total += qty * unit
            c.execute(
                "INSERT INTO order_items (id, order_id, product_id, quantity, unit_price) "
                "VALUES (?,?,?,?,?)", (item_id, order_id, pid, qty, round(unit, 2)),
            )
        total = round(total, 2)
        c.execute("UPDATE orders SET total_amount=? WHERE id=?", (total, order_id))

        if status in ("paid", "shipped", "delivered", "refunded"):
            pay_id += 1
            c.execute(
                "INSERT INTO payments (id, order_id, amount, method, paid_at, status) "
                "VALUES (?,?,?,?,?,?)",
                (pay_id, order_id, total, RNG.choice(PAY_METHODS), odate,
                 "refunded" if status == "refunded" else "completed"),
            )
        if status in ("shipped", "delivered"):
            ship_id += 1
            delivered = None
            if status == "delivered":
                delivered = (dt.date.fromisoformat(odate) + dt.timedelta(days=RNG.randint(1, 10))).isoformat()
            c.execute(
                "INSERT INTO shipments (id, order_id, carrier, tracking_no, shipped_at, delivered_at, status) "
                "VALUES (?,?,?,?,?,?,?)",
                (ship_id, order_id, RNG.choice(["FedEx", "UPS", "DHL", "USPS"]),
                 f"TRK{RNG.randint(10**9, 10**10)}", odate, delivered, status),
            )

    # reviews
    reviews = []
    for i in range(400):
        reviews.append((
            i + 1, RNG.randint(1, 80), RNG.randint(1, 200), RNG.randint(1, 5),
            RNG.choice(["Great!", "Okay", "Loved it", "Not bad", "Would buy again",
                        "Disappointing", "Excellent value"]),
            rand_date(),
        ))
    c.executemany(
        "INSERT INTO reviews (id, product_id, customer_id, rating, comment, created_at) "
        "VALUES (?,?,?,?,?,?)", reviews,
    )

    conn.commit()


# --------------------------------------------------------------------------- #
# Large enterprise database (100 tables) for Schema RAG
# --------------------------------------------------------------------------- #
# Domain -> list of entity (table) names. Total = 100 tables.
LARGE_DOMAINS: dict[str, list[str]] = {
    "sales": ["customers", "leads", "opportunities", "quotes", "orders",
              "order_lines", "invoices", "invoice_lines", "discounts",
              "sales_targets", "sales_regions", "commissions"],
    "hr": ["employees", "departments", "positions", "salaries", "payroll_runs",
           "benefits", "leave_requests", "attendance", "performance_reviews",
           "trainings", "applicants", "interviews"],
    "finance": ["accounts", "journals", "ledger_entries", "budgets", "expenses",
                "expense_categories", "tax_rates", "currencies",
                "exchange_rates", "cost_centers", "fiscal_periods", "audits"],
    "inventory": ["warehouses", "products", "product_categories", "suppliers",
                  "purchase_orders", "purchase_order_lines", "stock_levels",
                  "stock_movements", "bins", "lots", "reorder_rules", "vendors"],
    "logistics": ["shipments", "carriers", "routes", "vehicles", "drivers",
                  "deliveries", "tracking_events", "freight_rates",
                  "customs_docs", "ports"],
    "marketing": ["campaigns", "channels", "ad_groups", "ads", "impressions",
                  "clicks", "conversions", "segments", "email_blasts",
                  "subscribers"],
    "support": ["tickets", "ticket_messages", "agents", "sla_policies",
                "support_categories", "knowledge_articles", "csat_surveys",
                "escalations"],
    "manufacturing": ["work_orders", "boms", "bom_lines", "machines",
                      "production_runs", "quality_checks", "defects",
                      "maintenance_logs"],
    "analytics": ["events", "sessions", "pageviews", "funnels", "cohorts", "kpis"],
    "admin": ["users", "roles", "permissions", "role_permissions", "audit_logs",
              "settings", "api_keys", "feature_flags", "notifications", "webhooks"],
}


def build_large(conn: sqlite3.Connection) -> None:
    c = conn.cursor()
    table_count = 0
    for domain, entities in LARGE_DOMAINS.items():
        for entity in entities:
            table = f"{domain}_{entity}"
            c.execute(f"DROP TABLE IF EXISTS {table}")
            c.execute(
                f"""
                CREATE TABLE {table} (
                    id INTEGER PRIMARY KEY,
                    code TEXT,
                    name TEXT,
                    status TEXT,
                    amount REAL,
                    quantity INTEGER,
                    ref_id INTEGER,
                    created_at TEXT
                )
                """
            )
            # Denser than a token sample so daily/monthly time-series queries
            # (incl. "last month") have meaningful data across the 100 tables.
            rows = []
            for i in range(RNG.randint(150, 400)):
                rows.append((
                    i + 1,
                    f"{entity[:3].upper()}-{RNG.randint(1000, 9999)}",
                    f"{RNG.choice(ADJ)} {entity.replace('_', ' ').title()} {i + 1}",
                    RNG.choice(GENERIC_STATUS),
                    money(10, 50000),
                    RNG.randint(1, 1000),
                    RNG.randint(1, 50),
                    rand_date(),
                ))
            c.executemany(
                f"INSERT INTO {table} (id, code, name, status, amount, quantity, ref_id, created_at) "
                f"VALUES (?,?,?,?,?,?,?,?)", rows,
            )
            table_count += 1
    conn.commit()
    return table_count


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
def make_db(path: str, builder, force: bool) -> None:
    if os.path.exists(path):
        if not force:
            print(f"  skip  {path} (exists; use --force to overwrite)")
            return
        os.remove(path)
    conn = sqlite3.connect(path)
    try:
        builder(conn)
    finally:
        conn.close()
    size_kb = os.path.getsize(path) // 1024
    print(f"  built {path} ({size_kb} KB)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed sample SQLite databases.")
    parser.add_argument(
        "--data-dir",
        default=os.environ.get("DATA_DIR", "./data"),
        help="Directory to write small.db and large.db into (default: $DATA_DIR or ./data)",
    )
    parser.add_argument("--force", action="store_true", help="Overwrite existing files")
    args = parser.parse_args()

    os.makedirs(args.data_dir, exist_ok=True)
    small_path = os.path.join(args.data_dir, "small.db")
    large_path = os.path.join(args.data_dir, "large.db")

    print(f"Seeding sample databases into: {os.path.abspath(args.data_dir)}")
    make_db(small_path, build_small, args.force)
    make_db(large_path, build_large, args.force)

    abs_small = os.path.abspath(small_path).replace("\\", "/")
    abs_large = os.path.abspath(large_path).replace("\\", "/")
    print("\nConnect using these SQLAlchemy URLs:")
    print(f"  small (10 tables) : sqlite:///{abs_small}")
    print(f"  large (100 tables): sqlite:///{abs_large}")
    print("\nInside the Docker backend container the paths are:")
    print("  small : sqlite:////app/data/small.db")
    print("  large : sqlite:////app/data/large.db")


if __name__ == "__main__":
    main()
