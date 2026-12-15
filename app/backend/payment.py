# supported cash denominations, weight pricing rates, and payment exception
COINS = (1, 2, 5, 10, 20, 50)
WEIGHT_RATE_PER_KG = 15
MIN_WASH_PRICE = 25
PAY_LABELS = {"CASH": "Cash", "UPI": "UPI", "CARD": "Card"}

class LaundroError(Exception):
    pass

# normalize payment mode and compute weight-based wash price (Rs.15/kg, min Rs.25)
def normalize_pay(pay_mode):
    mode = (pay_mode or "CASH").strip().upper()
    return (mode, PAY_LABELS[mode]) if mode in PAY_LABELS else ("CASH", "Cash")

def calculate_weight_price(weight_kg):
    try:
        kg = min(99.0, max(0.5, float(weight_kg or 4.0)))
    except (TypeError, ValueError):
        raise LaundroError("Enter a valid load weight in kg")
    return kg, max(MIN_WASH_PRICE, int(round(kg * WEIGHT_RATE_PER_KG)))

# greedy coin change using largest coins first (50, 20, 10, 5, 2, 1)
def calc_change(amt, pool):
    out, rem = {c: 0 for c in COINS}, amt
    for c in reversed(COINS):
        use = min(pool.get(c, 0), rem // c)
        out[c], rem = use, rem - use * c
    return out if rem == 0 else None


# record inserted coin or refund session coins back to customer
def insert_coin(conn, coin):
    if coin not in COINS:
        raise LaundroError(f"Invalid coin: Rs.{coin}")
    with conn:
        conn.execute("UPDATE cashbox SET inserted_qty = inserted_qty + 1 WHERE coin = ?", (coin,))
        conn.execute("UPDATE machine_stats SET bal = bal + ? WHERE id = 1", (coin,))
    return conn.execute("SELECT bal FROM machine_stats WHERE id = 1").fetchone()["bal"]

def refund_coins(conn):
    ret = {r["coin"]: r["inserted_qty"] for r in conn.execute("SELECT coin, inserted_qty FROM cashbox ORDER BY coin").fetchall()}
    with conn:
        conn.execute("UPDATE cashbox SET inserted_qty = 0")
        conn.execute("UPDATE machine_stats SET bal = 0 WHERE id = 1")
    return ret


# validate balance, compute greedy change, update cashbox/sales, and log transaction
def settle_payment(conn, total, pay_mode, tx_type, detail):
    mode, label = normalize_pay(pay_mode)
    bal = conn.execute("SELECT bal FROM machine_stats WHERE id = 1").fetchone()["bal"]
    if mode == "CASH" and bal < total:
        raise LaundroError(f"Low cash: need Rs.{total - bal} more")
    chg_amt, chg = 0, {c: 0 for c in COINS}
    if mode == "CASH":
        chg_amt = bal - total
        rows = conn.execute("SELECT coin, drawer_qty, inserted_qty FROM cashbox").fetchall()
        chg = calc_change(chg_amt, {r["coin"]: r["drawer_qty"] + r["inserted_qty"] for r in rows})
        if chg is None:
            raise LaundroError(f"Cannot make Rs.{chg_amt} exact change")
        for r in rows:
            c = r["coin"]
            conn.execute("UPDATE cashbox SET drawer_qty = ?, inserted_qty = 0 WHERE coin = ?", (r["drawer_qty"] + r["inserted_qty"] - chg[c], c))
        conn.execute("UPDATE machine_stats SET bal = 0 WHERE id = 1")
    conn.execute("UPDATE machine_stats SET sales = sales + ? WHERE id = 1", (total,))
    conn.execute("INSERT INTO transactions (tx_type, detail, amount, pay_mode) VALUES (?, ?, ?, ?)", (tx_type, detail, total, label))
    return label, chg_amt, chg


# format returned coin breakdown as "2x Rs.10, 1x Rs.5"
def format_coins(counts):
    return ", ".join(f"{counts[c]}x Rs.{c}" for c in COINS if counts.get(c, 0) > 0)
