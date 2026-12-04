from pathlib import Path

from pano.veri import dosyayi_ayristir, metni_coz, secenekleri_ayir

VARSAYILAN = Path(__file__).parent.parent / "pano" / "varsayilan_promptlar.txt"


def test_ilk_secenekte_ayrac_yok():
    s = secenekleri_ayir("ELI5   Çocuk seviyesinde\n/EL10   Temel ama biraz detaylı")
    assert [o.komut for o in s] == ["ELI5", "EL10"]
    assert s[1].aciklama == "Temel ama biraz detaylı"
    assert s[1].metin == "EL10   Temel ama biraz detaylı"  # FastKeys "/" hariç tüm satırı gönderir


def test_cok_satirli_ve_aciklama_ayraci():
    s = secenekleri_ayir("Rol::Sen bir uzmansın.\nKurallar:\n- kısa\n/Kod::İncele\nve düzelt")
    assert len(s) == 2
    assert s[0].aciklama == "Rol" and s[0].komut == ""
    assert s[0].metin == "Sen bir uzmansın.\nKurallar:\n- kısa"
    assert s[1].metin == "İncele\nve düzelt"


def test_tek_parca_metin_ve_sekme_ayraci():
    s = secenekleri_ayir("notepad.exe")
    assert len(s) == 1 and s[0].aciklama == "notepad.exe" and s[0].metin == "notepad.exe"
    s = secenekleri_ayir("/x\tAçıklama")
    assert s[0].komut == "x" and s[0].aciklama == "Açıklama"


def test_varsayilan_dosya_temiz():
    sonuc = dosyayi_ayristir(VARSAYILAN.read_text(encoding="utf-8"))
    assert sonuc.uyarilar == []
    adlar = [s.ad for s in sonuc.sekmeler]
    assert adlar.count("Soru") == 2  # FastKeys'teki iki "Soru" sekmesi ayrı kalır
    acikla = next(s for s in sonuc.sekmeler if s.ad == "Açıkla").dizeler[0]
    assert acikla.dize == "!.." and acikla.aciklama == "Açıklama Seviyeleri (9 adet)"
    assert len(acikla.secenekler) == 9 and acikla.mod == "Send"


def test_renk_ve_mod():
    sonuc = dosyayi_ayristir("@sekme A | #FF00AA\n@dize :x | Açık | Run\nnotepad\n@sekme B | kırmızı\n@dize :y\nz")
    assert sonuc.sekmeler[0].renk == "#ff00aa"
    assert sonuc.sekmeler[0].dizeler[0].mod == "Run"
    assert sonuc.sekmeler[1].renk is None
    assert len(sonuc.uyarilar) == 1 and "3." not in sonuc.uyarilar[0] and "4. satır" in sonuc.uyarilar[0]


def test_bozuk_dosya_uyarilari():
    sonuc = dosyayi_ayristir("rastgele metin\nbaşka satır")
    assert sonuc.bos and sonuc.uyarilar

    sonuc = dosyayi_ayristir("@dize :x | sekmesiz\nmetin\n@sekme A\nsahipsiz satır\n@dize | boş\nyutulur\n@dize :y\nok")
    assert [s.ad for s in sonuc.sekmeler] == ["Diğer", "A"]
    assert [d.dize for d in sonuc.sekmeler[1].dizeler] == [":y"]
    metin = " ".join(sonuc.uyarilar)
    assert "1. satır" in metin and "4. satır" in metin and "5. satır" in metin


def test_kodlamalar_ve_satir_sonlari():
    metin = "@sekme Öğren\r\n@dize :öğren | Şçğüİı\r\n/a   b\r\n"
    for ham in (metin.encode("utf-8"), metin.encode("utf-8-sig"), metin.encode("cp1254"), metin.encode("utf-16")):
        sonuc = dosyayi_ayristir(metni_coz(ham))
        d = sonuc.sekmeler[0].dizeler[0]
        assert sonuc.sekmeler[0].ad == "Öğren" and d.aciklama == "Şçğüİı" and d.secenekler[0].metin == "a   b"
