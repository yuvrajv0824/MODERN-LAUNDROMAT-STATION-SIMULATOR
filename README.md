# MODERN-LAUNDROMAT-STATION-SIMULATOR (LaundroPod)

Self-service automated laundromat station & personal supply vending simulator built with **Python 3.12**, **SQLite**, a built-in HTTP server, and a retro-kiosk Web UI + Console CLI.

## 1. Rough Sketch & Core Concept
- **10-Pod Machine Wall (`4 + 3 + 3`):**
  - `C1–C4` — 4 × All-in-One Wash + Dry Pods (Whites, Colored, Heavy/Blanket)
  - `W1–W3` — 3 × Dedicated Washer-Only Pods (Shoes & Socks, Hats & Delicates, Heavy/Mixed)
  - `D1–D3` — 3 × Dedicated Dryer-Only Pods (Gentle/Caps, Daily/Colored, High-Heat/Shoe Rack)
- **4-Digit Bay Lock PIN + Live Timers:** Starting a pod generates a 4-digit unlock PIN and saves `end_time` in SQLite (`laundropod.db`).
- **Walk-In + Waitlist Queue:** Free bays start immediately; busy categories issue queue tokens (`Q-01`, `Q-02`, ...) and auto-notify when a pod finishes.
- **Personal Shop & Rent Fusion:** Built-in vending unit to **Buy** supplies (detergent pods, softener, stain pen, shoe deodorizer, socks, mesh bag) or **Rent** gear (folding basket, sneaker wash cage, hat frame, steamer) with refundable deposits.
- **Cash / UPI / Card + Greedy Coin Change:** Accepts `₹1, ₹2, ₹5, ₹10, ₹20` coins, UPI, and Card with exact coin change backed by the SQLite cashbox.

## 2. Planned Project Structure
```text
ORG/src/
  backend/src/
    laundry/db.py               # SQLite schema & seed data
    laundry/payment.py          # Cash/UPI/Card & greedy coin change
    laundry/pod_service.py      # 10 pods, presets, PIN unlock, timers, queue
    laundry/vending_service.py  # Personal Buy/Rent cart & deposit returns
    laundry/main.py             # Console CLI & --web launcher
    connection/web_server.py    # Built-in HTTPServer & /api/* JSON bridge
  frontend/index.html           # Single-file HTML/CSS/JS kiosk UI
```

## 3. Requirements & Quick Run
- Python 3.10+ (uses standard library only: `sqlite3`, `http.server`, `json`, `urllib`).
- **Web UI:** `python <path-to-main.py> --web` → open `http://localhost:8080`
- **Console CLI:** `python <path-to-main.py>`
