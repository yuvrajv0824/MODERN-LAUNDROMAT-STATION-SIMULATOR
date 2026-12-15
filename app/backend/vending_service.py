from backend.payment import LaundroError, settle_payment

# compatible bays for each store item so UI can flag mismatches
STORE_FITS = {
    "V1": ["H1", "M1", "M2", "M3", "S1", "S3"], "V2": ["M1", "M2", "M3", "S1", "S3"],
    "V3": ["H1", "M1", "M2"], "BG": "ALL", "P1": ["H1"], "P2": ["S2"],
}

# parse "V1:2,BG:1" cart string, verify stock, and return (need_map, total, qty_sum)
def parse_cart(conn, raw_cart):
    need_map = {}
    for part in (raw_cart or "").split(","):
        if not part.strip():
            continue
        kv = part.strip().split(":")
        try:
            code, qty = kv[0].strip().upper(), (int(kv[1].strip()) if len(kv) == 2 else 1)
        except ValueError:
            raise LaundroError(f"Invalid cart entry: {part.strip()}")
        if qty <= 0:
            raise LaundroError(f"Invalid quantity for {code}")
        need_map[code] = need_map.get(code, 0) + qty
    if not need_map:
        raise LaundroError("Pick a store item first")

    total, qty_sum = 0, 0
    for code, need in need_map.items():
        row = conn.execute("SELECT name, price, qty FROM vending_items WHERE id = ?", (code,)).fetchone()
        if not row:
            raise LaundroError(f"Unknown item: {code}")
        if row["qty"] < need:
            raise LaundroError(f"Only {row['qty']} left: {row['name']}")
        total += row["price"] * need
        qty_sum += need
    return need_map, total, qty_sum


# deduct store inventory and handle standalone supply store checkout
def apply_cart_stock(conn, need_map, qty_sum):
    for code, need in need_map.items():
        conn.execute("UPDATE vending_items SET qty = qty - ? WHERE id = ?", (need, code))
    conn.execute("UPDATE machine_stats SET items_sold = items_sold + ? WHERE id = 1", (qty_sum,))

def buy_cart(conn, raw_cart, pay_mode):
    need_map, total, qty_sum = parse_cart(conn, raw_cart)
    with conn:
        label, chg_amt, chg = settle_payment(conn, total, pay_mode, "VEND", f"Store ({raw_cart})")
        apply_cart_stock(conn, need_map, qty_sum)
    return {"total": total, "chg_amt": chg_amt, "chg": chg, "msg": f"Paid Rs.{total} via {label}" + (f" | Change Rs.{chg_amt}" if chg_amt > 0 else "")}

# admin helpers: restock item quantity or edit name, price, stock, and icon
def restock_item(conn, item_id, qty):
    code = (item_id or "").strip().upper()
    row = conn.execute("SELECT name FROM vending_items WHERE id = ?", (code,)).fetchone()
    if not row or qty <= 0:
        raise LaundroError("Invalid restock item or qty")
    with conn:
        conn.execute("UPDATE vending_items SET qty = qty + ? WHERE id = ?", (qty, code))
    return {"msg": f"Restocked {row['name']} (+{qty})"}

def edit_item(conn, item_id, name, price, qty, icon):
    code, nm = (item_id or "").strip().upper(), (name or "").strip()
    row = conn.execute("SELECT icon FROM vending_items WHERE id = ?", (code,)).fetchone()
    if not row or not nm or price <= 0 or qty < 0:
        raise LaundroError("Invalid item edit values")
    with conn:
        conn.execute("UPDATE vending_items SET name = ?, price = ?, deposit = 0, qty = ?, icon = ? WHERE id = ?",
                     (nm, price, qty, (icon or "").strip() or row["icon"], code))
    return {"msg": f"Saved {code} ({nm})"}
