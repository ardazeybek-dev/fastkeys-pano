"""Pano penceresi: prompt dosyasını izler, arayüze verir, pencere ayarlarını hatırlar."""

from __future__ import annotations

import ctypes
import json
import logging
import os
import subprocess
import sys
import threading
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import windows as w
from .veri import dosyayi_ayristir, metni_coz, sozluge

BASLIK = "FastKeys Panosu"
UYGULAMA_KIMLIGI = "FastKeys Panosu"          # AppData klasör adı
MUTEX_ADI = "Local\\FastKeysPanosu.TekKopya"
PROMPT_DOSYASI = "promptlar.txt"
AYAR_DOSYASI = "ayarlar.json"
VARSAYILAN_AYARLAR = {"konum": None, "buyutulmus": False, "ustte": True,
                      "kopyalayinca_gizle": False, "olcek": 1}

log = logging.getLogger("pano")


# ---------------------------------------------------------------- yollar
def _donmus() -> bool:
    return bool(getattr(sys, "frozen", False))


def kaynak_klasoru() -> Path:
    """Programla birlikte gelen dosyalar (arayüz, örnek prompt dosyası)."""
    return Path(sys._MEIPASS) if _donmus() else Path(__file__).resolve().parent.parent


def program_klasoru() -> Path:
    """Exe'nin bulunduğu klasör. Çalışma klasörüne güvenme (açılışta başka yer olabilir)."""
    return Path(sys.executable).resolve().parent if _donmus() else Path(__file__).resolve().parent.parent


def veri_klasoru() -> Path:
    """Prompt dosyası ve ayarlar exe'nin yanında; oraya yazılamıyorsa kullanıcının AppData klasöründe."""
    klasor = program_klasoru()
    deneme = klasor / ".yazma-denemesi"
    try:
        deneme.write_text("", encoding="utf-8")
        deneme.unlink()
        return klasor
    except OSError:
        yedek = Path(os.environ.get("APPDATA", str(Path.home()))) / UYGULAMA_KIMLIGI
        yedek.mkdir(parents=True, exist_ok=True)
        return yedek


def gunlugu_kur(klasor: Path) -> None:
    if log.handlers:
        return
    try:
        (klasor / "kayitlar").mkdir(exist_ok=True)
        isleyici = RotatingFileHandler(klasor / "kayitlar" / "gunluk.txt", maxBytes=300_000,
                                       backupCount=1, encoding="utf-8")
    except OSError:
        return
    isleyici.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(isleyici)
    log.setLevel(logging.INFO)


# ---------------------------------------------------------------- ayarlar
OLCEK_ARALIGI = (0.7, 2.0)


def _ayar_degeri(ad: str, deger):
    """Dosyadan okunan değer kullanılabilirse onu (ölçek sınıra çekilerek), değilse None döndürür.
    Elle bozulmuş ayarlar.json pencereyi kaybettirmesin, yazıyı okunmaz yapmasın."""
    if ad == "konum":
        gecerli = isinstance(deger, list) and len(deger) == 4 and all(type(s) is int for s in deger)
        return deger if gecerli else None
    if ad == "olcek":
        if type(deger) not in (int, float):
            return None
        return max(OLCEK_ARALIGI[0], min(OLCEK_ARALIGI[1], deger))
    if ad in VARSAYILAN_AYARLAR:
        return deger if type(deger) is bool else None
    return None


class Ayarlar:
    def __init__(self, yol: Path):
        self.yol = yol
        self.deger = dict(VARSAYILAN_AYARLAR)
        try:
            okunan = json.loads(yol.read_text(encoding="utf-8"))
            if isinstance(okunan, dict):
                for ad, deger in okunan.items():
                    deger = _ayar_degeri(ad, deger)
                    if deger is not None:
                        self.deger[ad] = deger
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as hata:  # elle bozulmuş/yarım dosya: program hatası değil
            log.warning("Ayar dosyası okunamadı, varsayılanlar kullanılıyor: %s", hata)
        self._kilit = threading.Lock()

    def __getitem__(self, ad):
        return self.deger[ad]

    def kaydet(self, **degisen) -> None:
        with self._kilit:
            self.deger.update(degisen)
            gecici = self.yol.with_suffix(".tmp")
            try:
                gecici.write_text(json.dumps(self.deger, ensure_ascii=False, indent=2), encoding="utf-8")
                os.replace(gecici, self.yol)
            except OSError:
                log.exception("Ayarlar kaydedilemedi")


# ---------------------------------------------------------------- prompt dosyası
class PromptDosyasi:
    """Dosyayı okur; bozuksa son düzgün hâli korur. Değişiklikleri izler."""

    def __init__(self, yol: Path, varsayilan: Path):
        self.yol = yol
        self.varsayilan = varsayilan
        self.son_iyi: dict | None = None
        self._iz = None

    def yoksa_olustur(self) -> None:
        if not self.yol.exists():
            self.yol.write_bytes(self.varsayilan.read_bytes())

    def _iz_al(self):
        st = self.yol.stat()
        return st.st_mtime_ns, st.st_size

    def oku(self) -> dict:
        """Arayüze gidecek yapı: sekmeler + kullanıcıya gösterilecek uyarılar."""
        try:
            self._iz = self._iz_al()
            ham = self.yol.read_bytes()
        except FileNotFoundError:
            return self._sorunlu([f"Prompt dosyası ({self.yol.name}) bulunamadı. Silindiyse panoyu kapatıp "
                                  "yeniden açın; örnek dosya yeniden oluşturulur."])
        except OSError:
            log.exception("Prompt dosyası okunamadı")
            return self._sorunlu([f"Prompt dosyası ({self.yol.name}) şu an açılamadı; başka bir program "
                                  "kullanıyor olabilir. Kaydedince pano yeniden dener."])

        sonuc = dosyayi_ayristir(metni_coz(ham))
        if sonuc.bos:
            return self._sorunlu(sonuc.uyarilar)
        veri = sozluge(sonuc)
        self.son_iyi = veri
        if sonuc.uyarilar:
            veri = dict(veri, uyarilar=self._baslikli(sonuc.uyarilar))
        return veri

    def _baslikli(self, uyarilar: list[str], eski: bool = False) -> list[str]:
        bas = f"Prompt dosyasında ({self.yol.name}) düzeltilmesi gereken yer var:"
        son = ("Şu an son düzgün okunan hâli gösteriliyor. " if eski else "") + \
              "Dosyayı düzeltip kaydedince pano kendiliğinden yenilenir."
        return [bas] + [f"  • {u}" for u in uyarilar] + [son]

    def _sorunlu(self, uyarilar: list[str]) -> dict:
        if self.son_iyi:
            return dict(self.son_iyi, uyarilar=self._baslikli(uyarilar, eski=True))
        return {"sekmeler": [], "uyarilar": self._baslikli(uyarilar)}

    def degisti_mi(self) -> bool:
        """Dosya değiştiyse ve yazımı bittiyse (boyut/zaman 300 ms sabit kaldıysa) True."""
        try:
            iz = self._iz_al()
        except FileNotFoundError:
            if self._iz == "yok":
                return False
            self._iz = "yok"  # silindiğini bir kez bildir
            return True
        except OSError:
            return False  # kilitli: sonraki turda yeniden dene
        if iz == self._iz:
            return False
        time.sleep(0.3)
        try:
            return self._iz_al() == iz
        except OSError:
            return False


# ---------------------------------------------------------------- arayüz köprüsü
class Uygulama:
    def __init__(self):
        self.veri_klasoru = veri_klasoru()
        gunlugu_kur(self.veri_klasoru)
        self.ayarlar = Ayarlar(self.veri_klasoru / AYAR_DOSYASI)
        self.dosya = PromptDosyasi(self.veri_klasoru / PROMPT_DOSYASI,
                                   kaynak_klasoru() / "pano" / "varsayilan_promptlar.txt")
        try:
            self.dosya.yoksa_olustur()
        except OSError:
            log.exception("Örnek prompt dosyası oluşturulamadı")
        self.pencere = None
        self.hwnd = None
        self.tam_ekranda = False
        self._kayit_zamanlayici = None
        self.hazir_oldu = threading.Event()

    # ------------------------------------------------ Windows ile başlat
    @staticmethod
    def _bizim_mi(hedef: str, argumanlar: str) -> bool:
        """Kısayol bu programı mı açıyor? (Kaynaktan çalışırken: pythonw ... FastKeysPanosu.py)"""
        if _donmus():
            return os.path.normcase(hedef) == os.path.normcase(sys.executable)
        return os.path.normcase(str(program_klasoru() / "FastKeysPanosu.py")) in os.path.normcase(argumanlar)

    def _acilis_kisayollari(self) -> list[Path]:
        try:
            return w.acilis_kisayollari(self._bizim_mi)
        except OSError:
            log.exception("Başlangıç klasörü okunamadı")
            return []

    def acilis_durumu(self) -> bool:
        return bool(self._acilis_kisayollari())

    def _acilis_talimati(self) -> None:
        """Başlangıç klasörünü ve exe'yi seçili gösteren klasörü açar, ne yapılacağını anlatır."""
        os.startfile(w.baslangic_klasoru())
        hedef = sys.executable if _donmus() else program_klasoru() / "FastKeysPanosu.py"
        subprocess.Popen(f'explorer /select,"{hedef}"')  # liste verilirse tırnak yanlış yere girer
        ad = Path(hedef).name
        threading.Thread(target=w.bilgi_kutusu, daemon=True, args=(BASLIK, (
            "Bilgisayar açılınca panonun kendiliğinden açılması için (bir kez yapmanız yeterli):\n\n"
            f"1. Açılan iki klasörden birinde {ad} seçili duruyor.\n"
            "2. Onu farenin SAĞ tuşuyla basılı tutup diğer klasöre (Başlangıç) sürükleyip bırakın.\n"
            "3. Açılan menüden \"Burada kısayol oluştur\" seçeneğini seçin.\n\n"
            "Vazgeçerseniz panodaki düğmeye yeniden basın ya da Başlangıç klasöründeki kısayolu silin."))).start()

    # ------------------------------------------------ JS'in çağırdıkları
    def baslangic(self):
        ayarlar = dict(self.ayarlar.deger)
        ayarlar["acilista"] = self.acilis_durumu()
        return {"ayarlar": ayarlar, "veri": self.dosya.oku()}

    def hazir(self):
        """İlk çizim bitti: pencereyi kaydedilen yerine koy ve göster (beyaz parlama olmasın).
        'Her zaman üstte' pencere kurulurken verildi; burada yeniden atanmaz (bkz. _ustte_uygula)."""
        try:
            self.hwnd = self.pencere.native.Handle.ToInt32()
            w.koyu_baslik(self.hwnd)
            dikdortgen = w.konumu_dogrula(self.ayarlar["konum"], w.calisma_alanlari())
            w.pencereyi_yerlestir(self.hwnd, dikdortgen)
            self.pencere.show()
            w.pencereyi_yerlestir(self.hwnd, dikdortgen)
            if self.ayarlar["buyutulmus"]:
                w.buyut(self.hwnd)
            w.one_getir(self.hwnd)
            log.info("Pano gösterildi")
        except Exception:
            log.exception("Pencere yerleştirilemedi")
            self.pencere.show()
        self.hazir_oldu.set()  # bekçi ancak pencere gerçekten gösterilince susar
        self.pencere.events.moved += self._konum_degisti
        self.pencere.events.resized += self._konum_degisti
        self.pencere.events.maximized += self._konum_degisti
        self.pencere.events.restored += self._konum_degisti
        try:
            self._one_gelince_odakla()
        except Exception:
            log.exception("Odak olayı bağlanamadı")
        threading.Thread(target=self._izle, daemon=True).start()

    def kopyala(self, metin: str) -> bool:
        try:
            return w.panoya_kopyala(metin)
        except Exception:
            log.exception("Kopyalama hatası")
            return False

    def gizle(self):
        if self.hwnd:
            w.simge_durumuna_kucult(self.hwnd)

    def tam_ekran(self):
        self.tam_ekranda = not self.tam_ekranda
        self.pencere.toggle_fullscreen()

    def dosyayi_ac(self):
        try:
            os.startfile(self.dosya.yol)
            return {"tamam": True, "mesaj": f"{self.dosya.yol.name} açıldı. Kaydettiğinizde pano kendiliğinden yenilenir."}
        except OSError:
            log.exception("Prompt dosyası açılamadı")
            return {"tamam": False, "mesaj": f"Dosya açılamadı. Elle açmak için: {self.dosya.yol}"}

    def ayar_degistir(self, ad: str, deger):
        try:
            if ad == "acilista":
                if deger:
                    self._acilis_talimati()
                    return {"tamam": True, "deger": self.acilis_durumu(),
                            "mesaj": "Kısayolu Başlangıç klasörüne koyunca düğme kendiliğinden açık görünür."}
                for yol in self._acilis_kisayollari():
                    yol.unlink(missing_ok=True)
                return {"tamam": True, "deger": self.acilis_durumu(),
                        "mesaj": "Pano artık bilgisayar açılınca kendiliğinden açılmayacak."}
            if ad == "ustte":
                self._ustte_uygula(bool(deger))
            elif ad == "olcek":
                deger = max(OLCEK_ARALIGI[0], min(OLCEK_ARALIGI[1], float(deger)))
            elif ad != "kopyalayinca_gizle":
                return {"tamam": False}
            self.ayarlar.kaydet(**{ad: deger})
            return {"tamam": True}
        except Exception:
            log.exception("Ayar değiştirilemedi: %s", ad)
            if ad == "acilista":
                return {"tamam": False, "mesaj": "Windows açılış ayarı değiştirilemedi. Bir kez daha deneyin."}
            return {"tamam": False, "mesaj": "Ayar kaydedilemedi. Bir kez daha deneyin."}

    def _ustte_uygula(self, deger: bool) -> None:
        """pywebview'in on_top'u özelliği arayüz iş parçacığı dışından atar; o sırada pencere
        iş parçacığı Python'u bekliyorsa ikisi kilitlenir. Atamayı pencerenin kendi iş parçacığına devret."""
        import clr  # noqa: F401 — .NET ad alanlarını (System) içe aktarılabilir yapar
        from System import Action

        form = self.pencere.native
        form.Invoke(Action(lambda: setattr(form, "TopMost", deger)))

    def _one_gelince_odakla(self) -> None:
        """Pano arka planda açıldıysa (ör. Windows açılışında) başlık çubuğuna tıklamak pencereyi öne
        getirir ama klavye odağı WebView'e geçmez, yazılanlar boşa gider. Öne her geçişte odağı arayüze ver
        (önce forma alıp geri vermek gerekir: denetim odağı zaten tuttuğunu sanıyorsa Focus() bir şey yapmaz)."""
        import clr  # noqa: F401 — .NET ad alanlarını (System) içe aktarılabilir yapar
        from System import Action

        form = self.pencere.native

        def odakla():
            form.ActiveControl = None
            form.webview.Focus()

        w.one_gelince(self.hwnd, lambda: form.BeginInvoke(Action(odakla)))

    # ------------------------------------------------ konum/boyut hatırlama
    def _konum_degisti(self, *_):
        if self._kayit_zamanlayici:
            self._kayit_zamanlayici.cancel()
        self._kayit_zamanlayici = threading.Timer(0.8, self.konumu_kaydet)
        self._kayit_zamanlayici.daemon = True
        self._kayit_zamanlayici.start()

    def konumu_kaydet(self, *_):
        if not self.hwnd or self.tam_ekranda or not w.gorunur_mu(self.hwnd) or w.simge_durumunda_mi(self.hwnd):
            return
        if w.buyutulmus_mu(self.hwnd):
            self.ayarlar.kaydet(buyutulmus=True)  # normal boyutu koru, büyütülmüş olduğunu hatırla
            return
        dikdortgen = w.pencere_dikdortgeni(self.hwnd)
        if dikdortgen[2] >= 200 and dikdortgen[3] >= 150:  # kapanırken yok edilmiş pencere 0x0 döner
            self.ayarlar.kaydet(buyutulmus=False, konum=list(dikdortgen))

    def kapaniyor(self, *_):
        # Bekleyen kayıt iptal edilmez: taşıyıp hemen kapatınca son konum yine yazılır
        self.konumu_kaydet()

    # ------------------------------------------------ dosya izleme
    def _izle(self):
        while True:
            time.sleep(0.7)
            try:
                if self.dosya.degisti_mi():
                    veri = self.dosya.oku()
                    self.pencere.evaluate_js(f"window.Pano.yukle({json.dumps(veri, ensure_ascii=False)})")
                    if not veri.get("uyarilar"):
                        self.pencere.evaluate_js("window.Pano.bildir('Prompt dosyası yenilendi.', 'basarili')")
            except Exception:
                log.exception("Dosya izleme hatası")


def calistir() -> None:
    w.dpi_ayarla()
    gunlugu_kur(veri_klasoru())
    if not w.ilk_kopya_mi(MUTEX_ADI):
        hwnd = w.acik_pencereyi_bul(BASLIK, bekle=3.0)
        if hwnd:
            w.one_getir(hwnd)
            return
        # Penceresi yok ama kilit dolu: önceki kopya kapanıyor. Bitmesini bekleyip yerine açıl.
        if not w.kilidi_bekle(15.0):
            log.warning("Önceki kopya kapanmadı; açılış iptal")
            return
        log.info("Önceki kopya kapanırken açıldı")
        time.sleep(1.5)  # önceki kopyanın WebView2'si kapanırken yenisi kurulursa hiç hazır olmuyor

    import webview

    uygulama = Uygulama()
    log.info("Pano açılıyor")
    pencere = webview.create_window(
        BASLIK,
        url=str(kaynak_klasoru() / "arayuz" / "index.html"),
        js_api=_Kopru(uygulama),
        hidden=True,
        on_top=bool(uygulama.ayarlar["ustte"]),  # pencere kurulurken verilir; sonradan yalnız _ustte_uygula
        x=0, y=0,                # pywebview pencereyi ortalamasın; yeri hazir() belirler
        width=1200, height=800,
        min_size=(520, 340),
        background_color="#000000",
        text_select=False,
    )
    uygulama.pencere = pencere
    pencere.events.closing += uygulama.kapaniyor
    threading.Thread(target=_bekci, args=(uygulama,), daemon=True).start()
    webview.start(gui="edgechromium")


YENIDEN = "--yeniden"


def _bekci(uygulama: Uygulama, sure: float = 15.0) -> None:
    """Pencere hiç hazır olmazsa görünmez süreç kilidi tutup kalmasın: bir kez yeniden başlat, olmazsa haber ver."""
    if uygulama.hazir_oldu.wait(sure):
        return
    if YENIDEN not in sys.argv:
        log.error("Pencere %s sn içinde hazır olmadı; program yeniden başlatılıyor", sure)
        komut = [sys.executable] if _donmus() else [str(Path(sys.executable).with_name("pythonw.exe")),
                                                    str(program_klasoru() / "FastKeysPanosu.py")]
        try:
            subprocess.Popen(komut + [YENIDEN], cwd=str(program_klasoru()))
        except OSError:
            log.exception("Yeniden başlatılamadı")
    else:
        log.error("Pencere yeniden başlatmadan sonra da hazır olmadı")
        ctypes.windll.user32.MessageBoxW(None, "Pano açılamadı. Birkaç saniye bekleyip yeniden açın.\n\n"
                                         "Sorun sürerse ayrıntılar programın yanındaki kayitlar\\gunluk.txt dosyasında.",
                                         BASLIK, 0x40)
    os._exit(3)


class _Kopru:
    """Arayüzün erişebildiği tek yüz: yalnız bu yöntemler JS'e açılır."""

    def __init__(self, u: Uygulama):
        self._u = u

    def baslangic(self):
        return self._u.baslangic()

    def hazir(self):
        return self._u.hazir()

    def kopyala(self, metin):
        return self._u.kopyala(metin)

    def gizle(self):
        return self._u.gizle()

    def tam_ekran(self):
        return self._u.tam_ekran()

    def dosyayi_ac(self):
        return self._u.dosyayi_ac()

    def ayar_degistir(self, ad, deger):
        return self._u.ayar_degistir(ad, deger)

    def acilis_durumu(self):
        return self._u.acilis_durumu()

    def gunluge_yaz(self, metin):
        log.error("Arayüz: %s", str(metin)[:2000])
