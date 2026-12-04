"""Windows'a özgü işler: DPI, pano, monitörler, pencere konumu, tek kopya, açılışta başlatma.

Koordinatların hepsi fiziksel piksel (ekran) cinsindendir. Ana ekranın üstündeki ya da
solundaki monitörlerde koordinat eksi olabilir.
"""

from __future__ import annotations

import ctypes
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# ---------------------------------------------------------------- imza tanımları
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateMutexW.restype = wintypes.HANDLE
kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.WaitForSingleObject.restype = wintypes.DWORD
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.IsZoomed.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
ERROR_ALREADY_EXISTS = 183


# ---------------------------------------------------------------- DPI
def dpi_ayarla() -> None:
    """Her monitörde keskin yazı için 'monitör başına DPI v2'. Pencere açılmadan önce çağrılmalı."""
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            pass


# ---------------------------------------------------------------- pano
def panoya_kopyala(metin: str, deneme: int = 10) -> bool:
    """Metni Windows panosuna Unicode olarak yazar (Türkçe karakterler bozulmaz)."""
    veri = (metin.replace("\r\n", "\n").replace("\n", "\r\n") + "\0").encode("utf-16-le")
    for _ in range(deneme):  # pano geçmişi (Win+V) vb. kısa süre tutuyor olabilir
        if user32.OpenClipboard(None):
            break
        time.sleep(0.03)
    else:
        return False
    try:
        user32.EmptyClipboard()
        tutamak = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(veri))
        if not tutamak:
            return False
        adres = kernel32.GlobalLock(tutamak)
        if not adres:
            kernel32.GlobalFree(tutamak)
            return False
        ctypes.memmove(adres, veri, len(veri))
        kernel32.GlobalUnlock(tutamak)
        if not user32.SetClipboardData(CF_UNICODETEXT, tutamak):
            kernel32.GlobalFree(tutamak)
            return False
        return True  # başarılıysa belleğin sahibi artık Windows
    finally:
        user32.CloseClipboard()


def panodan_oku() -> str | None:
    """Testler için: panodaki Unicode metni okur."""
    if not user32.OpenClipboard(None):
        return None
    try:
        tutamak = user32.GetClipboardData(CF_UNICODETEXT)
        if not tutamak:
            return None
        adres = kernel32.GlobalLock(tutamak)
        try:
            return ctypes.wstring_at(adres)
        finally:
            kernel32.GlobalUnlock(tutamak)
    finally:
        user32.CloseClipboard()


# ---------------------------------------------------------------- monitörler
class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def calisma_alanlari() -> list[tuple[tuple[int, int, int, int], bool]]:
    """Her monitörün görev çubuğu hariç alanı: ((sol, üst, sağ, alt), ana_ekran_mı)."""
    sonuc = []
    Geri = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
                              ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def topla(hmon, _hdc, _rect, _lp):
        bilgi = _MONITORINFO()
        bilgi.cbSize = ctypes.sizeof(_MONITORINFO)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(bilgi)):
            w = bilgi.rcWork
            sonuc.append(((w.left, w.top, w.right, w.bottom), bool(bilgi.dwFlags & 1)))
        return True

    user32.EnumDisplayMonitors(None, None, Geri(topla), 0)
    return sonuc


def konumu_dogrula(kayit: tuple[int, int, int, int] | None,
                   alanlar: list[tuple[tuple[int, int, int, int], bool]],
                   varsayilan: tuple[int, int] = (1600, 900)) -> tuple[int, int, int, int]:
    """Kaydedilmiş pencere dikdörtgeni (sol, üst, genişlik, yükseklik) hâlâ bir ekranda
    tutulabilir durumdaysa onu, değilse ana ekranın ortasında sığan bir dikdörtgeni döndürür.

    'Tutulabilir' = başlık çubuğunun en az 120x20 piksellik kısmı bir monitörün çalışma alanında.
    """
    if kayit:
        x, y, g, y_ = kayit
        if g >= 200 and y_ >= 150:
            baslik = (x + 8, y, x + g - 8, y + 32)
            for (sl, ust, sg, alt), _ in alanlar:
                ortak_g = min(baslik[2], sg) - max(baslik[0], sl)
                ortak_y = min(baslik[3], alt) - max(baslik[1], ust)
                if ortak_g >= 120 and ortak_y >= 20:
                    if g > sg - sl or y_ > alt - ust:  # daha büyük bir ekranda kaydedilmiş: kenarlar taşmasın
                        g, y_ = min(g, sg - sl), min(y_, alt - ust)
                        x, y = max(sl, min(x, sg - g)), max(ust, min(y, alt - y_))
                    return x, y, g, y_
    ana = next((a for a, birincil in alanlar if birincil), alanlar[0][0] if alanlar else (0, 0, 1920, 1040))
    sl, ust, sg, alt = ana
    g = min(varsayilan[0], sg - sl)
    y_ = min(varsayilan[1], alt - ust)
    return sl + (sg - sl - g) // 2, ust + (alt - ust - y_) // 2, g, y_


# ---------------------------------------------------------------- pencere
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SW_RESTORE, SW_MINIMIZE, SW_MAXIMIZE, SW_SHOW = 9, 6, 3, 5


def pencere_dikdortgeni(hwnd: int) -> tuple[int, int, int, int]:
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def pencereyi_yerlestir(hwnd: int, dikdortgen: tuple[int, int, int, int]) -> None:
    x, y, g, y_ = dikdortgen
    user32.SetWindowPos(hwnd, None, x, y, g, y_, SWP_NOZORDER | SWP_NOACTIVATE)
    # Farklı ölçekli bir monitöre geçince Windows boyutu ölçekleyebilir; kaymaması için yeniden uygula
    if pencere_dikdortgeni(hwnd) != (x, y, g, y_):
        user32.SetWindowPos(hwnd, None, x, y, g, y_, SWP_NOZORDER | SWP_NOACTIVATE)


def koyu_baslik(hwnd: int) -> None:
    """Windows açık temada olsa da başlık çubuğu koyu olsun."""
    deger = ctypes.c_int(1)
    try:
        ctypes.windll.dwmapi.DwmSetWindowAttribute(wintypes.HWND(hwnd), 20, ctypes.byref(deger), ctypes.sizeof(deger))
    except OSError:
        pass


def buyutulmus_mu(hwnd: int) -> bool:
    return bool(user32.IsZoomed(hwnd))


def gorunur_mu(hwnd: int) -> bool:
    return bool(user32.IsWindow(hwnd)) and bool(user32.IsWindowVisible(hwnd))


def simge_durumunda_mi(hwnd: int) -> bool:
    return bool(user32.IsIconic(hwnd))


def one_getir(hwnd: int) -> None:
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    else:
        user32.ShowWindow(hwnd, SW_SHOW)
    # Pano açıkken monitörü gitti (kapandı, çıkarıldı) ve Windows taşımadıysa ekran dışında görünmez kalmasın
    if not user32.IsZoomed(hwnd):
        simdi = pencere_dikdortgeni(hwnd)
        yeni = konumu_dogrula(simdi, calisma_alanlari())
        if yeni != simdi:
            pencereyi_yerlestir(hwnd, yeni)
    user32.SetForegroundWindow(hwnd)


def one_gelince(hwnd: int, geri_cagir) -> None:
    """Pencere ön plana geçince geri_cagir() çağrılır. Pencere içeride zaten etkinken (arka planda açılmış,
    sonra başlığına tıklanmış) Windows ne etkinleşme ne ön plan bildirimi gönderiyor; bu yüzden yoklanır."""
    def izle():
        onde = False
        while user32.IsWindow(hwnd):
            simdi = user32.GetForegroundWindow() == hwnd
            if simdi and not onde:
                try:
                    geri_cagir()
                except Exception:  # pencere kapanırken
                    return
            onde = simdi
            time.sleep(0.1)

    threading.Thread(target=izle, daemon=True).start()


def simge_durumuna_kucult(hwnd: int) -> None:
    user32.ShowWindow(hwnd, SW_MINIMIZE)


def buyut(hwnd: int) -> None:
    user32.ShowWindow(hwnd, SW_MAXIMIZE)


# ---------------------------------------------------------------- tek kopya
_mutex = None


def ilk_kopya_mi(ad: str) -> bool:
    global _mutex
    _mutex = kernel32.CreateMutexW(None, True, ad)  # sahibi ana iş parçacığı: süreç bitene dek tutulur
    return ctypes.get_last_error() != ERROR_ALREADY_EXISTS


def kilidi_bekle(sure: float) -> bool:
    """Kilidi tutan kopya kapanana kadar bekler; kilit bize geçerse True."""
    sonuc = kernel32.WaitForSingleObject(_mutex, int(sure * 1000))
    return sonuc in (0x0, 0x80)  # WAIT_OBJECT_0 ya da WAIT_ABANDONED (önceki kopya kilidi bırakmadan bitti)


def acik_pencereyi_bul(baslik: str, bekle: float = 5.0) -> int | None:
    """Aynı programın (aynı exe adının) açık penceresini başlığına ve sınıfına göre bulur."""
    bulunan: list[int] = []
    Geri = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def bak(hwnd, _):
        tampon = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, tampon, 256)
        if tampon.value != baslik or not user32.IsWindowVisible(hwnd):
            return True  # gizli pencere: henüz açılıyor ya da kapanıyor
        user32.GetClassNameW(hwnd, tampon, 256)
        if tampon.value.startswith("WindowsForms10"):
            bulunan.append(hwnd)
            return False
        return True

    son = time.monotonic() + bekle  # ilk kopya henüz açılıyorsa penceresini bekle
    while True:
        user32.EnumWindows(Geri(bak), 0)
        if bulunan or time.monotonic() > son:
            return bulunan[0] if bulunan else None
        time.sleep(0.2)


# ---------------------------------------------------------------- Windows açılışında başlat
# Program kendini açılışa YAZMAZ: imzasız exe'nin Run kaydı ya da Başlangıç kısayolu oluşturması Defender'da
# Persistence.A!ml / Bearfoos.A!ml tespitine yol açtı. Kısayolu kullanıcı Explorer'la koyar; program yalnızca
# Başlangıç klasöründeki kısayolları okur (açık mı?) ve istenirse kendi kısayolunu siler.
ole32 = ctypes.WinDLL("ole32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)


class _GUID(ctypes.Structure):
    _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

    def __init__(self, metin: str):
        super().__init__()
        ole32.CLSIDFromString(metin, ctypes.byref(self))


ole32.CLSIDFromString.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(_GUID)]
ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
ole32.CoInitializeEx.restype = ctypes.c_long
ole32.CoCreateInstance.argtypes = [ctypes.POINTER(_GUID), ctypes.c_void_p, wintypes.DWORD,
                                   ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)]
ole32.CoCreateInstance.restype = ctypes.HRESULT
ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
shell32.SHGetKnownFolderPath.argtypes = [ctypes.POINTER(_GUID), wintypes.DWORD, wintypes.HANDLE,
                                         ctypes.POINTER(ctypes.c_wchar_p)]
shell32.SHGetKnownFolderPath.restype = ctypes.HRESULT

_FOLDERID_STARTUP = "{B97D20BB-F46A-4C97-BA10-5E3608430854}"
_CLSID_SHELLLINK = "{00021401-0000-0000-C000-000000000046}"
_IID_ISHELLLINKW = "{000214F9-0000-0000-C000-000000000046}"
_IID_IPERSISTFILE = "{0000010B-0000-0000-C000-000000000046}"
_RPC_E_CHANGED_MODE = -2147417850  # iş parçacığında COM başka kipte açık: yine kullanılabilir


def _cagir(nesne, sira: int, tipler: list, *args, sonuc=ctypes.HRESULT):
    """COM nesnesinin sanal tablosundaki `sira`'ncı yöntemi çağırır."""
    tablo = ctypes.cast(nesne, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(sonuc, ctypes.c_void_p, *tipler)(tablo[sira])(nesne, *args)


def _birak(nesne) -> None:
    if nesne:
        _cagir(nesne, 2, [], sonuc=wintypes.ULONG)


class _ShellLink:
    """IShellLinkW + IPersistFile; COM'u bu iş parçacığında açar ve kapatır."""

    def __enter__(self):
        hr = ole32.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED
        self._kapat = hr >= 0
        if hr < 0 and hr != _RPC_E_CHANGED_MODE:
            raise ctypes.WinError(hr)
        self.link = ctypes.c_void_p()
        self.dosya = ctypes.c_void_p()
        try:
            ole32.CoCreateInstance(ctypes.byref(_GUID(_CLSID_SHELLLINK)), None, 1,  # CLSCTX_INPROC_SERVER
                                   ctypes.byref(_GUID(_IID_ISHELLLINKW)), ctypes.byref(self.link))
            _cagir(self.link, 0, [ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)],
                   ctypes.byref(_GUID(_IID_IPERSISTFILE)), ctypes.byref(self.dosya))
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        _birak(self.dosya)
        _birak(self.link)
        if self._kapat:
            ole32.CoUninitialize()

    def metin(self, sira: int) -> str:
        tampon = ctypes.create_unicode_buffer(32768)
        _cagir(self.link, sira, [wintypes.LPWSTR, ctypes.c_int], tampon, len(tampon))
        return tampon.value

    def hedef(self) -> str:
        tampon = ctypes.create_unicode_buffer(32768)
        _cagir(self.link, 3, [wintypes.LPWSTR, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD],
               tampon, len(tampon), None, 4)  # SLGP_RAWPATH
        return tampon.value

    def yukle(self, yol: str) -> None:
        _cagir(self.dosya, 5, [wintypes.LPCWSTR, wintypes.DWORD], yol, 0)  # STGM_READ


def baslangic_klasoru() -> Path:
    """Kullanıcının Başlangıç klasörü (klasör yeniden yönlendirilmiş olabilir; yolu Windows'a sor)."""
    yol = ctypes.c_wchar_p()
    shell32.SHGetKnownFolderPath(ctypes.byref(_GUID(_FOLDERID_STARTUP)), 0, None, ctypes.byref(yol))
    try:
        return Path(yol.value)
    finally:
        ole32.CoTaskMemFree(yol)


def kisayol_oku(yol: Path) -> tuple[str, str]:
    """.lnk dosyasının (hedef, argümanlar)'ı."""
    with _ShellLink() as k:
        k.yukle(str(yol))
        return k.hedef(), k.metin(10)  # GetArguments


def acilis_kisayollari(eslesir, klasor: Path | None = None) -> list[Path]:
    """Başlangıç klasöründe eslesir(hedef, argümanlar) doğru olan kısayollar (kullanıcı adını değiştirmiş olabilir)."""
    bulunan = []
    for yol in sorted((klasor or baslangic_klasoru()).glob("*.lnk")):
        try:
            if eslesir(*kisayol_oku(yol)):
                bulunan.append(yol)
        except OSError:
            pass  # bozuk/okunamayan kısayol bizim değildir
    return bulunan


def bilgi_kutusu(baslik: str, metin: str) -> None:
    """Sahipsiz, en üstte duran bilgi kutusu; çağıran iş parçacığını kapanana dek bekletir."""
    user32.MessageBoxW(None, metin, baslik, 0x40 | 0x40000 | 0x10000)  # BİLGİ | EN ÜSTTE | ÖNE GEL
