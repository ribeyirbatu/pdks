# -*- coding: utf-8 -*-
"""Puantaj hesaplama: geç kalma, erken çıkış, fazla mesai, devamsızlık."""
from collections import defaultdict
from datetime import date, datetime, timedelta

GUNLER = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]


def fmt_dk(m):
    m = int(m or 0)
    if m <= 0:
        return ""
    return f"{m // 60}s {m % 60:02d}dk" if m >= 60 else f"{m}dk"


def _t(s):
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def _mins(dt):
    return dt.hour * 60 + dt.minute


def calculate(db, d1: date, d2: date, bolum_id=None, pin=None):
    """[d1, d2] aralığı için her personel/gün satırı üretir."""
    min_aralik = int(db.get("min_aralik_dk", "5") or 5)
    mesai_esik = int(db.get("mesai_esik_dk", "30") or 30)
    devamsiz_gec = int(db.get("devamsiz_gec_dk", "0") or 0)

    shifts = {r["id"]: r for r in db.q("SELECT * FROM shifts")}
    if not shifts:
        return []
    default_shift = shifts[min(shifts)]

    sql = ("SELECT e.*, COALESCE(d.ad,'') bolum FROM employees e "
           "LEFT JOIN departments d ON d.id=e.bolum_id WHERE e.aktif=1")
    args = []
    if bolum_id:
        sql += " AND e.bolum_id=?"
        args.append(bolum_id)
    if pin:
        sql += " AND e.pin=?"
        args.append(pin)
    emps = db.q(sql + " ORDER BY d.ad, e.ad", args)

    logs = defaultdict(list)
    for r in db.q("SELECT pin, zaman FROM logs WHERE zaman>=? AND zaman<? ORDER BY zaman",
                  (d1.isoformat(), (d2 + timedelta(days=1)).isoformat())):
        dt = datetime.strptime(r["zaman"], "%Y-%m-%d %H:%M:%S")
        logs[(r["pin"], dt.date())].append(dt)

    holidays = {r["tarih"]: r["ad"] for r in db.q("SELECT tarih, ad FROM holidays")}
    leaves = db.q("SELECT * FROM leaves")

    def leave_for(p, day):
        iso = day.isoformat()
        for lv in leaves:
            if lv["pin"] == p and lv["bas"] <= iso <= lv["bit"]:
                return lv["tur"] or "İzin"
        return None

    rows = []
    for e in emps:
        sh = shifts.get(e["vardiya_id"], default_shift)
        weekend = {int(x) for x in (sh["hafta_sonu"] or "").split(",") if x.strip().isdigit()}
        start, end = _t(sh["baslangic"]), _t(sh["bitis"])
        day = d1
        while day <= d2:
            row = {"pin": e["pin"], "ad": e["ad"], "bolum": e["bolum"], "tarih": day,
                   "gun": GUNLER[day.weekday()], "vardiya": f"{sh['baslangic']}-{sh['bitis']}",
                   "giris": "", "cikis": "", "gec": 0, "erken": 0, "mesai": 0,
                   "calisma": 0, "durum": "Normal", "istisna": False}
            # çok yakın basımları ele (kılavuz: en kısa zaman aralığı kuralı)
            punches = []
            for dt in logs.get((e["pin"], day), []):
                if not punches or (dt - punches[-1]).total_seconds() >= min_aralik * 60:
                    punches.append(dt)

            lv = leave_for(e["pin"], day)
            if lv:
                row["durum"] = lv
            elif day.isoformat() in holidays:
                row["durum"] = "Resmi Tatil"
            elif day.weekday() in weekend:
                row["durum"] = "Hafta Sonu"

            off_day = row["durum"] != "Normal"
            if punches:
                row["giris"] = punches[0].strftime("%H:%M")
                if len(punches) >= 2:
                    row["cikis"] = punches[-1].strftime("%H:%M")
                    row["calisma"] = int((punches[-1] - punches[0]).total_seconds() // 60)
                if not off_day:
                    gec = _mins(punches[0]) - start
                    row["gec"] = gec if gec > sh["gec_tol"] else 0
                    if len(punches) >= 2:
                        erken = end - _mins(punches[-1])
                        row["erken"] = erken if erken > sh["erken_tol"] else 0
                        fazla = _mins(punches[-1]) - end
                        row["mesai"] = fazla if fazla >= mesai_esik else 0
                    else:
                        row["durum"] = "Eksik Kayıt"
                    if row["durum"] == "Normal":
                        if devamsiz_gec and row["gec"] >= devamsiz_gec:
                            row["durum"] = "Devamsız (Aşırı Geç)"
                        elif row["gec"] and row["erken"]:
                            row["durum"] = "Geç + Erken Çıkış"
                        elif row["gec"]:
                            row["durum"] = "Geç Kaldı"
                        elif row["erken"]:
                            row["durum"] = "Erken Çıktı"
                else:
                    row["mesai"] = row["calisma"] if row["calisma"] else 0
            elif not off_day and day <= date.today():
                row["durum"] = "Devamsız"

            row["istisna"] = row["durum"] in (
                "Devamsız", "Geç Kaldı", "Erken Çıktı", "Geç + Erken Çıkış",
                "Eksik Kayıt", "Devamsız (Aşırı Geç)")
            rows.append(row)
            day += timedelta(days=1)
    return rows


def summarize(rows):
    """Personel bazlı dönem özeti."""
    out = {}
    for r in rows:
        s = out.setdefault(r["pin"], {
            "pin": r["pin"], "ad": r["ad"], "bolum": r["bolum"], "gelinen": 0,
            "devamsiz": 0, "gec_gun": 0, "gec_dk": 0, "erken_dk": 0,
            "eksik": 0, "mesai_dk": 0, "calisma_dk": 0})
        if r["giris"]:
            s["gelinen"] += 1
        if r["durum"].startswith("Devamsız"):
            s["devamsiz"] += 1
        if r["gec"]:
            s["gec_gun"] += 1
        if r["durum"] == "Eksik Kayıt":
            s["eksik"] += 1
        s["gec_dk"] += r["gec"]
        s["erken_dk"] += r["erken"]
        s["mesai_dk"] += r["mesai"]
        s["calisma_dk"] += r["calisma"]
    return list(out.values())
