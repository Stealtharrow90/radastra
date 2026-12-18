"""Assemble l'icône de Radastra (`radastra.ico`) sans bibliothèque extérieure.

Le format .ico accepte des images PNG telles quelles : ce script lit les PNG du dossier
`icon/` (une par taille, de 16 à 256 pixels) et les range dans un seul fichier.
Les PNG viennent du logo (packaging/logo) : voir packaging/logo/README.md pour les refaire.

Usage : `uv run python packaging/windows/make_icon.py`
"""

import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIZES = (16, 24, 32, 48, 64, 128, 256)
OUTPUT = HERE / "radastra.ico"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def read_png(size: int) -> bytes:
    """Contenu du PNG d'une taille, après vérification de sa signature et de ses dimensions."""
    path = HERE / "icon" / f"radastra-{size}.png"
    data = path.read_bytes()
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError(f"{path} n'est pas un PNG")
    width, height = struct.unpack(">II", data[16:24])  # en-tête IHDR
    if (width, height) != (size, size):
        raise ValueError(f"{path} mesure {width}×{height}, attendu {size}×{size}")
    return data


def main() -> None:
    images = [read_png(size) for size in SIZES]
    data = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    for size, image in zip(SIZES, images):
        side = 0 if size == 256 else size  # 0 signifie 256 dans le format .ico
        data += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(image), offset)
        offset += len(image)
    data += b"".join(images)
    OUTPUT.write_bytes(data)
    print(OUTPUT)


if __name__ == "__main__":
    main()
