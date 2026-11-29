# -*- coding: utf-8 -*-
"""ZKTime Puantaj - Android arayüzü (Kivy). Çekirdek modüller masaüstü sürümüyle aynıdır."""
import os
import threading
from datetime import datetime

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.checkbox import CheckBox
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.tabbedpanel import TabbedPanel, TabbedPanelItem
from kivy.uix.textinput import TextInput
from kivy.uix.togglebutton import ToggleButton

from . import core, engine, mailer, reports
from .db import DB, data_dir
from .device import make_device

GUN = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]


def parse_date(s):
    return datetime.strptime(s.strip(), "%d.%m.%Y").date()


# ------------------------------------------------------------ küçük bileşenler
class L(Label):
    """Satır kaydıran, yüksekliği içeriğe uyan etiket."""

    def __init__(self, **kw):
        kw.setdefault("halign", "left")
        kw.setdefault("valign", "middle")
        super().__init__(size_hint_y=None, **kw)
        self.bind(width=lambda *_: setattr(self, "text_size", (self.width, None)))
        self.bind(texture_size=lambda *_: setattr(self, "height", max(dp(30), self.texture_size[1] + dp(8))))


class RowBtn(Button):
    def __init__(self, **kw):
        super().__init__(size_hint_y=None, height=dp(64), halign="left", valign="middle",
                         background_color=(.22, .28, .36, 1), **kw)
        self.bind(width=lambda *_: setattr(self, "text_size", (self.width - dp(16), None)))


def scroll_list():
    sv = ScrollView()
    g = GridLayout(cols=1, spacing=dp(4), size_hint_y=None, padding=dp(4))
    g.bind(minimum_height=g.setter("height"))
    sv.add_widget(g)
    return sv, g


def info(msg, title="Bilgi"):
    box = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
    box.add_widget(L(text=str(msg)))
    b = Button(text="Tamam", size_hint_y=None, height=dp(44))
    box.add_widget(b)
    p = Popup(title=title, content=box, size_hint=(.88, .45))
    b.bind(on_release=p.dismiss)
    p.open()


def confirm(msg, yes_cb):
    box = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
    box.add_widget(L(text=msg))
    row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
    p = Popup(title="Onay", content=box, size_hint=(.88, .4))
    yes, no = Button(text="Evet"), Button(text="Hayır")
    yes.bind(on_release=lambda *_: (p.dismiss(), yes_cb()))
    no.bind(on_release=p.dismiss)
    row.add_widget(yes)
    row.add_widget(no)
    box.add_widget(row)
    p.open()


def action_menu(title, items):
    box = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(6))
    p = Popup(title=title, content=box, size_hint=(.85, None), height=dp(70 + 52 * (len(items) + 1)))
    for text, cb in items:
        b = Button(text=text, size_hint_y=None, height=dp(46))
        b.bind(on_release=lambda *_, cb=cb: (p.dismiss(), cb()))
        box.add_widget(b)
    c = Button(text="Kapat", size_hint_y=None, height=dp(46))
    c.bind(on_release=p.dismiss)
    box.add_widget(c)
    p.open()


class FormBox(GridLayout):
    """Alan listesinden otomatik form (masaüstündeki Form ile aynı alan tanımı)."""

    def __init__(self, fields, init=None, **kw):
        super().__init__(cols=1, size_hint_y=None, spacing=dp(4), padding=dp(6), **kw)
        self.bind(minimum_height=self.setter("height"))
        self.fields, self.w = fields, {}
        init = init or {}
        for f in fields:
            k, kind = f["key"], f.get("kind", "entry")
            val = init.get(k, f.get("default", ""))
            self.add_widget(L(text=f["label"], color=(.65, .8, 1, 1)))
            if kind == "check":
                w = CheckBox(active=bool(int(val or 0)), size_hint_y=None, height=dp(36))
            elif kind == "combo":
                if f.get("map"):
                    val = {b: a for a, b in f["map"].items()}.get(val, val)
                w = Spinner(text=val or (f["values"][0] if f["values"] else ""), values=f["values"],
                            size_hint_y=None, height=dp(44))
            elif kind == "days":
                sel = {x for x in str(val).split(",") if x != ""}
                w = BoxLayout(size_hint_y=None, height=dp(44))
                w.tg = []
                for d in range(7):
                    t = ToggleButton(text=GUN[d], state="down" if str(d) in sel else "normal")
                    w.tg.append(t)
                    w.add_widget(t)
            elif kind == "text":
                w = TextInput(text=str(val), multiline=True, size_hint_y=None, height=dp(90))
            else:
                w = TextInput(text=str(val), multiline=False, password=(kind == "password"),
                              size_hint_y=None, height=dp(44))
            self.w[k] = w
            self.add_widget(w)

    def values(self):
        out = {}
        for f in self.fields:
            k, kind, w = f["key"], f.get("kind", "entry"), self.w[f["key"]]
            if kind == "check":
                out[k] = int(w.active)
            elif kind == "days":
                out[k] = ",".join(str(d) for d, t in enumerate(w.tg) if t.state == "down")
            elif kind == "combo":
                out[k] = f["map"].get(w.text, w.text) if f.get("map") else w.text
            else:
                out[k] = w.text.strip()
        return out

    def missing(self):
        v = self.values()
        for f in self.fields:
            if f.get("required") and not v[f["key"]]:
                return f["label"]
        return None


def form_popup(title, fields, init, on_ok, extra=()):
    fb = FormBox(fields, init)
    sv = ScrollView()
    sv.add_widget(fb)
    box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(6))
    box.add_widget(sv)
    row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
    p = Popup(title=title, content=box, size_hint=(.96, .92))

    def save(*_):
        miss = fb.missing()
        if miss:
            return info(f"'{miss}' alanı zorunludur.")
        if on_ok(fb.values()) is not False:
            p.dismiss()
    b = Button(text="Kaydet")
    b.bind(on_release=save)
    row.add_widget(b)
    for text, cb in extra:
        eb = Button(text=text)
        eb.bind(on_release=lambda *_, cb=cb: (p.dismiss(), cb()))
        row.add_widget(eb)
    c = Button(text="İptal")
    c.bind(on_release=p.dismiss)
    row.add_widget(c)
    box.add_widget(row)
    p.open()
    return fb


def big_button(text, cb, **kw):
    b = Button(text=text, size_hint_y=None, height=dp(48), **kw)
    b.bind(on_release=lambda *_: cb())
    return b


# ------------------------------------------------------------------- uygulama
from kivy.app import App  # noqa: E402


class ZKApp(App):
    title = "ZKTime Puantaj"

    def build(self):
        Window.softinput_mode = "below_target"
        self.db = DB()
        self.logfile = os.path.join(data_dir(), "zktime.log")
        self.local_sched = None
        self.refreshers = []
        self.last = None
        self.tp = TabbedPanel(do_default_tab=False, tab_pos="bottom_mid", tab_width=dp(92))
        for name, fn in [("Panel", self.tab_panel), ("Cihaz", self.tab_devices), ("Personel", self.tab_emp),
                         ("Vardiya", self.tab_shifts), ("Tatil/İzin", self.tab_holidays),
                         ("Rapor", self.tab_reports), ("Otomasyon", self.tab_auto), ("E-posta", self.tab_mail)]:
            item = TabbedPanelItem(text=name)
            box = BoxLayout(orientation="vertical", padding=dp(6), spacing=dp(6))
            item.add_widget(box)
            self.tp.add_widget(item)
            fn(box)
        Clock.schedule_interval(self.tick_log, 3)
        return self.tp

    def on_start(self):
        try:
            from android.permissions import request_permissions
            request_permissions(["android.permission.POST_NOTIFICATIONS"])
        except Exception:
            pass
        self.refresh_all()
        if self.db.get("servis_acik") == "1":
            self.svc_start(silent=True)

    def on_pause(self):
        return True

    # ---- yardımcılar
    def log(self, msg):
        with open(self.logfile, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%d.%m.%Y %H:%M:%S}  {msg}\n")

    def bg(self, fn, *a, ok=None):
        def run():
            try:
                r = fn(*a)
            except Exception as e:  # noqa
                Clock.schedule_once(lambda dt, e=e: info(str(e), "Hata"))
                return
            if ok:
                Clock.schedule_once(lambda dt: ok(r))
        threading.Thread(target=run, daemon=True).start()

    def refresh_all(self, *_):
        for fn in self.refreshers:
            fn()

    def listing(self, box, rows_fn):
        sv, g = scroll_list()
        box.add_widget(sv)

        def refresh():
            g.clear_widgets()
            for w in rows_fn():
                g.add_widget(w)
        self.refreshers.append(refresh)
        return refresh

    # ---- PANEL
    def tab_panel(self, box):
        self.status = L(text="")
        box.add_widget(self.status)
        box.add_widget(big_button("Şimdi Veri Çek (tüm cihazlar)", self.collect_now))
        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
        row.add_widget(big_button("Servisi Başlat", self.svc_start))
        row.add_widget(big_button("Servisi Durdur", self.svc_stop))
        box.add_widget(row)
        box.add_widget(big_button("Pil kısıtlamasını kaldır (önerilir)", self.battery))
        sv = ScrollView()
        self.logl = L(text="", font_size=dp(11))
        sv.add_widget(self.logl)
        box.add_widget(sv)
        self.refreshers.append(self.update_status)

    def update_status(self):
        c = lambda sql: self.db.q(sql)[0][0]  # noqa: E731
        run = "ÇALIŞIYOR" if self.db.get("servis_acik") == "1" else "durdu"
        self.status.text = (f"Aktif cihaz: {c('SELECT COUNT(*) FROM devices WHERE aktif=1')}   "
                            f"Personel: {c('SELECT COUNT(*) FROM employees WHERE aktif=1')}\n"
                            f"Toplam kayıt: {c('SELECT COUNT(*) FROM logs')}   "
                            f"Aktif rapor görevi: {c('SELECT COUNT(*) FROM schedules WHERE aktif=1')}\n"
                            f"Arka plan servisi: {run}")

    def tick_log(self, dt):
        try:
            with open(self.logfile, encoding="utf-8") as f:
                self.logl.text = "".join(f.readlines()[-60:])
        except OSError:
            pass
        self.update_status()

    def collect_now(self):
        self.log("Veri çekimi başladı…")
        self.bg(core.collect_all, self.db, self.log, ok=lambda r: (self.refresh_all(),
                info(f"{r[0]} yeni kayıt eklendi, {r[1]} cihazda hata oluştu.")))

    def svc_start(self, silent=False):
        try:
            from jnius import autoclass
            act = autoclass("org.kivy.android.PythonActivity").mActivity
            cls = autoclass(act.getPackageName() + ".ServiceZktime")
            cls.start(act, "")
        except ImportError:   # PC'de test: servis yerine uygulama içi iş parçacığı
            if not self.local_sched or not self.local_sched.is_alive():
                self.local_sched = core.Scheduler(self.db, self.log)
                self.local_sched.start()
        except Exception as e:  # noqa
            return None if silent else info(f"Servis başlatılamadı: {e}", "Hata")
        self.db.set("servis_acik", "1")
        self.update_status()

    def svc_stop(self):
        try:
            from jnius import autoclass
            act = autoclass("org.kivy.android.PythonActivity").mActivity
            autoclass(act.getPackageName() + ".ServiceZktime").stop(act)
        except ImportError:
            if self.local_sched:
                self.local_sched.stop()
        except Exception as e:  # noqa
            info(f"Servis durdurulamadı: {e}", "Hata")
        self.db.set("servis_acik", "0")
        self.update_status()

    def battery(self):
        try:
            from jnius import autoclass
            Intent = autoclass("android.content.Intent")
            Settings = autoclass("android.provider.Settings")
            autoclass("org.kivy.android.PythonActivity").mActivity.startActivity(
                Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
        except Exception:
            info("Ayarlar > Uygulamalar > ZKTime Puantaj > Pil > 'Kısıtlama yok' seçeneğini işaretleyin.")

    # ---- CİHAZLAR
    DEV_FIELDS = [
        {"key": "ad", "label": "Cihaz adı", "required": True},
        {"key": "ip", "label": "IP adresi ('sim' = test cihazı)", "required": True},
        {"key": "port", "label": "Port", "default": "4370"},
        {"key": "sifre", "label": "İletişim anahtarı", "default": "0"},
        {"key": "aktif", "label": "Aktif", "kind": "check", "default": 1}]

    def tab_devices(self, box):
        box.add_widget(big_button("Cihaz Ekle", self.dev_add))

        def rows():
            out = []
            for r in self.db.q("SELECT * FROM devices ORDER BY ad"):
                b = RowBtn(text=f"{r['ad']}{'' if r['aktif'] else '  (pasif)'}\n"
                                f"{r['ip']}:{r['port']}   Son çekim: {r['son_cekim'] or '-'}")
                b.bind(on_release=lambda *_, r=r: self.dev_menu(r))
                out.append(b)
            return out
        self.listing(box, rows)

    def _dev_save(self, d, i=None):
        v = (d["ad"], d["ip"], int(d["port"] or 4370), int(d["sifre"] or 0), d["aktif"])
        if i:
            self.db.x("UPDATE devices SET ad=?,ip=?,port=?,sifre=?,aktif=? WHERE id=?", v + (i,))
        else:
            self.db.x("INSERT INTO devices(ad,ip,port,sifre,aktif) VALUES(?,?,?,?,?)", v)
        self.refresh_all()

    def dev_add(self):
        form_popup("Cihaz Ekle", self.DEV_FIELDS, None, self._dev_save)

    def dev_menu(self, r):
        def test():
            self.bg(lambda: make_device(r).test(), ok=lambda x: info(f"Bağlantı başarılı:\n{x}"))

        def collect():
            self.bg(core.collect_device, self.db, r, self.log,
                    ok=lambda n: (self.refresh_all(), info(f"{n} yeni kayıt eklendi.")))

        def sync():
            self.bg(lambda: make_device(r).sync_time(), ok=lambda x: info("Cihaz saati eşitlendi."))

        def edit():
            form_popup("Cihazı Düzenle", self.DEV_FIELDS, {k: str(v) for k, v in dict(r).items()},
                       lambda d: self._dev_save(d, r["id"]))

        def delete():
            confirm("Cihaz silinsin mi? (Kayıtlar silinmez)",
                    lambda: (self.db.x("DELETE FROM devices WHERE id=?", (r["id"],)), self.refresh_all()))
        action_menu(r["ad"], [("Bağlantıyı Test Et", test), ("Bu Cihazdan Veri Çek", collect),
                              ("Cihaz Saatini Eşitle", sync), ("Düzenle", edit), ("Sil", delete)])

    # ---- PERSONEL
    def _emp_fields(self):
        sh = {r["ad"]: str(r["id"]) for r in self.db.q("SELECT * FROM shifts ORDER BY ad")}
        return [{"key": "pin", "label": "Sicil No (cihazdaki ID)", "required": True},
                {"key": "ad", "label": "Ad Soyad", "required": True},
                {"key": "vardiya_id", "label": "Vardiya", "kind": "combo", "values": list(sh), "map": sh},
                {"key": "email", "label": "E-posta"},
                {"key": "aktif", "label": "Aktif", "kind": "check", "default": 1}]

    def tab_emp(self, box):
        box.add_widget(big_button("Personel Ekle", lambda: form_popup(
            "Personel Ekle", self._emp_fields(), None, lambda d: self._emp_save(d))))

        def rows():
            out = []
            for r in self.db.q("SELECT e.*, COALESCE(s.ad,'(varsayılan vardiya)') v FROM employees e "
                               "LEFT JOIN shifts s ON s.id=e.vardiya_id ORDER BY e.ad"):
                b = RowBtn(text=f"{r['ad']}  (Sicil {r['pin']}){'' if r['aktif'] else '  (pasif)'}\n{r['v']}")
                b.bind(on_release=lambda *_, r=r: self.emp_menu(r))
                out.append(b)
            return out
        self.listing(box, rows)

    def _emp_save(self, d, i=None):
        v = (d["pin"], d["ad"], d["vardiya_id"] or None, d["email"], d["aktif"])
        try:
            if i:
                self.db.x("UPDATE employees SET pin=?,ad=?,vardiya_id=?,email=?,aktif=? WHERE id=?", v + (i,))
            else:
                self.db.x("INSERT INTO employees(pin,ad,vardiya_id,email,aktif) VALUES(?,?,?,?,?)", v)
        except Exception as e:  # noqa
            info(str(e), "Hata")
            return False
        self.refresh_all()

    def emp_menu(self, r):
        init = {k: ("" if v is None else str(v)) for k, v in dict(r).items()}
        delete = lambda: confirm("Personel silinsin mi? (Geçmiş kayıtlar durur)",  # noqa: E731
                                 lambda: (self.db.x("DELETE FROM employees WHERE id=?", (r["id"],)), self.refresh_all()))
        form_popup("Personeli Düzenle", self._emp_fields(), init, lambda d: self._emp_save(d, r["id"]),
                   extra=[("Sil", delete)])

    # ---- VARDİYA
    SH_FIELDS = [
        {"key": "ad", "label": "Vardiya adı", "required": True},
        {"key": "baslangic", "label": "Başlangıç (SS:DD)", "default": "08:00", "required": True},
        {"key": "bitis", "label": "Bitiş (SS:DD)", "default": "17:00", "required": True},
        {"key": "gec_tol", "label": "Geç kalma toleransı (dk)", "default": "10"},
        {"key": "erken_tol", "label": "Erken çıkış toleransı (dk)", "default": "10"},
        {"key": "hafta_sonu", "label": "Haftalık tatil günleri", "kind": "days", "default": "5,6"}]

    def _sh_save(self, d, i=None):
        try:
            datetime.strptime(d["baslangic"], "%H:%M")
            datetime.strptime(d["bitis"], "%H:%M")
            v = (d["ad"], d["baslangic"], d["bitis"], int(d["gec_tol"] or 0), int(d["erken_tol"] or 0), d["hafta_sonu"])
        except ValueError:
            info("Saat biçimi SS:DD (örn. 08:30), tolerans sayı olmalıdır.", "Hata")
            return False
        if i:
            self.db.x("UPDATE shifts SET ad=?,baslangic=?,bitis=?,gec_tol=?,erken_tol=?,hafta_sonu=? WHERE id=?", v + (i,))
        else:
            self.db.x("INSERT INTO shifts(ad,baslangic,bitis,gec_tol,erken_tol,hafta_sonu) VALUES(?,?,?,?,?,?)", v)
        self.refresh_all()

    def tab_shifts(self, box):
        box.add_widget(big_button("Vardiya Ekle", lambda: form_popup("Vardiya Ekle", self.SH_FIELDS, None, self._sh_save)))

        def rows():
            out = []
            for r in self.db.q("SELECT * FROM shifts ORDER BY ad"):
                tatil = ", ".join(GUN[int(x)] for x in r["hafta_sonu"].split(",") if x.strip().isdigit())
                b = RowBtn(text=f"{r['ad']}   {r['baslangic']} - {r['bitis']}\n"
                                f"Tolerans: geç {r['gec_tol']} dk / erken {r['erken_tol']} dk   Tatil: {tatil}")
                b.bind(on_release=lambda *_, r=r: self.sh_menu(r))
                out.append(b)
            return out
        self.listing(box, rows)

    def sh_menu(self, r):
        def delete():
            if len(self.db.q("SELECT 1 FROM shifts")) < 2:
                return info("En az bir vardiya kalmalıdır.")
            self.db.x("UPDATE employees SET vardiya_id=NULL WHERE vardiya_id=?", (r["id"],))
            self.db.x("DELETE FROM shifts WHERE id=?", (r["id"],))
            self.refresh_all()
        form_popup("Vardiyayı Düzenle", self.SH_FIELDS, {k: str(v) for k, v in dict(r).items()},
                   lambda d: self._sh_save(d, r["id"]), extra=[("Sil", lambda: confirm("Silinsin mi?", delete))])

    # ---- TATİL / İZİN
    def tab_holidays(self, box):
        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
        row.add_widget(big_button("Tatil Ekle", self.hol_add))
        row.add_widget(big_button("İzin Ekle", self.lv_add))
        box.add_widget(row)

        def rows():
            out = []
            for r in self.db.q("SELECT * FROM holidays ORDER BY tarih DESC"):
                b = RowBtn(text=f"[Tatil]  {datetime.strptime(r['tarih'], '%Y-%m-%d'):%d.%m.%Y}   {r['ad']}")
                b.bind(on_release=lambda *_, r=r: confirm("Silinsin mi?", lambda: (
                    self.db.x("DELETE FROM holidays WHERE id=?", (r["id"],)), self.refresh_all())))
                out.append(b)
            for r in self.db.q("SELECT l.*, COALESCE(e.ad,l.pin) ad FROM leaves l LEFT JOIN employees e "
                               "ON e.pin=l.pin ORDER BY l.bas DESC"):
                f = lambda s: datetime.strptime(s, "%Y-%m-%d").strftime("%d.%m.%Y")  # noqa: E731
                b = RowBtn(text=f"[İzin]  {r['ad']}\n{f(r['bas'])} - {f(r['bit'])}   {r['tur']}")
                b.bind(on_release=lambda *_, r=r: confirm("Silinsin mi?", lambda: (
                    self.db.x("DELETE FROM leaves WHERE id=?", (r["id"],)), self.refresh_all())))
                out.append(b)
            return out
        self.listing(box, rows)

    def hol_add(self):
        def ok(d):
            try:
                iso = parse_date(d["t"]).isoformat()
            except ValueError:
                info("Tarih biçimi GG.AA.YYYY olmalı.", "Hata")
                return False
            self.db.x("INSERT OR REPLACE INTO holidays(tarih,ad) VALUES(?,?)", (iso, d["ad"]))
            self.refresh_all()
        form_popup("Tatil Günü Ekle", [{"key": "t", "label": "Tarih (GG.AA.YYYY)", "required": True},
                                       {"key": "ad", "label": "Açıklama"}], None, ok)

    def lv_add(self):
        emps = {f"{r['pin']} - {r['ad']}": r["pin"] for r in self.db.q("SELECT pin, ad FROM employees ORDER BY ad")}
        if not emps:
            return info("Önce cihazdan veri çekin veya personel ekleyin.")

        def ok(d):
            try:
                b, e = parse_date(d["bas"]), parse_date(d["bit"])
            except ValueError:
                info("Tarih biçimi GG.AA.YYYY olmalı.", "Hata")
                return False
            self.db.x("INSERT INTO leaves(pin,bas,bit,tur) VALUES(?,?,?,?)", (d["pin"], b.isoformat(), e.isoformat(), d["tur"]))
            self.refresh_all()
        form_popup("İzin Ekle", [
            {"key": "pin", "label": "Personel", "kind": "combo", "values": list(emps), "map": emps},
            {"key": "bas", "label": "Başlangıç (GG.AA.YYYY)", "required": True},
            {"key": "bit", "label": "Bitiş (GG.AA.YYYY)", "required": True},
            {"key": "tur", "label": "Tür", "kind": "combo", "default": "Yıllık İzin",
             "values": ["Yıllık İzin", "Raporlu", "Ücretsiz İzin", "Görevli", "Mazeret İzni"]}], None, ok)

    # ---- RAPOR
    def tab_reports(self, box):
        self.rp_donem = Spinner(text="Dün", values=list(reports.DONEMLER.values()), size_hint_y=None, height=dp(44))
        self.rp_tur = Spinner(text=reports.RAPOR_TURLERI["tam"], values=list(reports.RAPOR_TURLERI.values()),
                              size_hint_y=None, height=dp(44))
        box.add_widget(self.rp_donem)
        box.add_widget(self.rp_tur)
        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
        row.add_widget(big_button("Hesapla", self.rp_calc))
        row.add_widget(big_button("E-posta ile Gönder", self.rp_mail))
        box.add_widget(row)
        self.rp_sum = L(text="")
        box.add_widget(self.rp_sum)
        sv, self.rp_grid = scroll_list()
        box.add_widget(sv)

    def _rp_args(self):
        inv = {v: k for k, v in reports.DONEMLER.items()}
        d1, d2 = reports.period_range(inv[self.rp_donem.text])
        return d1, d2, {v: k for k, v in reports.RAPOR_TURLERI.items()}[self.rp_tur.text]

    def rp_calc(self):
        d1, d2, _ = self._rp_args()
        rows = engine.calculate(self.db, d1, d2)
        work = [r for r in rows if r["durum"] not in ("Hafta Sonu", "Resmi Tatil")]
        self.rp_sum.text = (f"{d1:%d.%m.%Y} - {d2:%d.%m.%Y}\nGelen: {sum(1 for r in work if r['giris'])}   "
                            f"Devamsız: {sum(1 for r in work if r['durum'].startswith('Devamsız'))}   "
                            f"Geç: {sum(1 for r in work if r['gec'])}   Erken: {sum(1 for r in work if r['erken'])}   "
                            f"Eksik: {sum(1 for r in work if r['durum'] == 'Eksik Kayıt')}")
        self.rp_grid.clear_widgets()
        for r in [r for r in rows if r["istisna"]][:300]:
            self.rp_grid.add_widget(L(text=f"{r['ad']}  -  {r['tarih']:%d.%m}  {r['durum']}   "
                                           f"{r['giris'] or '--'} / {r['cikis'] or '--'}"))

    def rp_mail(self):
        d1, d2, tur = self._rp_args()

        def ok(d):
            to = d["to"]
            self.db.set("son_alici", to)

            def job():
                rows, path, html = core.make_report(self.db, d1, d2, tur)
                mailer.send_mail(self.db, to, f"Puantaj Raporu - {d1:%d.%m.%Y}-{d2:%d.%m.%Y}", html, [path])
            self.bg(job, ok=lambda x: info("Rapor e-postası gönderildi."))
        form_popup("E-posta ile Gönder", [{"key": "to", "label": "Alıcı(lar) - virgülle ayırın", "kind": "text",
                                           "required": True, "default": self.db.get("son_alici", "")}], None, ok)

    # ---- OTOMASYON
    AUTO_FIELDS = [
        {"key": "otomatik_cek", "label": "Cihazlardan otomatik veri çek", "kind": "check"},
        {"key": "otomatik_cek_dk", "label": "Çekim aralığı (dakika)"},
        {"key": "cihazdan_sil", "label": "Çekimden sonra cihazdaki kayıtları sil", "kind": "check"},
        {"key": "rapor_oncesi_cek", "label": "Rapordan önce güncel veriyi çek", "kind": "check"},
        {"key": "gecikme_penceresi_dk", "label": "Kaçırılan raporu en geç şu kadar dk içinde gönder"}]

    def tab_auto(self, box):
        sv = ScrollView()
        outer = GridLayout(cols=1, size_hint_y=None, spacing=dp(6))
        outer.bind(minimum_height=outer.setter("height"))
        sv.add_widget(outer)
        box.add_widget(sv)
        self.auto_fb = FormBox(self.AUTO_FIELDS, {f["key"]: self.db.get(f["key"]) for f in self.AUTO_FIELDS})
        outer.add_widget(self.auto_fb)
        outer.add_widget(big_button("Ayarları Kaydet", self.save_auto))
        outer.add_widget(L(text="Zamanlanmış E-posta Raporları", color=(.65, .8, 1, 1)))
        outer.add_widget(big_button("Rapor Görevi Ekle", lambda: form_popup(
            "Rapor Görevi Ekle", self._job_fields(), None, self._job_save)))
        jobs = GridLayout(cols=1, size_hint_y=None, spacing=dp(4))
        jobs.bind(minimum_height=jobs.setter("height"))
        outer.add_widget(jobs)

        def refresh():
            jobs.clear_widgets()
            for r in self.db.q("SELECT * FROM schedules ORDER BY saat"):
                gun = ", ".join(GUN[int(x)] for x in r["gunler"].split(",") if x.strip().isdigit())
                b = RowBtn(text=f"{r['ad']}   {r['saat']}{'' if r['aktif'] else '  (pasif)'}\n"
                                f"{gun}  |  {reports.DONEMLER.get(r['donem'], r['donem'])}  |  Son: {r['son_calisma'] or '-'}")
                b.bind(on_release=lambda *_, r=r: self.job_menu(r))
                jobs.add_widget(b)
        self.refreshers.append(refresh)

    def save_auto(self):
        v = self.auto_fb.values()
        try:
            v["otomatik_cek_dk"] = max(1, int(v["otomatik_cek_dk"]))
            v["gecikme_penceresi_dk"] = max(0, int(v["gecikme_penceresi_dk"]))
        except ValueError:
            return info("Dakika alanları sayı olmalıdır.", "Hata")
        for k, x in v.items():
            self.db.set(k, x)
        info("Ayarlar kaydedildi. (Servis çalışıyorsa bir sonraki turda geçerli olur.)")

    def _job_fields(self):
        return [
            {"key": "ad", "label": "Görev adı", "required": True, "default": "Günlük Puantaj"},
            {"key": "saat", "label": "Gönderim saati (SS:DD)", "default": "09:00", "required": True},
            {"key": "gunler", "label": "Çalışacağı günler", "kind": "days", "default": "0,1,2,3,4"},
            {"key": "donem", "label": "Rapor dönemi", "kind": "combo", "values": list(reports.DONEMLER.values()),
             "map": {v: k for k, v in reports.DONEMLER.items()}, "default": "dun"},
            {"key": "rapor", "label": "Rapor türü", "kind": "combo", "values": list(reports.RAPOR_TURLERI.values()),
             "map": {v: k for k, v in reports.RAPOR_TURLERI.items()}, "default": "tam"},
            {"key": "alicilar", "label": "Alıcılar (virgülle ayırın)", "kind": "text", "required": True},
            {"key": "aktif", "label": "Aktif", "kind": "check", "default": 1}]

    def _job_save(self, d, i=None):
        try:
            datetime.strptime(d["saat"], "%H:%M")
        except ValueError:
            info("Saat biçimi SS:DD olmalıdır (örn. 18:30).", "Hata")
            return False
        if not mailer.parse_recipients(d["alicilar"]):
            info("Geçerli bir e-posta adresi girin.", "Hata")
            return False
        v = (d["ad"], d["saat"], d["gunler"], d["donem"], d["rapor"], d["alicilar"], d["aktif"])
        if i:
            self.db.x("UPDATE schedules SET ad=?,saat=?,gunler=?,donem=?,rapor=?,alicilar=?,aktif=? WHERE id=?", v + (i,))
        else:
            self.db.x("INSERT INTO schedules(ad,saat,gunler,donem,rapor,alicilar,aktif) VALUES(?,?,?,?,?,?,?)", v)
        self.refresh_all()

    def job_menu(self, r):
        init = {k: str(v) for k, v in dict(r).items()}

        def run():
            self.bg(core.run_job, self.db, r, self.log,
                    ok=lambda ok_: (self.refresh_all(), info("Rapor gönderildi." if ok_ else "Gönderim başarısız. Günlüğe bakın.")))
        action_menu(r["ad"], [
            ("Düzenle", lambda: form_popup("Görevi Düzenle", self._job_fields(), init, lambda d: self._job_save(d, r["id"]))),
            ("Şimdi Gönder (test)", run),
            ("Sil", lambda: confirm("Görev silinsin mi?", lambda: (
                self.db.x("DELETE FROM schedules WHERE id=?", (r["id"],)), self.refresh_all())))])

    # ---- E-POSTA
    def tab_mail(self, box):
        sv = ScrollView()
        outer = GridLayout(cols=1, size_hint_y=None, spacing=dp(6))
        outer.bind(minimum_height=outer.setter("height"))
        sv.add_widget(outer)
        box.add_widget(sv)
        fields = [
            {"key": "smtp_preset", "label": "Sağlayıcı", "kind": "combo", "values": list(mailer.PRESETS)},
            {"key": "smtp_host", "label": "SMTP sunucu"}, {"key": "smtp_port", "label": "Port"},
            {"key": "smtp_guvenlik", "label": "Güvenlik", "kind": "combo", "values": ["ssl", "starttls", "none"]},
            {"key": "smtp_user", "label": "E-posta (kullanıcı)"},
            {"key": "smtp_pass", "label": "Şifre / Uygulama şifresi", "kind": "password"},
            {"key": "gonderen_adi", "label": "Gönderen adı"}]
        init = {f["key"]: self.db.get(f["key"]) for f in fields}
        init["smtp_pass"] = mailer.dec_pass(init["smtp_pass"])
        self.mail_fb = FormBox(fields, init)
        self.mail_fb.w["smtp_preset"].bind(text=self.mail_preset)
        outer.add_widget(self.mail_fb)
        outer.add_widget(L(color=(1, .7, .3, 1), text=(
            "Not: Gmail, Yandex ve Hotmail/Outlook normal şifreyle girişe izin vermez. 2 adımlı doğrulamayı "
            "açıp 'Uygulama Şifresi' oluşturun ve buraya onu yazın.")))
        outer.add_widget(big_button("Kaydet", self.mail_save))
        outer.add_widget(big_button("Test E-postası Gönder", self.mail_test))

    def mail_preset(self, _w, text):
        host, port, sec = mailer.PRESETS[text]
        if host:
            self.mail_fb.w["smtp_host"].text = host
        self.mail_fb.w["smtp_port"].text = str(port)
        self.mail_fb.w["smtp_guvenlik"].text = sec

    def mail_save(self):
        for k, v in self.mail_fb.values().items():
            self.db.set(k, mailer.enc_pass(v) if k == "smtp_pass" else v)
        info("E-posta ayarları kaydedildi.")

    def mail_test(self):
        self.mail_save()
        to = self.db.get("smtp_user")
        self.bg(lambda: mailer.send_mail(self.db, to, "ZKTime Puantaj - Test",
                                         "<h3>Test başarılı</h3><p>E-posta ayarlarınız çalışıyor.</p>"),
                ok=lambda r: info(f"Test e-postası gönderildi: {to}"))
