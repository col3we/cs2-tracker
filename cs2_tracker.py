"""
CS2 market tracker. Запускать раз в день.
Установка: pip install requests brotli
Telegram: переменные окружения TG_TOKEN и TG_CHAT_ID (иначе просто печатает в консоль).
"""
import json, os, statistics, datetime, requests

# ---------- НАСТРОЙКИ ----------
WATCH = [  # что хочешь купить: точные названия как на маркете
    "★ Karambit | Doppler (Factory New)",
    "★ Sport Gloves | Vice (Field-Tested)",
]
CURRENCY = "EUR"
MIN_PRICE, MAX_PRICE, MIN_QTY = 20, 3000, 10  # фильтр предметов для индекса
SHORT, LONG = 7, 21        # окна скользящих средних (дни)
UP_DAYS_NEEDED = 5         # из последних 7 дней роста
REBOUND_PCT = 3.0          # отскок от минимума 14 дней, %
STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cs2_state.json")
# --------------------------------

def load():
    if os.path.exists(STATE_FILE):
        return json.load(open(STATE_FILE, encoding="utf-8"))
    return {"index": [], "last_prices": {}, "notified": False}

def fetch():
    r = requests.get(
        "https://api.skinport.com/v1/items",
        params={"app_id": 730, "currency": CURRENCY},
        headers={"Accept-Encoding": "br"}, timeout=60)
    r.raise_for_status()
    return r.json()

def send(text):
    print(text)
    t, c = os.getenv("TG_TOKEN"), os.getenv("TG_CHAT_ID")
    if t and c:
        requests.post(f"https://api.telegram.org/bot{t}/sendMessage",
                      data={"chat_id": c, "text": text}, timeout=30)

def sma(vals, n):
    return sum(vals[-n:]) / n

def main():
    st = load()
    items = fetch()
    prices = {i["market_hash_name"]: i["min_price"] for i in items
              if i.get("min_price") and i.get("quantity", 0) >= MIN_QTY
              and MIN_PRICE <= i["min_price"] <= MAX_PRICE}

    today = datetime.date.today().isoformat()
    prev = st["last_prices"]
    changes = [prices[k] / prev[k] - 1 for k in prices if k in prev and prev[k] > 0]
    last_idx = st["index"][-1]["v"] if st["index"] else 100.0
    ret = statistics.median(changes) if changes else 0.0
    new_idx = last_idx * (1 + ret)

    if st["index"] and st["index"][-1]["d"] == today:
        st["index"][-1]["v"] = new_idx  # повторный запуск в тот же день
    else:
        st["index"].append({"d": today, "v": new_idx})
    st["last_prices"] = prices

    vals = [x["v"] for x in st["index"]]
    print(f"{today}: индекс {new_idx:.2f} ({ret*100:+.2f}% за день), дней данных: {len(vals)}")

    if len(vals) >= LONG + 1:
        last8 = vals[-(SHORT + 1):]
        ups = sum(1 for a, b in zip(last8, last8[1:]) if b > a)
        low14 = min(vals[-14:])
        rebound = (vals[-1] / low14 - 1) * 100
        signal = sma(vals, SHORT) > sma(vals, LONG) and ups >= UP_DAYS_NEEDED and rebound >= REBOUND_PCT

        if signal and not st["notified"]:
            lines = ["📈 Рынок CS2 стабильно растёт!",
                     f"Индекс {vals[-1]:.2f}, отскок от минимума {rebound:.1f}%, рост {ups} из {SHORT} дней."]
            by_name = {i["market_hash_name"]: i for i in items}
            for w in WATCH:
                p = by_name.get(w, {}).get("min_price")
                lines.append(f"{w}: {p} {CURRENCY}" if p else f"{w}: нет в продаже")
            send("\n".join(lines))
            st["notified"] = True
        elif not signal and st["notified"] and sma(vals, SHORT) < sma(vals, LONG):
            send("📉 Рост сломался: тренд снова вниз. Следующий сигнал придёт при новом развороте.")
            st["notified"] = False

    json.dump(st, open(STATE_FILE, "w", encoding="utf-8"))

if __name__ == "__main__":
    main()
