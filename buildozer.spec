[app]
title = ZKTime Puantaj
package.name = zktimepuantaj
package.domain = org.zktime
source.dir = .
source.include_exts = py,png,jpg,kv,atlas
source.exclude_dirs = .github,bin,.buildozer,__pycache__
version = 1.0.0
requirements = python3,kivy==2.3.0,openpyxl,et_xmlfile,pyzk,sqlite3,openssl,pyjnius,android
orientation = portrait
fullscreen = 0
android.permissions = INTERNET,ACCESS_NETWORK_STATE,ACCESS_WIFI_STATE,WAKE_LOCK,FOREGROUND_SERVICE,FOREGROUND_SERVICE_DATA_SYNC,POST_NOTIFICATIONS,REQUEST_IGNORE_BATTERY_OPTIMIZATIONS
android.api = 33
android.minapi = 24
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
# Arka plan servisi: otomatik veri çekme + zamanlanmış e-posta raporları
# Sınıf adı: org.zktime.zktimepuantaj.ServiceZktime
services = zktime:service/main.py:foreground:sticky

[buildozer]
log_level = 2
warn_on_root = 1
