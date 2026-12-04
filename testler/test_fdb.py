import pytest

from pano.fdb import FdbSekme, Kayit, metin_genisletici, metin_genisletici_yaz, prompt_dosyasina
from pano.veri import dosyayi_ayristir

# Gerçek dosyanın yapısını taklit eden küçük örnek (kullanıcı verisi depoya girmez)
ORNEK = "\r\n".join([
    "Menu 1",
    "‼",
    "1•x•Menü öğesi•Run•notepad••0",
    "∟",
    "Analiz |Açıkla",
    "‼",
    "1•!hi•Birinci satır¶İkinci satır•0•0•0•0•0•1•0••Finans•Send•0•1•0",
    "→",
    "1•!..•ELI5   Basit¶/EL10   Temel•0•0•0•0•0•1•0••Açıklama Seviyeleri (2 adet)•Send•0•1•0",
    "1•gog•https://www.google.com.tr/•0•0•0•0•0•1•0••Google Aç •Run•0•0•0",
    "∟",
    "Default",
    "‼",
    "1•D•Küçült•Command•WinMinimize, A••0",
    "∟",
    "",
])


def test_sekme_adlari_ve_kayitlar(tmp_path):
    yol = tmp_path / "ornek.fdb"
    yol.write_bytes(b"\xef\xbb\xbf" + ORNEK.encode("utf-8"))
    sekmeler = metin_genisletici(yol)
    assert [s.ad for s in sekmeler] == ["Analiz", "Açıkla"]
    assert [k.dize for k in sekmeler[1].kayitlar] == ["!..", "gog"]
    assert sekmeler[0].kayitlar[0].icerik == "Birinci satır\nİkinci satır"
    assert sekmeler[1].kayitlar[1].aciklama == "Google Aç" and sekmeler[1].kayitlar[1].mod == "Run"


def test_pano_dosyasina_kayipsiz(tmp_path):
    yol = tmp_path / "ornek.fdb"
    yol.write_bytes(b"\xef\xbb\xbf" + ORNEK.encode("utf-8"))
    sonuc = dosyayi_ayristir(prompt_dosyasina(metin_genisletici(yol)))
    assert sonuc.uyarilar == []
    acikla = sonuc.sekmeler[1]
    assert [o.metin for o in acikla.dizeler[0].secenekler] == ["ELI5   Basit", "EL10   Temel"]
    assert acikla.dizeler[1].mod == "Run"


def _yaz(tmp_path):
    yol = tmp_path / "ornek.fdb"
    yol.write_bytes(b"\xef\xbb\xbf" + ORNEK.encode("utf-8"))
    return yol


def test_yazici_yalniz_metin_genisleticiyi_degistirir(tmp_path):
    yol = _yaz(tmp_path)
    eski = metin_genisletici(yol)
    yeni = [FdbSekme("Düşünce & Analiz", [eski[1].kayitlar[0], eski[0].kayitlar[0]]),
            FdbSekme("Siteler", [eski[1].kayitlar[1]])]
    cikti = metin_genisletici_yaz(yol, yeni)
    assert yol.read_bytes() == b"\xef\xbb\xbf" + ORNEK.encode("utf-8")      # kaynak değişmedi
    assert cikti.startswith(b"\xef\xbb\xbf") and cikti.endswith(b"\r\n")
    satirlar = cikti.decode("utf-8-sig").split("\r\n")
    eski_satirlar = ORNEK.split("\r\n")
    assert satirlar[:4] == eski_satirlar[:4]                                 # önceki bölüm aynı
    assert satirlar[-6:] == eski_satirlar[-6:]                               # "∟" ve sonrası aynı
    assert satirlar[4:6] == ["Düşünce && Analiz|Siteler", "‼"]      # Windows sekmesinde "&" görünsün
    yol2 = tmp_path / "yeni.fdb"
    yol2.write_bytes(cikti)
    geri = metin_genisletici(yol2)
    assert [(s.ad, [k.alanlar for k in s.kayitlar]) for s in geri] == \
        [(s.ad, [k.alanlar for k in s.kayitlar]) for s in yeni]


@pytest.mark.parametrize("sekmeler", [
    [FdbSekme("Boş")],
    [FdbSekme("A|B", [Kayit(["1", "x", "y", *["0"] * 13])])],
    [FdbSekme("A", [Kayit(["1", "x", "a•b", *["0"] * 13])])],
    [FdbSekme("A", [Kayit(["1", "x", "a\nb", *["0"] * 13])])],
    [FdbSekme("A", [Kayit(["1", "x", "y"])])],
])
def test_yazici_bozuk_veriyi_reddeder(tmp_path, sekmeler):
    with pytest.raises(ValueError):
        metin_genisletici_yaz(_yaz(tmp_path), sekmeler)
