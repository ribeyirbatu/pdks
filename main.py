# -*- coding: utf-8 -*-
import os

# Android'de veriler uygulamanın özel klasöründe tutulur (servis de aynı klasörü kullanır)
os.environ["APPDATA"] = os.environ.get("ANDROID_PRIVATE") or os.path.join(os.path.expanduser("~"), ".zktime")

from zktime_tr.mobile import ZKApp  # noqa: E402

if __name__ == "__main__":
    ZKApp().run()
