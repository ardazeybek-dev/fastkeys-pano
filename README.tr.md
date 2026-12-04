# FastKeys Prompt Panosu

FastKeys Metin Genişletici girişlerini (tetikleyici + numaralı menü seçenekleri) masa matı düzeninde
gösteren Windows panosu. Tıklayınca kopyalar, yazdıkça süzer; promptlar düz bir metin dosyasından okunur.
Ayrıca FastKeys veri dosyasını (.fdb) okuyup Metin Genişletici bölümünü yeni bir sekme düzeniyle yazabilir.

## Kurulum ve çalıştırma

Python 3.13, Windows 10/11 (WebView2 Runtime gerekir).

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\pythonw FastKeysPanosu.py
```

Testler: `.venv\Scripts\python -m pytest -q`

Paketleme (PyInstaller onedir, `dist\FastKeysPanosu.zip` + `dist\FastKeysPanosu_Kaynak.zip`):

```
.venv\Scripts\python paketle.py                     # örnek promptlarla
.venv\Scripts\python paketle.py --fdb DOSYA.fdb     # ilk açılış promptları bir FastKeys dosyasından
```

Ortam değişkeni gerekmez. Kullanıcı dosyaları programın yanında oluşur (yazılamıyorsa
`%APPDATA%\FastKeys Panosu`): `promptlar.txt`, `ayarlar.json`, `kayitlar\gunluk.txt`.

## Klasör yapısı

```
FastKeysPanosu.py        giriş noktası
paketle.py               exe + zip üretimi
pano/uygulama.py         pencere, ayarlar, dosya izleme, arayüz köprüsü
pano/windows.py          tek kopya, konum doğrulama, DPI, Başlangıç kısayolu okuma, pano (clipboard)
pano/veri.py             prompt dosyası okuyucu
pano/fdb.py              FastKeys .fdb okuyucu / Metin Genişletici yazıcı
pano/gruplama.py         girişleri menü gruplarında toplayan plan ve denetimleri
pano/varsayilan_promptlar.txt   ilk açılışta kopyalanan örnek
arayuz/                  HTML/CSS/JS arayüz (Windows yazı tipleri: Segoe UI, Cascadia Mono/Consolas)
belgeler/                pakette exe'nin yanına giden kullanıcı belgeleri
testler/                 pytest
```

## Tuzaklar

- Exe uzun bir klasör yolunda (~170+ karakter) açılmıyor → DLL'ler yüklenemiyor → paketi kısa bir yola açın.
- pywebview pencere özelliği (`on_top` vb.) arayüz iş parçacığı dışından atanınca pencere kilitleniyor → `form.Invoke` ile pencerenin kendi iş parçacığında atayın.
- FastKeys sekme adındaki tek `&` görünmüyor (`Yazım _Özet`) → Windows kısayol harfi sayıyor → dosyaya `&&` yazın (`pano/fdb.py` yapıyor).
- FastKeys içerik alanı ~8.190 karakterde metni kesiyor → bir grubun toplamını 7.800'ün altında tutun (`denetle` bakıyor).
- İmzasız exe kendini Windows açılışına yazınca (Run kaydı ya da Başlangıç .lnk) Defender exe'yi siliyor (`Persistence.A!ml`, `Bearfoos.A!ml`) → program açılış kaydı yazmaz; Başlangıç klasörünü açar, kısayolu kullanıcı koyar. İnternetten inen imzasız exe her açılışta "Yayımcı doğrulanamadı" diye sorar (açılışta başlatmayı da durdurur) → exe'de Özellikler → "Engellemeyi Kaldır" (BENİ OKU'da yazıyor).
