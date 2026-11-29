# -*- coding: utf-8 -*-
"""SQLite veritabanı katmanı (orijinal Access/att2000.mdb yerine)."""
import os
import sqlite3
import threading


def data_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~/.local/share")
    p = os.path.join(base, "ZKTimeTR")
    os.makedirs(p, exist_ok=True)
    return p


SCHEMA = """
CREATE TABLE IF NOT EXISTS devices(
  id INTEGER PRIMARY KEY, ad TEXT, ip TEXT, port INTEGER DEFAULT 4370,
  sifre INTEGER DEFAULT 0, aktif INTEGER DEFAULT 1, son_cekim TEXT);
CREATE TABLE IF NOT EXISTS departments(id INTEGER PRIMARY KEY, ad TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS shifts(
  id INTEGER PRIMARY KEY, ad TEXT, baslangic TEXT, bitis TEXT,
  gec_tol INTEGER DEFAULT 10, erken_tol INTEGER DEFAULT 10,
  hafta_sonu TEXT DEFAULT '5,6');
CREATE TABLE IF NOT EXISTS employees(
  id INTEGER PRIMARY KEY, pin TEXT UNIQUE, ad TEXT, bolum_id INTEGER,
  vardiya_id INTEGER, aktif INTEGER DEFAULT 1, email TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS logs(
  id INTEGER PRIMARY KEY, pin TEXT, zaman TEXT, durum INTEGER DEFAULT 0,
  cihaz_id INTEGER, UNIQUE(pin, zaman, cihaz_id));
CREATE INDEX IF NOT EXISTS ix_logs_z ON logs(zaman);
CREATE TABLE IF NOT EXISTS holidays(id INTEGER PRIMARY KEY, tarih TEXT UNIQUE, ad TEXT);
CREATE TABLE IF NOT EXISTS leaves(
  id INTEGER PRIMARY KEY, pin TEXT, bas TEXT, bit TEXT, tur TEXT);
CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS schedules(
  id INTEGER PRIMARY KEY, ad TEXT, saat TEXT, gunler TEXT DEFAULT '0,1,2,3,4',
  donem TEXT DEFAULT 'dun', rapor TEXT DEFAULT 'tam', alicilar TEXT DEFAULT '',
  aktif INTEGER DEFAULT 1, son_calisma TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS report_log(
  id INTEGER PRIMARY KEY, zaman TEXT, ad TEXT, sonuc TEXT, mesaj TEXT);
"""

DEFAULTS = {
    "smtp_preset": "Gmail", "smtp_host": "smtp.gmail.com", "smtp_port": "465",
    "smtp_guvenlik": "ssl", "smtp_user": "", "smtp_pass": "",
    "gonderen_adi": "ZKTime Puantaj",
    "otomatik_cek": "0", "otomatik_cek_dk": "30", "cihazdan_sil": "0",
    "rapor_oncesi_cek": "1", "gecikme_penceresi_dk": "180",
    "min_aralik_dk": "5", "mesai_esik_dk": "30", "devamsiz_gec_dk": "0",
}


class DB:
    def __init__(self, path=None):
        self.path = path or os.path.join(data_dir(), "zktime_tr.db")
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self.lock:
            self.conn.executescript(SCHEMA)
            self.conn.commit()
        self._seed()

    def _seed(self):
        if not self.q("SELECT 1 FROM shifts LIMIT 1"):
            self.x("INSERT INTO shifts(ad,baslangic,bitis) VALUES('Standart Mesai','08:00','17:00')")
        for k, v in DEFAULTS.items():
            self.x("INSERT OR IGNORE INTO settings(k,v) VALUES(?,?)", (k, v))

    def q(self, sql, args=()):
        with self.lock:
            return self.conn.execute(sql, args).fetchall()

    def x(self, sql, args=()):
        with self.lock:
            cur = self.conn.execute(sql, args)
            self.conn.commit()
            return cur

    def get(self, key, default=""):
        r = self.q("SELECT v FROM settings WHERE k=?", (key,))
        return r[0][0] if r else default

    def set(self, key, val):
        self.x("INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
               (key, str(val)))
