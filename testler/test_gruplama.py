from pano.fdb import Kayit
from pano.gruplama import Grup, Parca, Plan, Tek, YeniSekme, denetle, grup_metni
from pano.veri import secenekleri_ayir


def kayit(dize, icerik, mod="Send"):
    alanlar = ["1", dize, icerik.replace("\n", "¶")] + ["0"] * 8 + ["Açıklama", mod, "0", "1", "0"]
    return Kayit(alanlar)


KAYITLAR = {k.dize: k for k in [
    kayit("!kısalt", "Bu metni kısalt:\nçok satırlı"),
    kayit("!mizah", "Kelime oyunu yap\n/Mizah ekle"),
    kayit("gog", "https://www.google.com.tr/", "Run"),
    kayit("dataa", "```LIST\nlink:: [[x]]\n```"),
    kayit("eski", "geç"),
]}


def plan(*ogeler, **ek):
    return Plan(sekmeler=[YeniSekme("Yazım", list(ogeler))], **ek)


YAZ = Grup(":yaz", "Metni Yeniden Yaz", [
    Parca("!kısalt", "KISALT", "Kısalt"),
    Parca("!mizah", "MİZAH", ["Kelime oyunu", "Mizah ekle"]),
])


def test_grup_metni_pano_ve_fastkeys_bicimine_uyar():
    metin = grup_metni(YAZ, KAYITLAR)
    assert metin.split("\n")[0] == "KISALT   Kısalt::Bu metni kısalt:"
    secenekler = secenekleri_ayir(metin)
    assert [(o.komut, o.aciklama) for o in secenekler] == [
        ("KISALT", "Kısalt"), ("MİZAH1", "Kelime oyunu"), ("MİZAH2", "Mizah ekle")]
    assert secenekler[0].metin == "Bu metni kısalt:\nçok satırlı"


def test_eksiksiz_plan_hatasiz():
    p = plan(YAZ, Tek("gog"), Tek("dataa"), kopyalar={}, silinecekler={"eski": "boş"})
    assert denetle(p, KAYITLAR) == []


def test_eksik_cift_ve_uygunsuz_girisler_yakalanir():
    p = plan(Grup(":x", "X", [Parca("gog", "G", "Google"), Parca("dataa", "D", "Dataview")]),
             Tek("!kısalt"), Tek("!kısalt"))
    hatalar = " | ".join(denetle(p, KAYITLAR))
    assert "Run" in hatalar and "'::'" in hatalar
    assert "!kısalt: birden fazla yerde" in hatalar
    assert "!mizah: planda yer almıyor" in hatalar


def test_onek_cakismasi_yakalanir():
    kayitlar = dict(KAYITLAR, **{"!d": kayit("!d", "x"), "!doğru": kayit("!doğru", "y")})
    p = plan(YAZ, Tek("gog"), Tek("dataa"), Tek("!d"), Tek("!doğru"), silinecekler={"eski": ""})
    assert any("çakışması" in h and "'!d'" in h for h in denetle(p, kayitlar))


def test_bosluklu_kod_yakalanir():
    p = plan(Grup(":yaz", "Y", [Parca("!kısalt", "NE KISALT", "Kısalt"), Parca("!mizah", "M", "Mizah")]),
             Tek("gog"), Tek("dataa"), silinecekler={"eski": ""})
    assert any("boşluk" in h for h in denetle(p, KAYITLAR))


def test_plan_sekmeleri_pano_dosyasina_kayipsiz_gecer():
    from pano.fdb import prompt_dosyasina
    from pano.gruplama import plan_sekmeleri
    from pano.veri import dosyayi_ayristir

    p = plan(YAZ, Tek("gog"), Tek("dataa"))
    sekmeler = plan_sekmeleri(p, KAYITLAR)
    grup = sekmeler[0].kayitlar[0]
    assert len(grup.alanlar) == 16 and grup.dize == ":yaz" and grup.aciklama == "Metni Yeniden Yaz"
    assert sekmeler[0].kayitlar[1] is KAYITLAR["gog"]
    sonuc = dosyayi_ayristir(prompt_dosyasina(sekmeler))
    assert sonuc.uyarilar == []
    dizeler = sonuc.sekmeler[0].dizeler
    assert [d.dize for d in dizeler] == [":yaz", "gog", "dataa"]
    assert [o.komut for o in dizeler[0].secenekler] == ["KISALT", "MİZAH1", "MİZAH2"]
    assert dizeler[1].mod == "Run"


# --- seçenek seçenek dağıtma, yeniden adlandırma, tekrarlar ---

KARISIK = {k.dize: k for k in [
    kayit("fgh", "Türkçeye çevir\n/Uzun çeviri istemi:\nçok satırlı\n/Kısa ek\n/Türkçeye çevir"),
    kayit("deş", "Kısa ek\n/Başka istem"),
    kayit(":karar", "SWOT   SWOT analizi\nPROS   Artı-eksi\n/decide   Karar ver"),
    kayit("gtt", "https://trends.google.com", "Run"),
]}


def karisik_plan(*ogeler):
    return Plan(sekmeler=[YeniSekme("Çeviri", list(ogeler))], tetik_oneki=":")


def test_secenekler_dagitilir_tekrar_bir_kez_yerlesir():
    from pano.gruplama import Ad, Sec, tekrarlar
    p = karisik_plan(
        Grup(":türkçe", "Türkçe", [Sec("fgh", 0, "TR", "Türkçeye çevir"), Sec("fgh", 1, "UZUN", "Uzun çeviri")]),
        Grup(":ek", "Ekler", [Sec("fgh", 2), Sec("deş", 1, "BAŞKA", "Başka istem")]),
        Ad(":karar", ":karar", bol=True), Ad("gtt", ":gündem"))
    assert denetle(p, KARISIK) == []
    # fgh#3 aynı metin fgh#0 ile, deş#0 aynı metin fgh#2 ile -> tekrar
    assert tekrarlar(p, KARISIK) == {("fgh", 3): ":türkçe", ("deş", 0): ":ek"}
    metin = grup_metni(p.sekmeler[0].ogeler[1], KARISIK)
    assert metin == "Kısa ek\n/BAŞKA   Başka istem::Başka istem"


def test_eksik_secenek_ve_kodsuz_uzun_secenek_yakalanir():
    from pano.gruplama import Ad, Sec
    p = karisik_plan(
        Grup(":türkçe", "Türkçe", [Sec("fgh", 0, "TR", "Türkçeye çevir"), Sec("fgh", 1)]),
        Grup(":ek", "Ekler", [Sec("deş", 1, "B", "Başka")]),
        Ad(":karar", ":karar"), Ad("gtt", ":gündem"))
    hatalar = " | ".join(denetle(p, KARISIK))
    assert "fgh#2: planda yer almıyor" in hatalar
    assert "fgh#1 uzun ya da çok satırlı" in hatalar


def test_iki_nokta_kurali_ve_bicim_karisimi_yakalanir():
    from pano.gruplama import Ad, Sec
    duz = dict(KARISIK, tarih=Kayit(["1", "tarih", "%A_DD%"] + ["0"] * 8 + ["Tarih", "Send", "0", "0", "0"]))
    p = karisik_plan(
        Grup(":türkçe", "Türkçe", [Sec("fgh", 0, "TR", "Türkçe"), Sec("fgh", 1, "U", "Uzun"),
                                   Sec("fgh", 2), Sec("deş", 1, "B", "Başka"), Sec("tarih", 0)]),
        Ad(":karar", ":karar"), Ad("gtt", "gündem"))
    hatalar = " | ".join(denetle(p, duz))
    assert "tarih düz biçimde tuş komutu içeriyor" in hatalar
    assert "'gündem': tetikleyici ':kelime' biçiminde değil" in hatalar


def test_ad_yalniz_tetikleyiciyi_degistirir_bol_alt_satirlari_ayirir():
    from pano.gruplama import Ad, ad_kaydi
    yeni = ad_kaydi(Ad(":karar", ":karar", aciklama="Karar (3 adet)", bol=True), KARISIK)
    eski = KARISIK[":karar"]
    assert yeni.aciklama == "Karar (3 adet)" and yeni.alanlar[3:11] == eski.alanlar[3:11]
    assert [o.komut for o in secenekleri_ayir(yeni.icerik)] == ["SWOT", "PROS", "decide"]
    gtt = ad_kaydi(Ad("gtt", ":gündem"), KARISIK)
    assert gtt.dize == ":gündem" and gtt.alanlar[2:] == KARISIK["gtt"].alanlar[2:]
