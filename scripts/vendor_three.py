"""Prépare la copie de Three.js pour la fenêtre galaxie (section 22, E9).

Three.js n'est plus livré qu'en module ES (`import` / `export`), que Chromium
refuse de charger depuis un fichier local (`file://`). Ce script prend le
fichier officiel `build/three.core.js` et change une seule chose : la dernière
ligne `export { … };` devient `window.THREE = Object.freeze({ … });`, le tout
enveloppé dans une fonction pour ne rien laisser traîner dans la page.

Usage : python scripts/vendor_three.py <three.core.js> <sortie.js>
"""

import re
import sys
from pathlib import Path

EXPORT = re.compile(r"^export \{ ([A-Za-z0-9_$, ]+) \};$")


def convert(source: str) -> str:
    lines = source.rstrip("\n").split("\n")
    if any(re.match(r"\s*import[\s{(]", line) for line in lines):
        raise SystemExit("three.core.js contient un import : format inattendu, rien n'est écrit.")
    exports = [i for i, line in enumerate(lines) if line.startswith("export ")]
    if exports != [len(lines) - 1] or not EXPORT.match(lines[-1]):
        raise SystemExit("Une seule ligne « export { … }; », en dernier, était attendue : rien n'est écrit.")
    names = EXPORT.match(lines[-1])
    assert names  # vérifié juste au-dessus
    revision = re.search(r"^const REVISION = '(\d+)';$", source, re.M)
    header = (
        f"// Three.js r{revision.group(1) if revision else '?'} (build/three.core.js, licence MIT, voir THIRD-PARTY.md)\n"
        "// Converti par scripts/vendor_three.py : seule la ligne export finale est changée.\n"
    )
    body = "\n".join(lines[:-1])
    return f"{header}(function () {{\n{body}\nwindow.THREE = Object.freeze({{ {names.group(1)} }});\n}})();\n"


def main() -> None:
    source, target = Path(sys.argv[1]), Path(sys.argv[2])
    target.write_text(convert(source.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
    print(f"{target} écrit.")


if __name__ == "__main__":
    main()
