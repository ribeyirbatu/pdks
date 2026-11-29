# ZKTime Puantaj - Android (APK)

Masaüstü sürümüyle aynı çekirdek (cihaz okuma, puantaj hesabı, Excel, e-posta, zamanlayıcı) + Kivy tabanlı Türkçe mobil arayüz.

## APK nasıl alınır? (en kolay yol: GitHub, ücretsiz, bilgisayara kurulum yok)
1. github.com'da yeni bir depo (repository) açın, bu klasörün TÜM içeriğini yükleyin (`.github` klasörü dahil).
2. Depoda **Actions** sekmesi → **APK Olustur** → **Run workflow**. İlk derleme ~20-30 dk sürer.
3. Bitince çalıştırmanın altındaki **Artifacts → ZKTimePuantaj-apk** dosyasını indirin, zip'ten çıkan `.apk`'yı telefona kopyalayın.
4. Telefonda APK'ya dokunun → "Bu kaynaktan yüklemeye izin ver" → Yükle.

Alternatif: Linux/WSL'de `pip install buildozer` ardından bu klasörde `buildozer android debug` (APK `bin/` içine çıkar).

## PC'de önce denemek için
`pip install kivy openpyxl pyzk` → `python main.py` (Cihaz ekranında IP yerine `sim` yazarak test verisiyle deneyebilirsiniz).

## İlk kullanım (telefonda)
1. **E-posta** sekmesi: sağlayıcı seç, adres + *uygulama şifresi* → Kaydet → Test E-postası Gönder
2. **Cihaz** sekmesi: Cihaz Ekle (IP, port 4370) → dokun → Bağlantıyı Test Et
3. **Vardiya**: mesai saatleri ve toleranslar
4. **Otomasyon**: otomatik çekimi aç, "Rapor Görevi Ekle" ile gün/saat/alıcı belirle
5. **Panel**: "Servisi Başlat" ve "Pil kısıtlamasını kaldır"

## Mobilde bilmeniz gerekenler
- Cihaz ile telefon **aynı ağda** (Wi-Fi/LAN veya VPN) olmalı; mobil veriden yerel IP'ye ulaşılamaz.
- Android arka plan işlerini sınırlar. Servis "ön plan servisi" (bildirimli) olarak çalışır; yine de Samsung/Xiaomi/Huawei'de uygulamaya **pil kısıtlaması yok** ve **otomatik başlatma** izni verin.
- Telefon yeniden başlarsa uygulamayı bir kez açın (servis kendiliğinden kalkmaz).
- Rapor saatinde telefon kapalıysa, açılınca 180 dk içinde kaçırılan rapor gönderilir.
- Excel dosyası e-postaya ek olarak gider; telefona ayrıca kaydetme/paylaşma yok.
- Mobil sürümde Bölüm yönetimi ve bölüm filtresi yoktur.
- Gece yarısını aşan vardiyalar desteklenmez.

## Durum
Bu paket bir ortamda **derlenmeden ve telefonda denenmeden** hazırlandı. Çekirdek mantık (veri çekme, hesap, Excel, e-posta, zamanlama) masaüstü testlerinden geçti; Kivy arayüzü ve Android servisi ilk derlemede ufak düzeltme gerektirebilir.
Debug imzalı APK doğrudan kurulum içindir; Google Play için imzalama ve hedef API güncellemesi gerekir.
