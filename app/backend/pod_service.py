import time

from backend.payment import LaundroError, calculate_weight_price, settle_payment
from backend.vending_service import apply_cart_stock, parse_cart

# bay defaults (default_kg, max_kg, default_preset, selector_title, options) & floor slots
BAY_CFG = {
    "H1": (8.0, 22.0, "HM", "Heavy Load", [["Rugs & Floor Mats", "HM", 0], ["Curtains & Bedsheets", "HM", 0], ["Winter & Quilts", "HO", 0]]),
    "M1": (4.0, 15.0, "WW", "Whites Temp",   [["Warm 40°C", "WW", 0], ["Hot 60°C", "WW", 0]]),
    "M2": (4.0, 15.0, "CW", "Color Care",    [["Cold 20°C", "CW", 0], ["Warm 30°C", "CW", 0]]),
    "M3": (3.0, 10.0, "BD", "Gentle Mode",   [["Baby Clothes", "BD", 0], ["Wool & Sweaters", "DR", 0], ["Silk Mild", "DR", 0]]),
    "S1": (2.0, 5.0,  "TW", "Towel / Hanky", [["Towels & Handkies", "TW", 0], ["Damp Rinse", "TW", 0]]),
    "S2": (2.0, 4.0,  "SW", "Footwear",      [["Sneakers", "SW", 0], ["Chappals", "SW", 0], ["Boots", "SW", 0], ["Dry Only", "SD", 0]]),
    "S3": (1.5, 3.0,  "QW", "Small Count",   [["1 Outfit · 1kg", "QW", 1.0], ["2-3 Clothes · 1.5kg", "QW", 1.5]]),
}
POD_MAX_KG = {k: v[1] for k, v in BAY_CFG.items()}
ZONES = [["SLOT 1 · HEAVY (1)", "h", "22kg · HEAVY MIX", "heavy", ["H1"]], ["SLOT 2 · MID (3)", "m", "10–15kg · MID CARE", "mid", ["M1", "M2", "M3"]], ["SLOT 3 · SMALL (3)", "s", "3–5kg · SMALL", "small", ["S1", "S2", "S3"]]]


# internal bay lookup and reset helpers
def _get_pod(conn, pod_id):
    sync_pods(conn)
    pid = (pod_id or "").strip().upper()
    pod = conn.execute("SELECT * FROM pods WHERE id = ?", (pid,)).fetchone()
    if not pod: raise LaundroError(f"Unknown pod: {pid}")
    return pid, pod

def _free_pod(conn, pid):
    conn.execute("UPDATE pods SET status = 'FREE', preset_id = '', end_time = 0 WHERE id = ?", (pid,))

# mark elapsed RUNNING bays as DONE and assign next WAITING queue token
def sync_pods(conn):
    done = conn.execute("SELECT id, category FROM pods WHERE status = 'RUNNING' AND end_time <= ?", (time.time(),)).fetchall()
    if not done: return
    with conn:
        for p in done:
            conn.execute("UPDATE pods SET status = 'DONE' WHERE id = ?", (p["id"],))
            w = conn.execute("SELECT id FROM queue WHERE category = ? AND status = 'WAITING' ORDER BY id LIMIT 1", (p["category"],)).fetchone()
            if w: conn.execute("UPDATE queue SET status = 'READY', assigned_pod = ? WHERE id = ?", (p["id"], w["id"]))


# validate and start 1 or more FREE bays together in one atomic checkout
def start_multi_pods(conn, jobs, pay_mode, raw_cart=""):
    if not jobs:
        raise LaundroError("Pick at least one FREE bay")
    seen, validated, wash_total = set(), [], 0
    for pid_raw, prid_raw, weight_kg, note, qtok in jobs:
        pid, pod = _get_pod(conn, pid_raw)
        prid = (prid_raw or "").strip().upper()
        if pid in seen or pod["status"] != "FREE":
            raise LaundroError(f"Duplicate bay selected: {pid}" if pid in seen else f"Pod {pid} is {pod['status']}")
        seen.add(pid)
        preset = conn.execute("SELECT * FROM presets WHERE id = ? AND category = ?", (prid, pod["category"])).fetchone()
        if not preset:
            raise LaundroError(f"Pick a valid cycle preset for {pid}")
        kg, price = calculate_weight_price(weight_kg)
        if kg > POD_MAX_KG.get(pid, 15.0):
            raise LaundroError(f"Max load for {pid} is {POD_MAX_KG.get(pid, 15.0):g}kg")
        wash_total += price
        validated.append((pid, prid, preset["name"], preset["duration_sec"], kg, (note or "").strip()[:40], qtok))

    cart_data = parse_cart(conn, raw_cart) if raw_cart and raw_cart.strip() else None
    total = wash_total + (cart_data[1] if cart_data else 0)
    detail = ", ".join(f"{j[0]}({j[4]:.1f}kg)" for j in validated) + (f" [{validated[0][5]}]" if len(validated) == 1 and validated[0][5] else "")
    if cart_data:
        detail += f" + Store({raw_cart.strip()[:30]})"

    with conn:
        label, chg_amt, chg = settle_payment(conn, total, pay_mode, "POD", detail)
        if cart_data:
            apply_cart_stock(conn, cart_data[0], cart_data[2])
        now = time.time()
        for pid, prid, _, dur, _, _, qtok in validated:
            conn.execute("UPDATE pods SET status = 'RUNNING', preset_id = ?, end_time = ?, total_runs = total_runs + 1 WHERE id = ?",
                         (prid, now + dur, pid))  # demo scale: 5 min = 1 sec
            if qtok:
                conn.execute("UPDATE queue SET status = 'CLAIMED', assigned_pod = ? WHERE token = ?", (pid, qtok.strip().upper()))
        conn.execute("UPDATE machine_stats SET pod_runs = pod_runs + ? WHERE id = 1", (len(validated),))

    p0 = validated[0][0]
    head = f"{p0} started ({validated[0][2]})" if len(validated) == 1 else f"Started {len(validated)} bays ({', '.join(j[0] for j in validated)})"
    return {"pod": p0, "total": total, "chg_amt": chg_amt, "chg": chg,
            "msg": f"{head} · Paid Rs.{total} via {label}" + (f" | Change Rs.{chg_amt}" if chg_amt > 0 else "")}


# single-bay wrapper used by CLI and unit tests
def start_pod(conn, pod_id, preset_id, pay_mode, queue_token=None, load_note="", billing_mode="WEIGHT", weight_kg=4.0, raw_cart=""):
    return start_multi_pods(conn, [(pod_id, preset_id, weight_kg, load_note, queue_token)], pay_mode, raw_cart)

# 1-tap collect when bay finishes (supports pod='ALL' to collect every DONE bay at once)
def collect_pod(conn, pod_id):
    if (pod_id or "").strip().upper() == "ALL":
        sync_pods(conn)
        done_ids = [r["id"] for r in conn.execute("SELECT id FROM pods WHERE status = 'DONE' ORDER BY id").fetchall()]
        if not done_ids:
            raise LaundroError("No finished bays ready to collect")
        with conn:
            for pid in done_ids:
                _free_pod(conn, pid)
        return {"pod": "ALL", "msg": f"Collected {len(done_ids)} bay(s): {', '.join(done_ids)}"}
    pid, pod = _get_pod(conn, pod_id)
    if pod["status"] != "DONE":
        raise LaundroError(f"Pod {pid} is {pod['status']}")
    with conn:
        _free_pod(conn, pid)
        ready = conn.execute("SELECT token FROM queue WHERE assigned_pod = ? AND status = 'READY' ORDER BY id LIMIT 1", (pid,)).fetchone()
    return {"pod": pid, "msg": f"Collected {pid} — bay FREE" + (f" · Queue {ready['token']} ready!" if ready else "")}

# waitlist queue: issue sequential Q-01 token or cancel an active token
def join_queue(conn, category, preset_id):
    sync_pods(conn)
    cat, prid = (category or "").strip().upper(), (preset_id or "").strip().upper()
    preset = conn.execute("SELECT name FROM presets WHERE id = ? AND category = ?", (prid, cat)).fetchone()
    if not preset:
        raise LaundroError("Pick a valid preset to join the line")
    with conn:
        q_no = conn.execute("SELECT next_queue_no FROM machine_stats WHERE id = 1").fetchone()["next_queue_no"]
        token = f"Q-{q_no:02d}"
        conn.execute("UPDATE machine_stats SET next_queue_no = next_queue_no + 1 WHERE id = 1")
        conn.execute("INSERT INTO queue (token, category, preset_id, preset_name) VALUES (?, ?, ?, ?)", (token, cat, prid, preset["name"]))
    return {"token": token, "msg": f"Joined line: {token} ({preset['name']})"}

def cancel_queue(conn, token):
    tok = (token or "").strip().upper()
    with conn:
        if conn.execute("UPDATE queue SET status = 'CANCELLED' WHERE token = ? AND status IN ('WAITING', 'READY')", (tok,)).rowcount == 0:
            raise LaundroError(f"Active token not found: {tok}")
    return {"msg": f"Removed {tok} from line"}

# admin & demo controls: fault toggle, fast-finish running bays, or cancel active bay
def toggle_fault(conn, pod_id):
    pid, pod = _get_pod(conn, pod_id)
    if pod["status"] in ("RUNNING", "DONE"): raise LaundroError(f"Cannot toggle fault on {pid}")
    st = "FREE" if pod["status"] == "FAULT" else "FAULT"
    with conn: conn.execute("UPDATE pods SET status = ? WHERE id = ?", (st, pid))
    return {"msg": f"Pod {pid} marked {st}"}

def finish_all_running(conn):
    with conn: conn.execute("UPDATE pods SET end_time = ? WHERE status = 'RUNNING'", (time.time() - 1,))
    sync_pods(conn)
    return {"msg": "Fast-forwarded running pods to DONE"}

def cancel_pod(conn, pod_id):
    pid, pod = _get_pod(conn, pod_id)
    if pod["status"] not in ("RUNNING", "DONE"): raise LaundroError(f"Bay {pid} is not running or done")
    with conn: _free_pod(conn, pid)
    return {"msg": f"Cancelled bay {pid} — ready again"}
