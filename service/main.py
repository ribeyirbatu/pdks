# -*- coding: utf-8 -*-
"""Android ön plan servisi: otomatik veri çekme + zamanlanmış e-posta raporları."""
import os
import sys
import time
from datetime import datetime

# Uygulama ile servis aynı veri klasörünü kullanır
os.environ["APPDATA"] = os.environ.get("ANDROID_PRIVATE", os.path.expanduser("~"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from zktime_tr import core  # noqa: E402
from zktime_tr.db import DB, data_dir  # noqa: E402


def wake_lock():
    """CPU'nun uyku moduna girip zamanlayıcıyı dondurmasını engeller."""
    try:
        from jnius import autoclass
        Ctx = autoclass("android.content.Context")
        act = autoclass("org.kivy.android.PythonService").mService
        pm = act.getSystemService(Ctx.POWER_SERVICE)
        wl = pm.newWakeLock(1, "ZKTime:servis")  # 1 = PARTIAL_WAKE_LOCK
        wl.acquire()
        return wl
    except Exception:
        return None


def main():
    logfile = os.path.join(data_dir(), "zktime.log")

    def log(msg):
        with open(logfile, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%d.%m.%Y %H:%M:%S}  {msg}\n")

    wake_lock()
    db = DB()
    sch = core.Scheduler(db, log)
    sch.start()
    while sch.is_alive():
        time.sleep(5)


if __name__ == "__main__":
    main()
