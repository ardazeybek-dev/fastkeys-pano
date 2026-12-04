"""FastKeys veri dosyası (.fdb) okuyucu ve pano prompt dosyasına dönüştürücü.

Biçim (FastKeys 6, dosyadan çözüldü):
- UTF-8 (BOM'lu), satır sonu CRLF.
- Bölümler tek başına "‼" satırıyla ayrılır. Her "‼" satırından hemen önceki satır, bir sonraki
  bölümün sekme adlarıdır ("Analiz|Açıkla|..."). Bölüm "∟" satırıyla biter.
- Bölüm içinde sekmeler tek başına "→" satırıyla ayrılır.
- Kayıt alanları "•" ile ayrılır; çok satırlı içerikte satır sonu "¶" olarak yazılır.
- Metin Genişletici kaydı 16 alandır: [1] dize, [2] içerik, [11] açıklama, [12] gönderim modu.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

BOLUM = "‼"
SEKME = "→"
SON = "∟"
ALAN = "•"
SATIR = "¶"
METIN_GENISLETICI_ALAN_SAYISI = 16


@dataclass
class Kayit:
    alanlar: list[str]

    @property
    def dize(self) -> str:
        return self.alanlar[1]

    @property
    def icerik(self) -> str:
        return self.alanlar[2].replace(SATIR, "\n")

    @property
    def aciklama(self) -> str:
        return self.alanlar[11].strip()

    @property
    def mod(self) -> str:
        return self.alanlar[12]


@dataclass
class FdbSekme:
    ad: str
    kayitlar: list[Kayit] = field(default_factory=list)


@dataclass
class Bolum:
    adlar: list[str]
    satirlar: list[str]          # bölümün ham satırları (yazarken aynen korunur)


def bolumleri_oku(yol: Path) -> list[Bolum]:
    ham = yol.read_bytes().decode("utf-8-sig")
    satirlar = ham.split("\r\n") if "\r\n" in ham else ham.split("\n")
    isaretler = [i for i, s in enumerate(satirlar) if s == BOLUM]
    bolumler = []
    for n, i in enumerate(isaretler):
        # Bölümün sekme adları "‼" satırından hemen önceki satırdır
        son = isaretler[n + 1] - 1 if n + 1 < len(isaretler) else len(satirlar)
        bolumler.append(Bolum(adlar=satirlar[i - 1].split("|") if i else [], satirlar=satirlar[i + 1:son]))
    return bolumler


def _metin_genisletici_kaydi_mi(satir: str) -> bool:
    return satir.count(ALAN) == METIN_GENISLETICI_ALAN_SAYISI - 1


def _sekme_adi(ham: str) -> str:
    # FastKeys sekme adını Windows sekmesinde gösterir: tek "&" kısayol harfi işaretidir, "&&" ekranda "&" olur
    return ham.strip().replace("&&", "&")


def metin_genisletici(yol: Path) -> list[FdbSekme]:
    """Metin Genişletici bölümünü sekmeleriyle döndürür."""
    bolumler = bolumleri_oku(yol)
    hedef = max(bolumler, key=lambda b: sum(1 for s in b.satirlar if _metin_genisletici_kaydi_mi(s)))
    sekmeler = [FdbSekme(ad=(_sekme_adi(hedef.adlar[0]) if hedef.adlar else "Sekme 1"))]
    for satir in hedef.satirlar:
        if satir == SEKME:
            sira = len(sekmeler)
            ad = _sekme_adi(hedef.adlar[sira]) if sira < len(hedef.adlar) else f"Sekme {sira + 1}"
            sekmeler.append(FdbSekme(ad=ad))
        elif _metin_genisletici_kaydi_mi(satir):
            sekmeler[-1].kayitlar.append(Kayit(satir.split(ALAN)))
    return sekmeler


def metin_genisletici_yaz(kaynak: Path, sekmeler: list[FdbSekme]) -> bytes:
    """Kaynak dosyanın Metin Genişletici bölümünü verilen sekmelerle değiştirir.

    Sekme adları satırı ile bölüm gövdesi yeniden yazılır; "∟" ve diğer bölümler bayt bayt aynı kalır.
    Kaynak dosyaya dokunulmaz, yeni dosyanın baytları döndürülür.
    """
    ham = kaynak.read_bytes()
    bom = ham.startswith(b"\xef\xbb\xbf")
    metin = ham.decode("utf-8-sig")
    ayirici = "\r\n" if "\r\n" in metin else "\n"
    satirlar = metin.split(ayirici)
    isaretler = [i for i, s in enumerate(satirlar) if s == BOLUM]
    sinirlar = isaretler[1:] + [len(satirlar)]
    bas = max(isaretler, key=lambda i: sum(1 for s in satirlar[i + 1:sinirlar[isaretler.index(i)]]
                                             if _metin_genisletici_kaydi_mi(s)))
    son = next(i for i in range(bas + 1, len(satirlar)) if satirlar[i] == SON)

    if not sekmeler or any(not s.kayitlar for s in sekmeler):
        raise ValueError("boş sekme yazılamaz")
    for s in sekmeler:
        if "|" in s.ad or not s.ad.strip():
            raise ValueError(f"geçersiz sekme adı: {s.ad!r}")
        for k in s.kayitlar:
            satir = ALAN.join(k.alanlar)
            if len(k.alanlar) != METIN_GENISLETICI_ALAN_SAYISI or any(ALAN in a for a in k.alanlar) \
                    or "\r" in satir or "\n" in satir:
                raise ValueError(f"geçersiz kayıt: {k.dize!r}")

    govde = []
    for n, s in enumerate(sekmeler):
        if n:
            govde.append(SEKME)
        govde.extend(ALAN.join(k.alanlar) for k in s.kayitlar)
    adlar = "|".join(s.ad.replace("&", "&&") for s in sekmeler)
    yeni = satirlar[:bas - 1] + [adlar, BOLUM] + govde + satirlar[son:]
    return (b"\xef\xbb\xbf" if bom else b"") + ayirici.join(yeni).encode("utf-8")


def prompt_dosyasina(sekmeler: list[FdbSekme], baslik: str = "") -> str:
    """Pano prompt dosyası metnini üretir. İçerik FastKeys'teki gibi aynen kalır."""
    parcalar = [baslik.rstrip("\n")] if baslik else []
    for s in sekmeler:
        if not s.kayitlar:
            continue
        parcalar.append(f"@sekme {s.ad}")
        for k in s.kayitlar:
            alanlar = [k.dize, k.aciklama.replace("|", "/")]
            if k.mod and k.mod != "Send":
                alanlar.append(k.mod)
            parcalar.append("@dize " + " | ".join(alanlar))
            parcalar.append(k.icerik.strip("\n"))
            parcalar.append("")
    return "\n".join(parcalar).rstrip("\n") + "\n"
