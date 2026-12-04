"""Metin Genişletici girişlerini konu gruplarında toplayan plan ve denetimleri.

Bir grup, FastKeys'in çoklu seçim menüsüdür: tek tetikleyici (ör. ":sor"), içinde
"KOD   Açıklama::metin" seçenekleri. Gruba bütün bir eski giriş (Parca) ya da eski bir
girişin tek bir seçeneği (Sec) katılabilir; metinler değişmez. Ad, girişi olduğu gibi
bırakıp yalnız tetikleyicisini (ve istenirse açıklamasını) değiştirir.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .fdb import FdbSekme, Kayit
from .veri import secenekleri_ayir

ALAN_SINIRI = 8190      # FastKeys içerik alanı (UTF-16 birimi, ¶ dahil); dört giriş tam bu uzunlukta kesik
GRUP_BUTCESI = 7800     # gruplar için güvenlik payı bırakılmış üst sınır
EN_FAZLA_SECENEK = 10   # menüde 1–10 tuşlarıyla seçilebilsin
KODSUZ_SINIR = 80       # kodsuz seçenek menüde kendi metniyle görünür; tek satır ve kısa olmalı
GRUP_BAYRAKLARI = ["0", "0", "0", "0", "0", "1", "0", ""]   # alan 3–10, :derin'deki gibi
BICIM_ALANI = 14                                            # 0 düz / 1 HTML / 2 RTF
OZEL_KOMUT = re.compile(r"[\^+!#]?\{(?:Backspace|BS|Space|Enter|Tab|Left|Right|Up|Down|Home|End|Del|Delete|vk\w+)"
                        r"(?: \d+)?\}|%A_\w+%", re.IGNORECASE)


@dataclass
class Parca:
    eski: str                       # gruba bütünüyle katılan eski tetikleyici
    kod: str                        # menüde öne çıkan kısa ad
    etiket: str | list[str]         # tek etiket ya da her seçenek için bir etiket


@dataclass
class Sec:
    eski: str                       # seçeneğin geldiği eski tetikleyici
    no: int                         # eski girişteki sırası (0'dan)
    kod: str = ""                   # boşsa seçenek menüde kendi metniyle görünür
    etiket: str = ""


@dataclass
class Grup:
    dize: str
    aciklama: str
    parcalar: list[Parca | Sec]


@dataclass
class Tek:
    eski: str                       # olduğu gibi kalan giriş (yalnız sekmesi değişebilir)


@dataclass
class Ad:
    eski: str                       # içeriği aynen kalan giriş
    yeni: str                       # yeni tetikleyici
    aciklama: str | None = None     # verilirse FastKeys'teki açıklama da değişir
    kesik: bool = False             # metni FastKeys sınırında kesilmiş (raporda işaretlenir)
    bol: bool = False               # alt satırlar ayrı seçenek olur (başlarına "/" eklenir)


@dataclass
class YeniSekme:
    ad: str
    ogeler: list[Grup | Tek | Ad]


@dataclass
class Plan:
    sekmeler: list[YeniSekme]
    kopyalar: dict[str, str] = field(default_factory=dict)      # eski -> içinde zaten bulunduğu giriş
    silinecekler: dict[str, str] = field(default_factory=dict)  # eski -> gerekçe
    tetik_oneki: str = ""                                       # doluysa her tetikleyici bununla başlar


@dataclass
class GrupSecenegi:
    kod: str
    etiket: str
    metin: str
    eski: str
    no: int = -1                    # Sec'ten geldiyse eski girişteki sırası


def utf16_uzunluk(metin: str) -> int:
    return len(metin.encode("utf-16-le")) // 2


def kayit_secenekleri(kayit: Kayit) -> list[str]:
    return [o.metin for o in secenekleri_ayir(kayit.icerik.strip("\n"))]


def grup_secenekleri(grup: Grup, kayitlar: dict[str, Kayit]) -> list[GrupSecenegi]:
    sonuc = []
    for p in grup.parcalar:
        if isinstance(p, Sec):
            metin = kayit_secenekleri(kayitlar[p.eski])[p.no]
            sonuc.append(GrupSecenegi(kod=p.kod, etiket=p.etiket, metin=metin, eski=p.eski, no=p.no))
            continue
        metinler = kayit_secenekleri(kayitlar[p.eski])
        if isinstance(p.etiket, list):
            etiketler = p.etiket
        elif len(metinler) == 1:
            etiketler = [p.etiket]
        else:
            etiketler = [f"{p.etiket} ({i})" for i in range(1, len(metinler) + 1)]
        kodlar = [p.kod] if len(metinler) == 1 else [f"{p.kod}{i}" for i in range(1, len(metinler) + 1)]
        for kod, etiket, metin in zip(kodlar, etiketler, metinler):
            sonuc.append(GrupSecenegi(kod=kod, etiket=etiket, metin=metin, eski=p.eski))
    return sonuc


def grup_metni(grup: Grup, kayitlar: dict[str, Kayit]) -> str:
    """Grubun FastKeys içerik metni (satır sonu "\\n"). İlk seçenekte "/" yok, FastKeys'teki gibi."""
    satirlar = []
    for i, s in enumerate(grup_secenekleri(grup, kayitlar)):
        satir = f"{s.kod}   {s.etiket}::{s.metin}" if s.kod else s.metin
        satirlar.append(("" if i == 0 else "/") + satir)
    return "\n".join(satirlar)


def grup_bicimi(grup: Grup, kayitlar: dict[str, Kayit]) -> str:
    """Parçalardan biri biçimliyse (HTML) grup da biçimli; hepsi düzse düz."""
    bicimler = {kayitlar[p.eski].alanlar[BICIM_ALANI] for p in grup.parcalar}
    return "1" if "1" in bicimler else bicimler.pop()


def ozel_komut_var(metin: str) -> bool:
    """FastKeys'in düz gönderimde tuşa çevirdiği yazımlar ({Backspace}, ^{...}, %A_...%)."""
    return bool(OZEL_KOMUT.search(metin))


def grup_kaydi(grup: Grup, kayitlar: dict[str, Kayit]) -> Kayit:
    """Grubun FastKeys kaydı; bayraklar kullanıcının kendi gruplarındaki (:derin) gibi, biçim parçalarınki."""
    return Kayit(["1", grup.dize, ham_alan(grup_metni(grup, kayitlar)), *GRUP_BAYRAKLARI,
                  grup.aciklama, "Send", "0", grup_bicimi(grup, kayitlar), "0"])


def bolunmus_icerik(icerik: str) -> str:
    """Her satırı ayrı seçenek yapar: alt satırların başına "/" ekler (boş satırlar atlanır)."""
    satirlar = [s for s in icerik.strip("\n").split("\n") if s.strip()]
    return "\n".join(s if i == 0 or s.startswith("/") else "/" + s for i, s in enumerate(satirlar))


def ad_kaydi(ad: Ad, kayitlar: dict[str, Kayit]) -> Kayit:
    alanlar = list(kayitlar[ad.eski].alanlar)
    alanlar[1] = ad.yeni
    if ad.aciklama is not None:
        alanlar[11] = ad.aciklama
    if ad.bol:
        alanlar[2] = ham_alan(bolunmus_icerik(kayitlar[ad.eski].icerik))
    return Kayit(alanlar)


def plan_sekmeleri(plan: Plan, kayitlar: dict[str, Kayit]) -> list[FdbSekme]:
    """Planın yeni sekme düzeni: gruplar yeni kayıt olur, tek kalanlar olduğu gibi taşınır."""
    def kayit(o):
        if isinstance(o, Grup):
            return grup_kaydi(o, kayitlar)
        if isinstance(o, Ad):
            return ad_kaydi(o, kayitlar)
        return kayitlar[o.eski]
    return [FdbSekme(ad=s.ad, kayitlar=[kayit(o) for o in s.ogeler]) for s in plan.sekmeler]


def ham_alan(metin: str) -> str:
    return metin.replace("\n", "¶")


def son_tetikleyiciler(plan: Plan) -> list[str]:
    return [o.dize if isinstance(o, Grup) else o.yeni if isinstance(o, Ad) else o.eski
            for s in plan.sekmeler for o in s.ogeler]


def tekrarlar(plan: Plan, kayitlar: dict[str, Kayit]) -> dict[tuple[str, int], str]:
    """Seçenek seçenek dağıtılan girişlerde yerleştirilmeyen seçenek -> aynı metnin bulunduğu tetikleyici.

    Yalnız birebir aynı metin tekrar sayılır; karşılığı yoksa seçenek eksik demektir (denetle yakalar).
    """
    yerlesen: dict[str, str] = {}
    secilen: dict[str, set[int]] = {}
    for s in plan.sekmeler:
        for o in s.ogeler:
            if isinstance(o, Grup):
                for p in o.parcalar:
                    if p.eski not in kayitlar:
                        continue
                    metinler = kayit_secenekleri(kayitlar[p.eski])
                    if isinstance(p, Sec):
                        secilen.setdefault(p.eski, set()).add(p.no)
                        if 0 <= p.no < len(metinler):
                            yerlesen.setdefault(metinler[p.no], o.dize)
                    else:
                        for m in metinler:
                            yerlesen.setdefault(m, o.dize)
            elif o.eski in kayitlar:
                hedef = o.yeni if isinstance(o, Ad) else o.eski
                for m in kayit_secenekleri(kayitlar[o.eski]):
                    yerlesen.setdefault(m, hedef)
    sonuc = {}
    for eski, nolar in secilen.items():
        for no, m in enumerate(kayit_secenekleri(kayitlar[eski])):
            if no not in nolar and m in yerlesen:
                sonuc[(eski, no)] = yerlesen[m]
    return sonuc


def _sec_hatalari(grup: Grup, p: Sec, metin: str) -> list[str]:
    yer = f"{grup.dize}: {p.eski}#{p.no}"
    if not p.kod:
        if "\n" in metin or len(metin) > KODSUZ_SINIR:
            return [f"{yer} uzun ya da çok satırlı, kod ve etiket gerekli"]
        return []
    hatalar = []
    if "::" in metin:
        hatalar.append(f"{yer} içinde '::' var, menü etiketini bozar")
    if not p.etiket.strip() or "::" in p.etiket or "\n" in p.etiket:
        hatalar.append(f"{yer} etiketi boş ya da geçersiz")
    return hatalar


def denetle(plan: Plan, kayitlar: dict[str, Kayit]) -> list[str]:
    """Plan hatalarını döndürür; boş liste = plan uygulanabilir."""
    hatalar = []
    yer: dict[str, list[str]] = {}
    secim: dict[str, list[int]] = {}

    def isaretle(eski: str, nerede: str):
        yer.setdefault(eski, []).append(nerede)

    for s in plan.sekmeler:
        for o in s.ogeler:
            if isinstance(o, Tek):
                isaretle(o.eski, f"{s.ad} (tek)")
            elif isinstance(o, Ad):
                isaretle(o.eski, o.yeni)
            else:
                for p in o.parcalar:
                    if isinstance(p, Sec):
                        secim.setdefault(p.eski, []).append(p.no)
                    else:
                        isaretle(p.eski, o.dize)
    for eski, kaynak in plan.kopyalar.items():
        isaretle(eski, f"kopya: {kaynak}")
        if kaynak not in yer and kaynak not in kayitlar:
            hatalar.append(f"{eski}: kopyası sayılan '{kaynak}' yok")
    for eski in plan.silinecekler:
        isaretle(eski, "silme önerisi")

    for eski, yerler in yer.items():
        if eski not in kayitlar:
            hatalar.append(f"{eski}: dosyada böyle bir giriş yok")
        elif len(yerler) > 1:
            hatalar.append(f"{eski}: birden fazla yerde ({', '.join(yerler)})")
        elif eski in secim:
            hatalar.append(f"{eski}: hem bütün olarak ({yerler[0]}) hem seçenek seçenek dağıtılmış")
    tekrar = tekrarlar(plan, kayitlar)
    for eski, nolar in secim.items():
        if eski not in kayitlar:
            hatalar.append(f"{eski}: dosyada böyle bir giriş yok")
            continue
        adet = len(kayit_secenekleri(kayitlar[eski]))
        for no in sorted(set(nolar)):
            if not 0 <= no < adet:
                hatalar.append(f"{eski}#{no}: böyle bir seçenek yok ({adet} seçenek var)")
            elif nolar.count(no) > 1:
                hatalar.append(f"{eski}#{no}: birden fazla yerde")
        for no in range(adet):
            if no not in nolar and (eski, no) not in tekrar:
                hatalar.append(f"{eski}#{no}: planda yer almıyor")
    for eski in kayitlar:
        if eski not in yer and eski not in secim:
            hatalar.append(f"{eski}: planda yer almıyor")

    for s in plan.sekmeler:
        for o in s.ogeler:
            if isinstance(o, Ad) and o.bol and o.eski in kayitlar and "::" in kayitlar[o.eski].icerik:
                hatalar.append(f"{o.yeni}: bölünecek içerikte '::' var")
            if not isinstance(o, Grup) or any(p.eski not in kayitlar for p in o.parcalar):
                continue
            bicim = grup_bicimi(o, kayitlar)
            for p in o.parcalar:
                k = kayitlar[p.eski]
                if k.alanlar[BICIM_ALANI] != bicim and ozel_komut_var(k.icerik):
                    hatalar.append(f"{o.dize}: {p.eski} düz biçimde tuş komutu içeriyor, biçimli grupta bozulur")
            gecersiz = False
            for p in o.parcalar:
                k = kayitlar[p.eski]
                if k.mod != "Send":
                    hatalar.append(f"{o.dize}: {p.eski} '{k.mod}' kipinde, gruba alınamaz")
                if isinstance(p, Sec):
                    metinler = kayit_secenekleri(k)
                    if 0 <= p.no < len(metinler):
                        hatalar.extend(_sec_hatalari(o, p, metinler[p.no]))
                    else:
                        gecersiz = True
                    continue
                if "::" in k.icerik:
                    hatalar.append(f"{o.dize}: {p.eski} içinde '::' var, menü etiketini bozar")
                if isinstance(p.etiket, list) and len(p.etiket) != len(kayit_secenekleri(k)):
                    hatalar.append(f"{o.dize}: {p.eski} için {len(kayit_secenekleri(k))} etiket gerekli")
            if gecersiz:
                continue
            secenekler = grup_secenekleri(o, kayitlar)
            if len(secenekler) > EN_FAZLA_SECENEK:
                hatalar.append(f"{o.dize}: {len(secenekler)} seçenek (en fazla {EN_FAZLA_SECENEK})")
            kodlar = [x.kod for x in secenekler if x.kod or x.no < 0]
            if any(not k or any(c.isspace() for c in k) for k in kodlar):
                hatalar.append(f"{o.dize}: kod boş ya da boşluk içeriyor (menüde açıklamayla karışır)")
            if len(set(kodlar)) != len(kodlar):
                hatalar.append(f"{o.dize}: aynı kod iki kez kullanılmış")
            uzunluk = utf16_uzunluk(ham_alan(grup_metni(o, kayitlar)))
            if uzunluk > GRUP_BUTCESI:
                hatalar.append(f"{o.dize}: {uzunluk} karakter (sınır {GRUP_BUTCESI})")

    tetikler = son_tetikleyiciler(plan)
    if len(set(tetikler)) != len(tetikler):
        hatalar.append("aynı tetikleyici iki kez kullanılmış")
    if plan.tetik_oneki:
        for t in tetikler:
            if not t.startswith(plan.tetik_oneki) or len(t) <= len(plan.tetik_oneki) or any(c.isspace() for c in t):
                hatalar.append(f"'{t}': tetikleyici '{plan.tetik_oneki}kelime' biçiminde değil")
    for a in tetikler:
        for b in tetikler:
            if a != b and b.startswith(a):
                hatalar.append(f"tetikleyici çakışması: '{a}' yazılınca '{b}' yazılamadan tetiklenebilir")
    return hatalar


def ic_ice_tetikleyiciler(plan: Plan) -> list[tuple[str, str]]:
    """Biri diğerinin ortasında geçen tetikleyiciler (kelime içi tetikleme açıksa sorun olur)."""
    tetikler = son_tetikleyiciler(plan)
    return [(a, b) for a in tetikler for b in tetikler if a != b and a in b and not b.startswith(a)]
