"""Prompt dosyasını okur ve panonun göstereceği yapıya çevirir.

Dosya biçimi (Not Defteri ile düzenlenir):

    (ilk @sekme satırından önceki her şey açıklamadır, okunmaz)
    @sekme Açıkla
    @dize !.. | Açıklama Seviyeleri (9 adet)
    ELI5   Çocuk seviyesinde basit anlat
    /EL10   Temel ama biraz detaylı

@dize satırının altındaki metin, FastKeys'teki metnin aynısıdır. FastKeys'te
olduğu gibi satır başındaki "/" yeni bir seçenek başlatır; ilk seçenekte "/"
olmayabilir. "açıklama::metin" yazılırsa menüde açıklama görünür, metin gönderilir.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

AYRAC = "/"           # FastKeys çoklu seçim ayracı
ACIKLAMA_AYRACI = "::"  # FastKeys açıklama ayracı
VARSAYILAN_MOD = "Send"

_SEKME = re.compile(r"^@sekme\b[ \t]*(.*)$", re.IGNORECASE)
_DIZE = re.compile(r"^@dize\b[ \t]*(.*)$", re.IGNORECASE)
_RENK = re.compile(r"^#[0-9a-fA-F]{6}$")
# Komut ile açıklamayı ayıran boşluk: sekme ya da en az iki boşluk
_KOMUT_ACIKLAMA = re.compile(r"^(\S+)(?:\t+|[ ]{2,})(.+)$")


@dataclass
class Secenek:
    komut: str          # menüde öne çıkan kısım (ör. "EL10"); yoksa boş
    aciklama: str       # komutun yanındaki açıklama ya da tüm etiket
    metin: str          # kopyalanacak metin = FastKeys'in göndereceği metin


@dataclass
class Dize:
    dize: str
    aciklama: str
    mod: str
    secenekler: list[Secenek]
    satir: int


@dataclass
class Sekme:
    ad: str
    renk: str | None
    dizeler: list[Dize] = field(default_factory=list)


@dataclass
class Sonuc:
    sekmeler: list[Sekme]
    uyarilar: list[str]

    @property
    def bos(self) -> bool:
        return not any(s.dizeler for s in self.sekmeler)


def metni_coz(ham: bytes) -> str:
    """UTF-8 (BOM'lu/BOM'suz) dener; olmazsa Türkçe Windows kodlaması."""
    if ham[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return ham.decode("utf-16", errors="replace")
    try:
        return ham.decode("utf-8-sig")
    except UnicodeDecodeError:
        return ham.decode("cp1254", errors="replace")


def secenekleri_ayir(govde: str) -> list[Secenek]:
    """FastKeys mantığıyla gövdeyi seçeneklere böler."""
    satirlar = govde.split("\n")
    parcalar: list[list[str]] = []
    for satir in satirlar:
        if satir.startswith(AYRAC) or not parcalar:
            parcalar.append([satir[len(AYRAC):] if satir.startswith(AYRAC) else satir])
        else:
            parcalar[-1].append(satir)

    secenekler = []
    for parca in parcalar:
        metin = "\n".join(parca).strip()
        if not metin:
            continue
        secenekler.append(_secenek(metin))
    return secenekler


def _secenek(metin: str) -> Secenek:
    ilk = metin.split("\n", 1)[0].strip()
    if ACIKLAMA_AYRACI in ilk:
        etiket, _, gonderilen = metin.partition(ACIKLAMA_AYRACI)
        eslesme = _KOMUT_ACIKLAMA.match(etiket.strip())
        if eslesme:
            return Secenek(komut=eslesme.group(1), aciklama=eslesme.group(2).strip(), metin=gonderilen.strip())
        return Secenek(komut="", aciklama=etiket.strip(), metin=gonderilen.strip())
    eslesme = _KOMUT_ACIKLAMA.match(ilk)
    if eslesme:
        return Secenek(komut=eslesme.group(1), aciklama=eslesme.group(2).strip(), metin=metin)
    return Secenek(komut="", aciklama=ilk, metin=metin)


def dosyayi_ayristir(metin: str) -> Sonuc:
    sekmeler: list[Sekme] = []
    uyarilar: list[str] = []
    aktif: Dize | None = None
    govde: list[str] = []
    sahipsiz_satir: int | None = None

    def kapat():
        nonlocal aktif, govde
        if aktif is not None:
            aktif.secenekler = secenekleri_ayir("\n".join(govde).strip("\n"))
        aktif, govde = None, []

    for no, satir in enumerate(metin.replace("\r\n", "\n").replace("\r", "\n").split("\n"), start=1):
        sekme = _SEKME.match(satir)
        dize = _DIZE.match(satir)
        if sekme:
            kapat()
            ad, renk = _ad_ve_renk(sekme.group(1), no, uyarilar)
            sekmeler.append(Sekme(ad=ad or f"Sekme {len(sekmeler) + 1}", renk=renk))
        elif dize:
            kapat()
            alanlar = [a.strip() for a in dize.group(1).split("|")]
            if not alanlar[0]:
                uyarilar.append(f"{no}. satırda @dize yazılmış ama dize (ör. :derin) boş. Bu giriş gösterilmedi.")
                aktif = Dize("", "", VARSAYILAN_MOD, [], no)  # altındaki metni yutsun
                continue
            if not sekmeler:
                uyarilar.append(f"{no}. satırdaki {alanlar[0]} için üstte bir @sekme satırı yok; 'Diğer' başlığı altında gösterildi.")
                sekmeler.append(Sekme(ad="Diğer", renk=None))
            aktif = Dize(
                dize=alanlar[0],
                aciklama=alanlar[1] if len(alanlar) > 1 else "",
                mod=alanlar[2] if len(alanlar) > 2 and alanlar[2] else VARSAYILAN_MOD,
                secenekler=[],
                satir=no,
            )
            sekmeler[-1].dizeler.append(aktif)
        elif aktif is not None:
            govde.append(satir)
        elif sekmeler and satir.strip() and sahipsiz_satir is None:
            sahipsiz_satir = no
    kapat()

    if sahipsiz_satir is not None:
        uyarilar.append(
            f"{sahipsiz_satir}. satırdaki metin bir @dize satırına bağlı değil, panoda gösterilmedi. "
            "Metnin üstüne '@dize :tetikleyici | Açıklama' satırı ekleyin."
        )
    if not any(s.dizeler for s in sekmeler):
        uyarilar.insert(0, "Dosyada hiç '@sekme' ve '@dize' satırı bulunamadı.")
    return Sonuc(sekmeler=sekmeler, uyarilar=uyarilar)


def _ad_ve_renk(alan: str, no: int, uyarilar: list[str]) -> tuple[str, str | None]:
    ad, _, renk = alan.partition("|")
    renk = renk.strip()
    if renk and not _RENK.match(renk):
        uyarilar.append(f"{no}. satırdaki renk '{renk}' anlaşılamadı (örnek doğru yazım: #00ff9c). Otomatik renk kullanıldı.")
        renk = ""
    return ad.strip(), (renk.lower() or None)


def sozluge(sonuc: Sonuc) -> dict:
    """Arayüze gönderilecek sade yapı."""
    return {
        "sekmeler": [
            {
                "ad": s.ad,
                "renk": s.renk,
                "dizeler": [
                    {
                        "dize": d.dize,
                        "aciklama": d.aciklama,
                        "mod": d.mod,
                        "secenekler": [
                            {"komut": o.komut, "aciklama": o.aciklama, "metin": o.metin}
                            for o in d.secenekler
                        ],
                    }
                    for d in s.dizeler
                ],
            }
            for s in sonuc.sekmeler
        ],
        "uyarilar": sonuc.uyarilar,
    }
