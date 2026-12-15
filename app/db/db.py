import os
import sqlite3

# resolve app/db/laundropod.db and open SQLite connection
DEFAULT_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "laundropod.db")

def get_conn(db_path=None):
    path = db_path or DEFAULT_DB_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path, timeout=10.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

# create 7 SQLite tables and seed default bays, presets, store items, cashbox, and stats
def init_db(db_path=None):
    conn = get_conn(db_path)
    with conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS pods (id TEXT PRIMARY KEY, category TEXT NOT NULL, specialty TEXT NOT NULL, label TEXT NOT NULL, icon TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'FREE', preset_id TEXT NOT NULL DEFAULT '', end_time REAL NOT NULL DEFAULT 0, total_runs INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS presets (id TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL, fabric_tag TEXT NOT NULL, duration_sec INTEGER NOT NULL, price INTEGER NOT NULL, icon TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS vending_items (id TEXT PRIMARY KEY, name TEXT NOT NULL, item_type TEXT NOT NULL, price INTEGER NOT NULL, deposit INTEGER NOT NULL DEFAULT 0, qty INTEGER NOT NULL, icon TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS queue (id INTEGER PRIMARY KEY AUTOINCREMENT, token TEXT UNIQUE NOT NULL, category TEXT NOT NULL, preset_id TEXT NOT NULL, preset_name TEXT NOT NULL, assigned_pod TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'WAITING', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS cashbox (coin INTEGER PRIMARY KEY, drawer_qty INTEGER NOT NULL, inserted_qty INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS machine_stats (id INTEGER PRIMARY KEY CHECK (id = 1), bal INTEGER NOT NULL DEFAULT 0, sales INTEGER NOT NULL DEFAULT 0, pod_runs INTEGER NOT NULL DEFAULT 0, items_sold INTEGER NOT NULL DEFAULT 0, next_queue_no INTEGER NOT NULL DEFAULT 1);
            CREATE TABLE IF NOT EXISTS transactions (id INTEGER PRIMARY KEY AUTOINCREMENT, tx_type TEXT NOT NULL, detail TEXT NOT NULL, amount INTEGER NOT NULL, pay_mode TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        """)
        if conn.execute("SELECT COUNT(*) FROM pods").fetchone()[0] != 7 or not conn.execute("SELECT 1 FROM pods WHERE id = 'H1' AND label LIKE '%Mats%'").fetchone():
            conn.execute("DELETE FROM pods")
            conn.execute("DELETE FROM queue WHERE status IN ('WAITING', 'READY')")
            conn.executemany("INSERT INTO pods (id, category, specialty, label, icon) VALUES (?, ?, ?, ?, ?)", [
                ("H1", "HEAVY", "HEAVY", "Heavy Load (Rugs, Mats, Quilts, Winter)", "🧥"),
                ("M1", "WHITES", "WHITES", "Whites (Shirts, Sheets)", "🤍"),
                ("M2", "COLORS", "COLORS", "Colors (Daily Wash)", "👕"),
                ("M3", "DELICATE", "DELICATE", "Baby & Sensitive (Knits)", "👶"),
                ("S1", "TOWELS", "TOWELS", "Towels & Handkies (Linen)", "🧣"),
                ("S2", "SHOES", "SHOES", "Shoes (Sneakers, Boots)", "👟"),
                ("S3", "QUICK", "QUICK", "Small Load (1-3 Clothes)", "👚"),
            ])
        if conn.execute("SELECT COUNT(*) FROM presets").fetchone()[0] != 10 or not conn.execute("SELECT 1 FROM presets WHERE id = 'HO' AND name = 'Winter & Curtain Wash'").fetchone():
            conn.execute("DELETE FROM presets")
            conn.executemany("INSERT INTO presets VALUES (?, ?, ?, ?, ?, ?, ?)", [
                ("HM", "Heavy Deep Wash", "HEAVY", "Blanket", 10, 15, "🧥"), ("HO", "Winter & Curtain Wash", "HEAVY", "Curtain", 12, 15, "🧥"),
                ("WW", "Bright Whites", "WHITES", "Whites", 8, 15, "🤍"), ("CW", "Cold Colors", "COLORS", "Colors", 7, 15, "👕"),
                ("BD", "Baby & Knit Mild", "DELICATE", "Baby", 7, 15, "👶"), ("DR", "Silk Soft Rinse", "DELICATE", "Silk", 5, 15, "🧶"),
                ("TW", "Towel Steam", "TOWELS", "Towel", 6, 15, "🧣"), ("SW", "Shoe Scrub", "SHOES", "Shoes", 7, 15, "👟"),
                ("SD", "Shoe Rack Dry", "SHOES", "Dry", 6, 15, "🔥"), ("QW", "Quick 1-3 Wash", "QUICK", "Quick", 5, 15, "👚"),
            ])
        if conn.execute("SELECT COUNT(*) FROM vending_items").fetchone()[0] != 6 or not conn.execute("SELECT 1 FROM vending_items WHERE id = 'V2' AND name = 'Softener Tube (1x)'").fetchone():
            conn.execute("DELETE FROM vending_items")
            conn.executemany("INSERT INTO vending_items VALUES (?, ?, ?, ?, ?, ?, ?)", [
                ("V1", "Detergent Pod (1x)", "BUY", 15, 0, 12, "🧼"),
                ("V2", "Softener Tube (1x)", "BUY", 10, 0, 14, "🧪"),
                ("V3", "Stain Remover Kit",  "BUY", 25, 0, 8,  "🖊️"),
                ("BG", "Laundry Carry Bag",  "BUY", 20, 0, 10, "🛍️"),
                ("P1", "Heavy Duty Kit",     "PACK", 60, 0, 6, "🧥"),
                ("P2", "Shoe Care Kit",      "PACK", 90, 0, 5, "👟"),
            ])
        conn.executemany("INSERT OR IGNORE INTO cashbox (coin, drawer_qty, inserted_qty) VALUES (?, 10, 0)", [(1,), (2,), (5,), (10,), (20,), (50,)])
        if conn.execute("SELECT COUNT(*) FROM machine_stats").fetchone()[0] == 0:
            conn.execute("INSERT INTO machine_stats (id) VALUES (1)")
    conn.close()

# allow running db.py standalone to initialize database
if __name__ == "__main__":
    init_db()
    print("LaundroPod database ready:", DEFAULT_DB_PATH)
