"""Construit le catalogue personnel à partir des PAPP locales, sans les exécuter."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import zlib

STORE = Path(__file__).resolve().parent
sys.path.insert(0, str(STORE.parent / "tools"))
import community  # lecteur de manifestes du Launcher

CATALOGUE = STORE / "apps.json"


def entry(path, base):
    if not community.DIR_RE.fullmatch(path.stem.lower()) or path.suffix != ".papp":
        raise ValueError("nom de fichier incompatible, voir le README")
    data = path.read_bytes()
    package = community.read_papp(data)
    m = package["manifest"]
    if package["fmt"] != 1 or struct.unpack_from("<H", data, 6)[0] != 64:
        raise ValueError("format PAPP2 non pris en charge")
    # papp2_header_t dans components/papp_abi/include/papp_abi.h
    slow, = struct.unpack_from("<I", data, 12)
    manifest, count, crc, reloc_crc, fast = struct.unpack_from("<5I", data, 32)
    end = 64 + slow + fast
    if manifest + 96 > slow or len(data) != end + count * 8:
        raise ValueError("taille ou manifeste incohérent")
    if zlib.crc32(data[64:end]) != crc or zlib.crc32(data[end:]) != reloc_crc:
        raise ValueError("CRC incorrect, vérifie le binaire")
    if m["flags"] & community.MF_HIDDEN:
        raise ValueError("application de développement masquée")
    if not community.ID_RE.fullmatch(m["id"]) or ".." in m["id"]:
        raise ValueError("identifiant PAPP invalide")
    if not m["name"].strip() or len(m["name"].encode()) > 31:
        raise ValueError("nom d'application vide ou trop long")
    if not community.VER_RE.fullmatch(m["version"]) or len(m["version"]) > 15:
        raise ValueError("version attendue sous la forme 1.0.0")

    meta = path.with_suffix(".json")
    info = json.loads(meta.read_text(encoding="utf-8-sig")) if meta.exists() else {}
    if not isinstance(info, dict) or set(info) - {"category", "description"}:
        raise ValueError("la fiche accepte uniquement category et description")
    category, desc = info.get("category", "tools"), info.get("description", "")
    if category not in community.CATEGORIES or not isinstance(desc, str) or len(desc.encode()) > 123:
        raise ValueError("catégorie invalide ou description de plus de 123 octets")
    icon = path.with_suffix(".png")
    if icon.exists():
        dims = community.png_size(icon) if icon.stat().st_size >= 24 else None
        if not dims or dims[0] != dims[1] or not 64 <= dims[0] <= 256:
            raise ValueError("icône PNG carrée de 64 à 256 pixels attendue")
    sha = hashlib.sha256(data).hexdigest()
    return dict(id=m["id"], name=m["name"], version=m["version"], folder="",
                dir=path.stem.lower(), file=path.name, url=base + path.name + "?v=" + sha[:16],
                size=len(data), sha256=sha, icon=base + icon.name if icon.exists() else "",
                category=category, description=desc)


def generate():
    url = (STORE / "update/apps_url.txt").read_text(encoding="ascii").strip()
    if not re.fullmatch(r"https://[A-Za-z0-9._/-]+/apps\.json", url):
        raise ValueError("adresse de catalogue incorrecte")
    base = url.rsplit("/", 1)[0] + "/papps/"
    apps, ids, dirs = [], set(), set()
    for path in sorted((STORE / "papps").iterdir()):
        if path.suffix.lower() != ".papp":
            continue
        try:
            app = entry(path, base)
        except (ValueError, OSError, struct.error) as error:
            raise ValueError(f"{path.name} — {error}") from error
        if app["id"] in ids or app["dir"] in dirs:
            raise ValueError(f"{path.name} — identifiant ou dossier en double")
        if max(len(app["url"]), len(app["icon"])) > 191:
            raise ValueError(f"{path.name} — URL trop longue")
        ids.add(app["id"])
        dirs.add(app["dir"])
        apps.append(app)
    output = json.dumps({"format": 1, "apps": apps}, ensure_ascii=False, indent=2) + "\n"
    if len(apps) > 256 or len(output.encode()) >= 256 * 1024:
        raise ValueError("catalogue trop grand pour le Launcher")
    return output, len(apps)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="vérifier sans écrire")
    args = parser.parse_args()
    try:
        text, total = generate()
        if args.check:
            if CATALOGUE.read_text(encoding="utf-8") != text:
                raise ValueError("apps.json à régénérer")
        else:
            tmp = CATALOGUE.with_suffix(".json.tmp")
            tmp.write_bytes(text.encode())
            tmp.replace(CATALOGUE)
        print(f"apps.json OK — {total} PAPP")
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
