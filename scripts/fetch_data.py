#!/usr/bin/env python3
"""Выгружает данные из API Yuvgo и пересобирает CSV для дашборда.

Нужны переменные окружения YUVGO_EMAIL и YUVGO_PASSWORD (read-only админ).
В CSV попадают только агрегаты: без имён, телефонов и номеров машин.
Покупатели тарифов обезличены порядковым номером внутри одной выгрузки.
"""
import csv, json, os, sys, urllib.request, datetime as dt
from collections import OrderedDict

API = os.environ.get("YUVGO_API", "https://app.yuvgo.uz/api")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
TZ = dt.timedelta(hours=5)  # Asia/Tashkent
START = dt.date(2026, 2, 6)

def req(path, body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(API + path, data=data, method="POST" if data else "GET")
    r.add_header("Content-Type", "application/json")
    if token:
        r.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(r, timeout=120) as resp:
        return json.loads(resp.read().decode())

def day(ts):
    if not ts:
        return None
    t = dt.datetime.fromisoformat(ts.replace("Z", ""))
    return (t + TZ).date().isoformat()

def paged(token, path, key, size):
    out, off = [], 0
    while True:
        j = req(f"{path}?limit={size}&offset={off}", token=token)
        a = j.get(key) or []
        out += a
        if len(a) < size:
            return out
        off += size

def clean(s):
    return str(s or "—").replace('"', "").replace("'", "").replace(",", " ").removeprefix("ООО").strip()

def main():
    email, pwd = os.environ.get("YUVGO_EMAIL"), os.environ.get("YUVGO_PASSWORD")
    if not email or not pwd:
        sys.exit("YUVGO_EMAIL / YUVGO_PASSWORD не заданы")
    token = req("/admin/auth/login", {"email": email, "password": pwd})["access_token"]

    users = req("/user/users?limit=10000&skip=0", token=token)
    subs = req("/subscription/subscriptions/all?limit=10000", token=token)
    pays = req("/mobile/payments/all?limit=10000", token=token)["payments"]
    visits = req("/visit/visits?limit=10000", token=token)
    trs = paged(token, "/self-admin/transactions", "transactions", 500)
    tops = paged(token, "/self-admin/topups", "topups", 100)

    cols = ["new_users", "topups_n", "topups_sum", "topups_bonus", "launches_n", "launches_sum",
            "launches_card_n", "launches_card_sum", "launches_balance_n", "launches_balance_sum",
            "plan_n", "plan_revenue", "plan_attempts", "gifted_subs", "visits_n"]
    D = {}
    def row(d):
        if d not in D:
            D[d] = {"date": d, **{c: 0 for c in cols}}
        return D[d]

    for u in users:
        row(day(u["created_at"]))["new_users"] += 1
    for t in tops:
        if t.get("status") == "completed":
            r = row(day(t["created_at"]))
            r["topups_n"] += 1; r["topups_sum"] += t["amount"]; r["topups_bonus"] += t.get("bonus") or 0

    P = OrderedDict()
    def prow(d, n):
        k = (d, n)
        if k not in P:
            P[k] = {"date": d, "partner": n, "sub_visits": 0, "launches_n": 0, "launches_sum": 0}
        return P[k]

    for t in trs:
        if t.get("status") != "success":
            continue
        d = day(t["created_at"]); r = row(d)
        r["launches_n"] += 1; r["launches_sum"] += t["amount"]
        if t.get("method") == "balance":
            r["launches_balance_n"] += 1; r["launches_balance_sum"] += t["amount"]
        else:
            r["launches_card_n"] += 1; r["launches_card_sum"] += t["amount"]
        p = prow(d, clean(t.get("partner_name") or t.get("location_name")))
        p["launches_n"] += 1; p["launches_sum"] += t["amount"]
    for v in visits:
        if v.get("status") == "completed":
            d = day(v["check_in_time"]); row(d)["visits_n"] += 1
            prow(d, clean(v.get("partner_name")))["sub_visits"] += 1

    PV, sales, buyer_ids = OrderedDict(), [], {}
    for p in pays:
        if not p.get("plan_name"):
            continue
        d = day(p["created_at"]); r = row(d); r["plan_attempts"] += 1
        prov = "ipakyuli" if p["provider"] == "ipak_yuli" else p["provider"]
        k = (d, prov)
        if k not in PV:
            PV[k] = {"date": d, "provider": prov, "attempts": 0, "success": 0, "success_sum": 0}
        PV[k]["attempts"] += 1
        if p["status"] == "success":
            PV[k]["success"] += 1; PV[k]["success_sum"] += p["amount"]
            r["plan_n"] += 1; r["plan_revenue"] += p["amount"]
            b = buyer_ids.setdefault(p.get("user_phone") or p["id"], "b%d" % (len(buyer_ids) + 1))
            sales.append({"date": d, "plan": " ".join(clean(p["plan_name"]).split()), "provider": prov, "amount": p["amount"], "buyer": b})

    ok = {(p.get("user_phone"), p["plan_name"], day(p["created_at"])[:7]) for p in pays if p.get("plan_name") and p["status"] == "success"}
    for s in subs:
        if s.get("status") == "pending" or not s.get("plan") or not s.get("user"):
            continue
        d = day(s["created_at"])
        if (s["user"].get("phone_number"), s["plan"]["name"], d[:7]) not in ok:
            row(d)["gifted_subs"] += 1

    today = (dt.datetime.utcnow() + TZ).date()
    x = min([dt.date.fromisoformat(k) for k in D if k] + [START])
    while x <= today:
        row(x.isoformat()); x += dt.timedelta(days=1)

    os.makedirs(OUT, exist_ok=True)
    def write(name, rows, fields):
        with open(os.path.join(OUT, name), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fields, lineterminator="\n"); w.writeheader(); w.writerows(rows)
    write("daily.csv", [D[k] for k in sorted(k for k in D if k)], ["date"] + cols)
    write("plan_sales.csv", sorted(sales, key=lambda r: r["date"]), ["date", "plan", "provider", "amount", "buyer"])
    write("providers_daily.csv", sorted(PV.values(), key=lambda r: r["date"]), ["date", "provider", "attempts", "success", "success_sum"])
    write("partners_daily.csv", sorted(P.values(), key=lambda r: r["date"]), ["date", "partner", "sub_visits", "launches_n", "launches_sum"])
    with open(os.path.join(OUT, "meta.json"), "w", encoding="utf-8") as f:
        json.dump({"updated_at": dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z"}, f)
    print("ok:", len(D), "days,", len(sales), "plan sales,", len(trs), "launches,", len(tops), "topups")

if __name__ == "__main__":
    main()
