"""Prépare l'effet d'éblouissement (bloom) de Three.js pour la fenêtre galaxie (section 22, E30).

Les fichiers officiels (`examples/jsm`) sont des modules ES, que Chromium
refuse de charger depuis un fichier local (`file://`). Ce script les réunit
en un seul script classique, dans l'ordre de leurs dépendances, et ne change
que leurs lignes `import` et `export` :

- `import { … } from 'three';` devient une lecture dans `window.THREE`
  (la copie convertie par `vendor_three.py`), après avoir vérifié que chaque
  nom y existe ;
- les imports entre ces quatre fichiers disparaissent (tout est dans la même fonction) ;
- la dernière ligne `export { … };` disparaît ; seul `UnrealBloomPass` est
  rendu visible, dans `window.THREE_BLOOM`.

Usage : python scripts/vendor_three_bloom.py <dossier téléchargé> <three.core.js converti> <sortie.js>
"""

import re
import sys
from pathlib import Path

# Ordre des dépendances : chaque fichier n'utilise que ceux d'avant.
FILES = ["CopyShader.js", "LuminosityHighPassShader.js", "Pass.js", "UnrealBloomPass.js"]
LOCAL = {"./Pass.js", "../shaders/CopyShader.js", "../shaders/LuminosityHighPassShader.js"}
IMPORT = re.compile(r"^import \{([^}]*)\} from '([^']+)';\n", re.M)
EXPORT = re.compile(r"^export \{ ([A-Za-z0-9_$, ]+) \};$")


def three_names(three_core: str) -> set[str]:
    """Noms fournis par la copie convertie de Three.js (sa ligne window.THREE)."""
    found = re.search(r"^window\.THREE = Object\.freeze\(\{ ([A-Za-z0-9_$, ]+) \}\);$", three_core, re.M)
    if not found:
        raise SystemExit("three.core.js converti introuvable ou inattendu : rien n'est écrit.")
    return {name.strip() for name in found.group(1).split(",")}


def convert(sources: dict[str, str], available: set[str]) -> str:
    wanted: list[str] = []
    bodies = []
    for name in FILES:
        source = sources[name]
        lines = source.rstrip("\n").split("\n")
        exports = [i for i, line in enumerate(lines) if line.startswith("export ")]
        if exports != [len(lines) - 1] or not EXPORT.match(lines[-1]):
            raise SystemExit(f"{name} : une seule ligne « export {{ … }}; », en dernier, était attendue : rien n'est écrit.")
        body = "\n".join(lines[:-1]) + "\n"
        for names, origin in IMPORT.findall(body):
            if origin == "three":
                for item in (n.strip() for n in names.split(",")):
                    if item and item not in wanted:
                        wanted.append(item)
            elif origin not in LOCAL:
                raise SystemExit(f"{name} : import inattendu depuis « {origin} » : rien n'est écrit.")
        body = IMPORT.sub("", body)
        if re.search(r"^\s*import[\s{(]", body, re.M):
            raise SystemExit(f"{name} : import d'une autre forme : rien n'est écrit.")
        bodies.append(f"// --- {name} ---\n{body}")
    missing = [n for n in wanted if n not in available]
    if missing:
        raise SystemExit(f"Absent de three.core.js : {', '.join(missing)} : rien n'est écrit.")
    header = (
        "// Effet d'éblouissement de Three.js r187 (examples/jsm, licence MIT, voir THIRD-PARTY.md)\n"
        "// Réuni par scripts/vendor_three_bloom.py : seules les lignes import et export sont changées.\n"
    )
    return (
        f"{header}(function () {{\n\"use strict\";\nconst {{ {', '.join(wanted)} }} = window.THREE;\n"
        + "\n".join(bodies)
        + "window.THREE_BLOOM = Object.freeze({ UnrealBloomPass });\n})();\n"
    )


def main() -> None:
    folder, three_core, target = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    sources = {name: (folder / name).read_text(encoding="utf-8") for name in FILES}
    output = convert(sources, three_names(three_core.read_text(encoding="utf-8")))
    target.write_text(output, encoding="utf-8", newline="\n")
    print(f"{target} écrit.")


if __name__ == "__main__":
    main()
