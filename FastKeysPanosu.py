"""FastKeys Panosu — programın giriş noktası."""

import ctypes
import logging
import sys


def _mesaj(metin: str) -> None:
    ctypes.windll.user32.MessageBoxW(None, metin, "FastKeys Panosu", 0x40)


def main() -> None:
    try:
        from pano.uygulama import calistir
        calistir()
    except Exception as hata:
        logging.getLogger("pano").exception("Pano açılamadı")
        if "WebView2" in str(hata) or "webview2" in repr(hata).lower():
            _mesaj("Pano açılamadı: bilgisayarda Microsoft Edge WebView2 bileşeni bulunamadı.\n\n"
                   "Microsoft'un sitesinden \"WebView2 Runtime\" yükleyicisini indirip kurun, "
                   "sonra panoyu yeniden açın.")
        else:
            _mesaj("Pano beklenmedik bir nedenle açılamadı.\n\n"
                   "Ayrıntılar programın yanındaki kayitlar\\gunluk.txt dosyasına yazıldı.")
        sys.exit(1)


if __name__ == "__main__":
    main()
