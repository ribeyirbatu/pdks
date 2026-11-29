# -*- coding: utf-8 -*-
"""Arayüzden bağımsız iş mantığı: veri çekme, rapor üretme/gönderme, zamanlayıcı."""
import threading
import time
import traceback
from datetime import date, datetime, timedelta

from . import engine, mailer, reports
from .device import DeviceError, make_device


# --------------------------------------------------------------- veri çekme
def collect_device(db, dev, log=print):
    """Tek cihazdan kayıt ve kullanıcı çeker. Yeni eklenen kayıt sayısını döndürür."""
    d = make_device(dev)
    logs, users = d.fetch()
    with db.lock:
        c = db.conn
        for pin, ad in users:
            c.execute("INSERT OR IGNORE INTO employees(pin, ad) VALUES(?,?)", (pin, ad or f"Personel {pin}"))
            if ad:
                c.execute("UPDATE employees SET ad=? WHERE pin=? AND (ad IS NULL OR ad LIKE 'Personel %')", (ad, pin))
        before = c.total_changes
        c.executemany(
            "INSERT OR IGNORE INTO logs(pin, zaman, durum, cihaz_id) VALUES(?,?,?,?)",
            [(p, t.strftime("%Y-%m-%d %H:%M:%S"), s, dev["id"]) for p, t, s in logs])
        yeni = c.total_changes - before
        for p in {p for p, _, _ in logs}:
            c.execute("INSERT OR IGNORE INTO employees(pin, ad) VALUES(?,?)", (p, f"Personel {p}"))
        c.execute("UPDATE devices SET son_cekim=? WHERE id=?",
                  (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), dev["id"]))
        c.commit()
    if db.get("cihazdan_sil") == "1" and logs:
        d.clear_logs()
        log(f"[{dev['ad']}] Cihazdaki kayıtlar silindi.")
    log(f"[{dev['ad']}] {len(logs)} kayıt okundu, {yeni} yeni kayıt eklendi.")
    return yeni


def collect_all(db, log=print):
    toplam, hata = 0, 0
    for dev in db.q("SELECT * FROM devices WHERE aktif=1"):
        try:
            toplam += collect_device(db, dev, log)
        except (DeviceError, Exception) as e:  # noqa
            hata += 1
            log(f"[{dev['ad']}] HATA: {e}")
    return toplam, hata


# ------------------------------------------------------------------ rapor
def make_report(db, d1, d2, tur="tam", bolum_id=None):
    rows = engine.calculate(db, d1, d2, bolum_id=bolum_id)
    path = reports.build_excel(rows, d1, d2, tur)
    html = reports.build_html(rows, d1, d2)
    return rows, path, html


def run_job(db, job, log=print, collect_first=None):
    """Bir zamanlanmış rapor görevini çalıştırır: (isteğe bağlı) veri çek → hesapla → e-posta."""
    ad = job["ad"]
    try:
        if collect_first is None:
            collect_first = db.get("rapor_oncesi_cek") == "1"
        if collect_first:
            collect_all(db, log)
        d1, d2 = reports.period_range(job["donem"])
        rows, path, html = make_report(db, d1, d2, job["rapor"])
        tarih = d1.strftime("%d.%m.%Y") if d1 == d2 else f"{d1:%d.%m.%Y}-{d2:%d.%m.%Y}"
        rcpt = mailer.send_mail(db, job["alicilar"], f"Puantaj Raporu - {tarih}", html, [path])
        msg = f"{len(rcpt)} alıcıya gönderildi ({', '.join(rcpt)})"
        sonuc = "BAŞARILI"
    except Exception as e:  # noqa
        sonuc, msg = "HATA", str(e)
        log(traceback.format_exc(limit=2))
    db.x("INSERT INTO report_log(zaman, ad, sonuc, mesaj) VALUES(?,?,?,?)",
         (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), ad, sonuc, msg))
    if sonuc == "BAŞARILI":
        db.x("UPDATE schedules SET son_calisma=? WHERE id=?", (date.today().isoformat(), job["id"]))
    log(f"[Rapor: {ad}] {sonuc} - {msg}")
    return sonuc == "BAŞARILI"


# ------------------------------------------------------------ zamanlayıcı
class Scheduler(threading.Thread):
    """Arka planda çalışır: periyodik veri çekimi + belirlenen saatlerde rapor e-postası.

    Bilgisayar rapor saatinde kapalı/uykudaysa, açıldığında 'gecikme penceresi'
    (varsayılan 180 dk) içinde kaçırılan raporu otomatik gönderir.
    """

    def __init__(self, db, log=print):
        super().__init__(daemon=True)
        self.db, self.log = db, log
        self._halt = threading.Event()
        self._last_collect = 0.0
        self._failed = {}        # job_id -> son deneme zamanı (hata durumunda 10 dk sonra tekrar)

    def stop(self):
        self._halt.set()

    def run(self):
        self.log("Zamanlayıcı başlatıldı.")
        while not self._halt.wait(20):
            try:
                self.tick()
            except Exception as e:  # noqa
                self.log(f"Zamanlayıcı hatası: {e}")
        self.log("Zamanlayıcı durduruldu.")

    def tick(self, now=None):
        now = now or datetime.now()
        db = self.db
        # 1) periyodik otomatik veri çekimi
        if db.get("otomatik_cek") == "1":
            dk = max(1, int(db.get("otomatik_cek_dk") or 30))
            if time.time() - self._last_collect >= dk * 60:
                self._last_collect = time.time()
                self.log("Otomatik veri çekimi başladı…")
                collect_all(db, self.log)
        # 2) rapor görevleri
        pencere = int(db.get("gecikme_penceresi_dk") or 180)
        for job in db.q("SELECT * FROM schedules WHERE aktif=1"):
            gunler = {int(x) for x in job["gunler"].split(",") if x.strip().isdigit()}
            if now.weekday() not in gunler or job["son_calisma"] == now.date().isoformat():
                continue
            h, m = map(int, job["saat"].split(":"))
            hedef = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if not (hedef <= now <= hedef + timedelta(minutes=pencere)):
                continue
            son = self._failed.get(job["id"])
            if son and (now - son) < timedelta(minutes=10):
                continue
            self.log(f"Zamanı geldi: '{job['ad']}' raporu hazırlanıyor…")
            if not run_job(db, job, self.log):
                self._failed[job["id"]] = now
