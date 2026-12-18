"""Prépare les images de l'icône Windows à partir des trois rendus du logo.

Outil d'atelier (il demande Pillow), lancé seulement quand le logo change :
    uv run --no-project --with pillow python packaging/logo/export_icon.py RENDUS
RENDUS est le dossier qui contient complete.png, medium.png et small.png, produits par
render_logo.py (VARIANT=complete, medium, small). Le script écrit :
    packaging/windows/icon/radastra-<taille>.png   une image par taille de l'icône
    packaging/logo/logo-1024.png                   le logo complet
La construction (make_icon.py) n'assemble ensuite que ces PNG : aucune dépendance de plus.
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ICON_DIR = HERE.parent / "windows" / "icon"
# Version du dessin selon la taille : à 16 et 24 px, seules l'étoile et la tresse se lisent.
VARIANT_BY_SIZE = {16: "small", 24: "small", 32: "medium", 48: "medium", 64: "medium",
                   128: "complete", 256: "complete"}
CORNER = 0.18  # rayon des coins, en part du côté : aucun angle vif


def round_corners(image: Image.Image) -> Image.Image:
    """Rend transparents les coins de l'image, avec un bord lissé."""
    side = image.width
    scale = 8  # masque dessiné 8 fois plus grand puis réduit : bord sans escalier
    mask = Image.new("L", (side * scale, side * scale), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, side * scale - 1, side * scale - 1), radius=CORNER * side * scale, fill=255)
    image = image.convert("RGBA")
    image.putalpha(mask.resize((side, side), Image.LANCZOS))
    return image


def main() -> None:
    renders = Path(sys.argv[1])
    sources = {name: Image.open(renders / f"{name}.png").convert("RGB")
               for name in set(VARIANT_BY_SIZE.values())}
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    for size, name in VARIANT_BY_SIZE.items():
        image = round_corners(sources[name].resize((size, size), Image.LANCZOS))
        image.save(ICON_DIR / f"radastra-{size}.png", optimize=True)
    sources["complete"].save(HERE / "logo-1024.png", optimize=True)
    print(ICON_DIR)


if __name__ == "__main__":
    main()
