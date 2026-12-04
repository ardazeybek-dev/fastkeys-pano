"""Pencere davranışlarının masaüstü odağı gerektirmeyen kısımları."""

import subprocess
import sys
import time

from pano import windows as w
from pano.uygulama import Ayarlar, PromptDosyasi

# Örnek düzen: 2 = ana ekran, 4 = tam üstündeki 2K monitör (y eksi), yanlarda iki monitör daha
ANA = ((0, 0, 2560, 1392), True)
UST = ((0, -1440, 2560, 0), False)
SOL = ((-1920, 0, 0, 1040), False)
SAG = ((2560, 0, 4480, 1040), False)
DORT_MONITOR = [ANA, UST, SOL, SAG]


def test_ustteki_monitorde_eksi_koordinat_korunur():
    assert w.konumu_dogrula((200, -1400, 1800, 1300), DORT_MONITOR) == (200, -1400, 1800, 1300)


def test_monitor_cikarilinca_ana_ekranda_ortalanir():
    yalniz_ana = [ANA]
    x, y, g, h = w.konumu_dogrula((200, -1400, 1800, 1300), yalniz_ana)
    assert (0 <= x and x + g <= 2560) and (0 <= y and y + h <= 1392)


def test_baslik_cubugu_ekran_disindaysa_kurtarilir():
    # Pencerenin yalnız alt kısmı görünüyor, başlık çubuğu ekranın üstünde kalmış → tutulamaz
    x, y, g, h = w.konumu_dogrula((100, -600, 1600, 900), [ANA])
    assert y >= 0


def test_cok_kucuk_ya_da_bos_kayit_varsayilana_doner():
    assert w.konumu_dogrula((10, 10, 50, 40), [ANA]) == w.konumu_dogrula(None, [ANA])
    assert w.konumu_dogrula(None, []) == (160, 70, 1600, 900)


def test_pano_turkce_karakterleri_bozmaz():
    eski = w.panodan_oku()
    metin = "çğıöşü ÇĞİÖŞÜ\nikinci satır — “tırnak” ✓"
    try:
        assert w.panoya_kopyala(metin)
        assert w.panodan_oku() == metin.replace("\n", "\r\n")
    finally:
        if eski is not None:
            w.panoya_kopyala(eski.replace("\r\n", "\n"))


def _kisayol_koy(yol, hedef, argumanlar=""):
    """Kullanıcının Explorer'la yaptığı gibi bir kısayol (testte WScript ile)."""
    betik = (f"$k=(New-Object -ComObject WScript.Shell).CreateShortcut('{yol}');"
             f"$k.TargetPath='{hedef}';$k.Arguments='{argumanlar}';$k.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", betik], check=True)


def test_baslangictaki_kisayollar_hedefe_gore_bulunur(tmp_path):
    klasor = tmp_path / "Başlangıç Ğüş"
    klasor.mkdir()
    exe = r"C:\Deneme Klasörü\FastKeysPanosu.exe"
    _kisayol_koy(klasor / "FastKeysPanosu.exe - Kısayol.lnk", exe)
    _kisayol_koy(klasor / "Başka.lnk", r"C:\Windows\notepad.exe", "x.txt")
    (klasor / "bozuk.lnk").write_bytes(b"bozuk")
    assert w.kisayol_oku(klasor / "Başka.lnk") == (r"C:\Windows\notepad.exe", "x.txt")
    bizim = w.acilis_kisayollari(lambda h, a: h.lower() == exe.lower(), klasor)
    assert [y.name for y in bizim] == ["FastKeysPanosu.exe - Kısayol.lnk"]
    assert w.acilis_kisayollari(lambda h, a: False, klasor) == []


def test_baslangic_klasoru_windowsun_bildirdigi_yer():
    assert w.baslangic_klasoru().is_dir() and w.baslangic_klasoru().name == "Startup"


def test_kisayol_baska_is_parcaciginda_da_okunur(tmp_path):
    import threading
    _kisayol_koy(tmp_path / "X.lnk", r"C:\a\b.exe")
    hatalar = []

    def oku():
        try:
            assert w.kisayol_oku(tmp_path / "X.lnk")[0] == r"C:\a\b.exe"
        except Exception as e:  # noqa: BLE001
            hatalar.append(e)
    for _ in range(3):
        t = threading.Thread(target=oku)
        t.start()
        t.join()
    assert not hatalar


def test_ikinci_kopya_tek_kopya_kilidine_takilir():
    ad = "Local\\FastKeysPanosu.Test.TekKopya"
    tutan = subprocess.Popen([sys.executable, "-c",
                              "import time,sys; sys.path.insert(0,'.'); from pano import windows as w; "
                              f"print(w.ilk_kopya_mi({ad!r}), flush=True); time.sleep(5)"],
                             stdout=subprocess.PIPE, text=True)
    try:
        assert tutan.stdout.readline().strip() == "True"
        assert w.ilk_kopya_mi(ad) is False
    finally:
        tutan.kill()


DOSYA = "@sekme Analiz\n@dize :derin | Derin\nX10   Daha derin\n/OODA   Karar döngüsü\n"


def test_dosya_degisince_algilanir_ve_bozulunca_son_saglam_hali_gosterilir(tmp_path):
    yol = tmp_path / "promptlar.txt"
    yol.write_text(DOSYA, encoding="utf-8")
    d = PromptDosyasi(yol, yol)
    ilk = d.oku()
    assert not ilk.get("uyarilar") and ilk["sekmeler"][0]["dizeler"][0]["dize"] == ":derin"
    assert d.degisti_mi() is False

    time.sleep(0.05)
    yol.write_text("tamamen bozuk, hiç @sekme yok\n", encoding="utf-8")
    assert d.degisti_mi() is True
    bozuk = d.oku()
    assert bozuk["sekmeler"] == ilk["sekmeler"]                  # program çökmez, son sağlam hâl
    assert any("son düzgün" in u for u in bozuk["uyarilar"])     # kullanıcıya sade uyarı
    assert not any("Traceback" in u or "Error" in u for u in bozuk["uyarilar"])

    yol.unlink()
    assert d.degisti_mi() is True and d.degisti_mi() is False    # silinme bir kez bildirilir
    assert "bulunamadı" in " ".join(d.oku()["uyarilar"])


def test_ayar_dosyasi_bozuksa_varsayilanla_acilir(tmp_path):
    yol = tmp_path / "ayarlar.json"
    yol.write_text("{bozuk json", encoding="utf-8")
    a = Ayarlar(yol)
    assert a["ustte"] is True and a["konum"] is None
    a.kaydet(konum=[1, -1400, 1600, 900])
    assert Ayarlar(yol)["konum"] == [1, -1400, 1600, 900]


def test_ekrandan_buyuk_kayit_ekrana_sigdirilir():
    # 2K ekranda kaydedilip 1920x1040'lık ekranda açılınca alt kenar (durum çubuğu) taşmasın
    x, y, g, h = w.konumu_dogrula((0, 0, 2560, 1392), [((0, 0, 1920, 1040), True)])
    assert (x, y, g, h) == (0, 0, 1920, 1040)
    x, y, g, h = w.konumu_dogrula((300, 200, 2000, 1000), [((0, 0, 1920, 1040), True)])
    assert (x, y, g, h) == (0, 40, 1920, 1000)  # yalnız taşan boyut kırpılır, pencere içeri kayar
    # boyutu sığan, kullanıcının kısmen dışarı sürüklediği pencereye dokunulmaz
    assert w.konumu_dogrula((300, 200, 1700, 1000), [((0, 0, 1920, 1040), True)]) == (300, 200, 1700, 1000)


def test_sigan_kayda_dokunulmaz():
    assert w.konumu_dogrula((300, 200, 1200, 800), [ANA]) == (300, 200, 1200, 800)


def test_ayar_dosyasindaki_yanlis_tur_ve_sinir_disi_degerler_yok_sayilir(tmp_path):
    yol = tmp_path / "ayarlar.json"
    yol.write_text('{"konum": "abc", "olcek": 99, "ustte": "evet", "buyutulmus": 5, "kopyalayinca_gizle": true}',
                   encoding="utf-8")
    a = Ayarlar(yol)
    assert a["konum"] is None and a["ustte"] is True and a["buyutulmus"] is False
    assert a["olcek"] == 2.0 and a["kopyalayinca_gizle"] is True
    yol.write_text('{"konum": [1, 2, 3], "olcek": -3}', encoding="utf-8")
    assert Ayarlar(yol)["konum"] is None and Ayarlar(yol)["olcek"] == 0.7
    yol.write_text('{"konum": [1, 2, 1600, true], "olcek": "x"}', encoding="utf-8")
    assert Ayarlar(yol)["konum"] is None and Ayarlar(yol)["olcek"] == 1
    yol.write_text('[1, 2]', encoding="utf-8")
    assert Ayarlar(yol)["olcek"] == 1


def _tutulabilir(dikdortgen, alanlar):
    x, y, g, h = dikdortgen
    for (sl, ust, sg, alt), _ in alanlar:
        if min(x + g - 8, sg) - max(x + 8, sl) >= 120 and min(y + 32, alt) - max(y, ust) >= 20:
            return True
    return False


def test_musteri_duzeninde_her_monitor_cikarilinca_pano_kaybolmaz():
    # Pano 4 numarada (üstte), solda, sağda ve ana ekranda; her seferinde bir monitör çıkarılır
    kayitlar = {"üst": (200, -1400, 1800, 1300), "sol": (-1800, 50, 1600, 900),
                "sağ": (2700, 50, 1600, 900), "ana": (300, 200, 1600, 900)}
    for cikan in DORT_MONITOR:
        kalan = [m for m in DORT_MONITOR if m is not cikan]
        if not any(birincil for _, birincil in kalan):  # ana ekran çıkarılınca Windows başka birini ana yapar
            kalan = [(kalan[0][0], True)] + kalan[1:]
        for ad, kayit in kayitlar.items():
            sonuc = w.konumu_dogrula(kayit, kalan)
            assert _tutulabilir(sonuc, kalan), (ad, cikan, sonuc)
            if _tutulabilir(kayit, kalan):
                assert sonuc == kayit, (ad, cikan, sonuc)  # monitörü duruyorsa yeri değişmez


def test_rastgele_duzen_ve_konumlarda_pano_hep_tutulabilir():
    import random
    r = random.Random(20261006)
    for _ in range(20000):
        alanlar = []
        for i in range(r.randint(1, 4)):
            sl, ust = r.randint(-5000, 5000), r.randint(-3000, 3000)
            g, h = r.choice([(1280, 680), (1920, 1040), (2560, 1392), (3840, 2112), (1366, 728)])
            alanlar.append(((sl, ust, sl + g, ust + h), i == 0))
        kayit = None if r.random() < 0.05 else (r.randint(-9000, 9000), r.randint(-5000, 5000),
                                                 r.randint(-50, 5000), r.randint(-50, 3000))
        sonuc = w.konumu_dogrula(kayit, alanlar)
        assert _tutulabilir(sonuc, alanlar), (alanlar, kayit, sonuc)
        assert sonuc[2] >= 200 and sonuc[3] >= 150, (alanlar, kayit, sonuc)


def test_arayuzun_cagirdigi_her_yontem_kopruye_acik():
    import re
    from pathlib import Path
    from pano.uygulama import _Kopru
    js = (Path(__file__).resolve().parent.parent / "arayuz" / "uygulama.js").read_text(encoding="utf-8")
    cagrilan = set(re.findall(r"pywebview\.api\.(\w+)", js))
    assert cagrilan and not {a for a in cagrilan if not hasattr(_Kopru, a)}
