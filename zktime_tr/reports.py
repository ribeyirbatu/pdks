# -*- coding: utf-8 -*-
"""Excel ve e-posta gövdesi (HTML) rapor üretimi."""
import os
from datetime import date, timedelta
from html import escape

from . import engine
from .db import data_dir

DONEMLER = {
    "dun": "Dün", "bugun": "Bugün", "bu_hafta": "Bu Hafta", "gecen_hafta": "Geçen Hafta",
    "bu_ay": "Bu Ay", "gecen_ay": "Geçen Ay",
}
RAPOR_TURLERI = {
    "tam": "Tam Rapor (tüm sayfalar)", "gunluk": "Günlük Devam Çizelgesi",
    "istisna": "Sadece İstisnalar (geç/erken/devamsız)", "ozet": "Personel Dönem Özeti",
}


def period_range(name, today=None):
    t = today or date.today()
    if name == "dun":
        return t - timedelta(days=1), t - timedelta(days=1)
    if name == "bugun":
        return t, t
    if name == "bu_hafta":
        m = t - timedelta(days=t.weekday())
        return m, m + timedelta(days=6)
    if name == "gecen_hafta":
        m = t - timedelta(days=t.weekday() + 7)
        return m, m + timedelta(days=6)
    if name == "bu_ay":
        a = t.replace(day=1)
        nxt = (a + timedelta(days=32)).replace(day=1)
        return a, nxt - timedelta(days=1)
    if name == "gecen_ay":
        son = t.replace(day=1) - timedelta(days=1)
        return son.replace(day=1), son
    return t, t


def _tr(d):
    return d.strftime("%d.%m.%Y")


def build_excel(rows, d1, d2, tur="tam", path=None):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    path = path or os.path.join(data_dir(), "raporlar", f"puantaj_{d1:%Y%m%d}_{d2:%Y%m%d}.xlsx")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    wb = Workbook()
    wb.remove(wb.active)
    head_fill = PatternFill("solid", fgColor="1F4E78")
    red = PatternFill("solid", fgColor="FDE9E7")

    def sheet(title, headers, data, highlight_col=None):
        ws = wb.create_sheet(title)
        ws.append([f"{title}  ({_tr(d1)} - {_tr(d2)})"])
        ws["A1"].font = Font(bold=True, size=13)
        ws.append(headers)
        for c in ws[2]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = head_fill
            c.alignment = Alignment(horizontal="center")
        for rec, flag in data:
            ws.append(rec)
            if flag:
                for c in ws[ws.max_row]:
                    c.fill = red
        for i, h in enumerate(headers, 1):
            width = max([len(str(h))] + [len(str(r[0][i - 1])) for r in data] or [8])
            ws.column_dimensions[get_column_letter(i)].width = min(width + 3, 34)
        ws.freeze_panes = "A3"

    if tur in ("tam", "gunluk"):
        sheet("Günlük Çizelge",
              ["Sicil", "Ad Soyad", "Bölüm", "Tarih", "Gün", "Vardiya", "Giriş", "Çıkış",
               "Geç (dk)", "Erken (dk)", "Fazla Mesai (dk)", "Çalışma", "Durum"],
              [([r["pin"], r["ad"], r["bolum"], _tr(r["tarih"]), r["gun"], r["vardiya"],
                 r["giris"], r["cikis"], r["gec"] or "", r["erken"] or "", r["mesai"] or "",
                 engine.fmt_dk(r["calisma"]), r["durum"]], r["istisna"]) for r in rows])
    if tur in ("tam", "istisna"):
        ex = [r for r in rows if r["istisna"]]
        sheet("İstisnalar",
              ["Sicil", "Ad Soyad", "Bölüm", "Tarih", "Giriş", "Çıkış", "Geç (dk)", "Erken (dk)", "Durum"],
              [([r["pin"], r["ad"], r["bolum"], _tr(r["tarih"]), r["giris"], r["cikis"],
                 r["gec"] or "", r["erken"] or "", r["durum"]], False) for r in ex])
    if tur in ("tam", "ozet"):
        sheet("Personel Özeti",
              ["Sicil", "Ad Soyad", "Bölüm", "Gelinen Gün", "Devamsız Gün", "Geç Kalınan Gün",
               "Toplam Geç", "Toplam Erken", "Eksik Kayıt", "Fazla Mesai", "Toplam Çalışma"],
              [([s["pin"], s["ad"], s["bolum"], s["gelinen"], s["devamsiz"], s["gec_gun"],
                 engine.fmt_dk(s["gec_dk"]), engine.fmt_dk(s["erken_dk"]), s["eksik"],
                 engine.fmt_dk(s["mesai_dk"]), engine.fmt_dk(s["calisma_dk"])], s["devamsiz"] > 0)
               for s in engine.summarize(rows)])
    wb.save(path)
    return path


def build_html(rows, d1, d2, baslik="Puantaj Raporu", max_satir=40):
    work = [r for r in rows if r["durum"] not in ("Hafta Sonu", "Resmi Tatil")]
    gelen = sum(1 for r in work if r["giris"])
    devamsiz = sum(1 for r in work if r["durum"].startswith("Devamsız"))
    gec = sum(1 for r in work if r["gec"])
    erken = sum(1 for r in work if r["erken"])
    eksik = sum(1 for r in work if r["durum"] == "Eksik Kayıt")
    mesai = sum(r["mesai"] for r in rows)
    tarih = _tr(d1) if d1 == d2 else f"{_tr(d1)} - {_tr(d2)}"

    def card(t, v, color):
        return (f'<td style="padding:10px 16px;background:#f4f6f8;border-radius:6px;text-align:center">'
                f'<div style="font-size:22px;font-weight:bold;color:{color}">{v}</div>'
                f'<div style="font-size:12px;color:#555">{t}</div></td><td width="8"></td>')

    ex = [r for r in rows if r["istisna"]][:max_satir]
    trs = "".join(
        f'<tr><td>{escape(r["ad"])}</td><td>{escape(r["bolum"])}</td><td>{_tr(r["tarih"])}</td>'
        f'<td>{r["giris"]}</td><td>{r["cikis"]}</td><td>{escape(r["durum"])}</td></tr>' for r in ex)
    tablo = ("<table border='0' cellpadding='6' cellspacing='0' style='border-collapse:collapse;"
             "font-size:13px;width:100%' >"
             "<tr style='background:#1F4E78;color:#fff'><th align=left>Personel</th><th align=left>Bölüm</th>"
             "<th align=left>Tarih</th><th align=left>Giriş</th><th align=left>Çıkış</th>"
             f"<th align=left>Durum</th></tr>{trs}</table>") if ex else "<p>İstisna kaydı yok. ✔</p>"
    kalan = len([r for r in rows if r["istisna"]]) - len(ex)
    ek = f"<p style='color:#777'>… ve {kalan} kayıt daha (Excel ekinde).</p>" if kalan > 0 else ""
    return f"""<html><body style="font-family:Segoe UI,Arial,sans-serif;color:#222">
<h2 style="margin-bottom:2px">{escape(baslik)}</h2>
<div style="color:#666;margin-bottom:14px">Dönem: {tarih}</div>
<table cellspacing="0"><tr>{card('Gelen (kayıt)', gelen, '#1b7f3b')}{card('Devamsız', devamsiz, '#c0392b')}
{card('Geç Kalan', gec, '#d68910')}{card('Erken Çıkan', erken, '#d68910')}
{card('Eksik Kayıt', eksik, '#7f8c8d')}{card('Fazla Mesai', engine.fmt_dk(mesai) or '0', '#1F4E78')}</tr></table>
<h3>İstisnalar</h3>{tablo}{ek}
<p style="color:#999;font-size:11px;margin-top:20px">Bu e-posta ZKTime Puantaj (Türkçe) tarafından otomatik gönderilmiştir.</p>
</body></html>"""
