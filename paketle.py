"""Dağıtım paketini üretir: dist/FastKeysPanosu.zip (program) ve dist/FastKeysPanosu_Kaynak.zip (kaynak kod).

Kullanım (proje kökünden):
    .venv/Scripts/python paketle.py                    # örnek prompt dosyasıyla
    .venv/Scripts/python paketle.py --fdb DOSYA.fdb    # ilk açılış promptları bu FastKeys dosyasından

Programın ilk açılışta oluşturduğu promptlar.txt pakete ayrı dosya olarak konmaz, exe'nin içinde gelir;
böylece yeni paket eski klasörün üstüne açıldığında kullanıcının prompt dosyası ve ayarları ezilmez.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from pano.fdb import metin_genisletici, prompt_dosyasina
from pano.veri import dosyayi_ayristir

KOK = Path(__file__).resolve().parent
AD = "FastKeysPanosu"
ORNEK = KOK / "pano" / "varsayilan_promptlar.txt"
BELGELER = KOK / "belgeler"          # pakette exe'nin yanına konan kullanıcı belgeleri


def varsayilan_promptlar(fdb: Path | None, hedef: Path) -> Path:
    if fdb is None:
        return ORNEK
    ornek = ORNEK.read_text(encoding="utf-8")
    aciklama = ornek[:ornek.index("\n@sekme")]
    metin = prompt_dosyasina(metin_genisletici(fdb), baslik=aciklama + "\n")
    sonuc = dosyayi_ayristir(metin)
    if sonuc.uyarilar:
        raise SystemExit("Prompt dosyası uyarı verdi:\n" + "\n".join(map(str, sonuc.uyarilar)))
    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_text(metin, encoding="utf-8")
    print(f"İlk açılış promptları: {len(sonuc.sekmeler)} sekme, "
          f"{sum(len(s.dizeler) for s in sonuc.sekmeler)} giriş")
    return hedef


def klasoru_zipla(klasor: Path, zip_yolu: Path) -> None:
    with zipfile.ZipFile(zip_yolu, "w", zipfile.ZIP_DEFLATED) as z:
        for dosya in sorted(klasor.rglob("*")):
            if dosya.is_file():
                z.write(dosya, Path(AD) / dosya.relative_to(klasor))


def main() -> None:
    ayr = argparse.ArgumentParser()
    ayr.add_argument("--fdb", type=Path, help="ilk açılış promptlarının alınacağı FastKeys dosyası")
    secim = ayr.parse_args()

    promptlar = varsayilan_promptlar(secim.fdb, KOK / "build" / "veri" / "varsayilan_promptlar.txt")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--windowed",
                    "--noupx", "--name", AD,
                    "--add-data", f"{KOK / 'arayuz'};arayuz",
                    "--add-data", f"{promptlar};pano",
                    str(KOK / "FastKeysPanosu.py")], cwd=KOK, check=True)

    program = KOK / "dist" / AD
    if BELGELER.is_dir():
        for belge in BELGELER.iterdir():
            shutil.copy2(belge, program / belge.name)
    zip_yolu = KOK / "dist" / f"{AD}.zip"
    klasoru_zipla(program, zip_yolu)

    kaynak = KOK / "dist" / f"{AD}_Kaynak.zip"
    subprocess.run(["git", "archive", "--format=zip", f"--prefix={AD}_Kaynak/", "-o", str(kaynak), "HEAD"],
                   cwd=KOK, check=True)
    for z in (zip_yolu, kaynak):
        print(f"{z.relative_to(KOK)}: {z.stat().st_size / 1_048_576:.1f} MB")


if __name__ == "__main__":
    main()
