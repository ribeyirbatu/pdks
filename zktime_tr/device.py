# -*- coding: utf-8 -*-
"""ZKTeco cihaz iletişimi.

Gerçek cihazlar için 'pyzk' kütüphanesi kullanılır (TCP/IP, varsayılan port 4370).
IP alanına 'sim' yazılırsa cihaz olmadan test için sahte veri üretilir.
"""
import random
from datetime import datetime, timedelta


class DeviceError(Exception):
    pass


class ZKDevice:
    def __init__(self, ip, port=4370, password=0, timeout=15):
        self.ip, self.port, self.password, self.timeout = ip, int(port or 4370), int(password or 0), timeout

    def _connect(self):
        try:
            from zk import ZK
        except ImportError:
            raise DeviceError("'pyzk' kütüphanesi kurulu değil (pip install pyzk)")
        zk = ZK(self.ip, port=self.port, timeout=self.timeout,
                password=self.password, force_udp=False, ommit_ping=True)
        try:
            return zk.connect()
        except Exception as e:  # noqa
            raise DeviceError(f"{self.ip}:{self.port} bağlantı hatası: {e}")

    def test(self):
        c = self._connect()
        try:
            return {"seri_no": c.get_serialnumber(), "firmware": c.get_firmware_version(),
                    "kullanici": len(c.get_users())}
        finally:
            c.disconnect()

    def fetch(self):
        """(loglar, kullanıcılar) döndürür. loglar: [(pin, datetime, durum)]"""
        c = self._connect()
        try:
            c.disable_device()
            users = [(str(u.user_id), u.name or "") for u in c.get_users()]
            logs = [(str(a.user_id), a.timestamp, int(a.status or 0)) for a in c.get_attendance()]
            c.enable_device()
            return logs, users
        except Exception as e:  # noqa
            raise DeviceError(f"Veri okuma hatası: {e}")
        finally:
            try:
                c.disconnect()
            except Exception:
                pass

    def clear_logs(self):
        c = self._connect()
        try:
            c.clear_attendance()
        finally:
            c.disconnect()

    def sync_time(self):
        c = self._connect()
        try:
            c.set_time(datetime.now())
        finally:
            c.disconnect()


class SimDevice:
    """Test amaçlı sahte cihaz: son 10 gün için rastgele giriş/çıkış üretir."""

    def __init__(self, *a, **k):
        pass

    def test(self):
        return {"seri_no": "SIM-0001", "firmware": "simülasyon", "kullanici": 6}

    def fetch(self):
        rnd = random.Random(42)
        users = [(str(i), n) for i, n in enumerate(
            ["Ahmet Yılmaz", "Ayşe Demir", "Mehmet Kaya", "Fatma Çelik", "Ali Şahin", "Zeynep Arslan"], 1)]
        logs = []
        today = datetime.now().replace(second=0, microsecond=0)
        for back in range(10, -1, -1):
            day = today - timedelta(days=back)
            if day.weekday() >= 5:
                continue
            for pin, _ in users:
                if rnd.random() < 0.08:        # devamsız
                    continue
                gir = day.replace(hour=8, minute=0) + timedelta(minutes=rnd.randint(-15, 45))
                cik = day.replace(hour=17, minute=0) + timedelta(minutes=rnd.randint(-40, 90))
                if back == 0 and cik > datetime.now():
                    cik = None
                logs.append((pin, gir, 0))
                if cik and rnd.random() > 0.05:
                    logs.append((pin, cik, 1))
        return logs, users

    def clear_logs(self):
        pass

    def sync_time(self):
        pass


def make_device(row):
    if str(row["ip"]).strip().lower() == "sim":
        return SimDevice()
    return ZKDevice(row["ip"], row["port"], row["sifre"])
