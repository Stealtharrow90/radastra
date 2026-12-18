# Logiciels tiers livrés avec Radastra

Radastra est sous licence AGPL-3.0 (voir `LICENSE`). Ce fichier liste le code
d'autres auteurs **recopié dans le dépôt**. Les dépendances Python installées par
uv (`pyproject.toml`) ne sont pas recopiées et gardent leurs propres licences ;
l'installateur Windows, lui, les redistribue (section suivante).

## Application Windows (installateur)

L'installateur `Radastra-Setup-<version>.exe` (section 28 de la spécification)
**redistribue** Python et les dépendances ci-dessous, figés par PyInstaller.
Chaque bibliothèque garde sa licence ; leurs textes sont dans le dossier
`_internal` du programme installé (`*.dist-info/licenses`).

| Composant | Licence |
| --- | --- |
| Python 3.11 (CPython) et sa bibliothèque standard | PSF-2.0 |
| OpenSSL 3 (livré avec Python) | Apache-2.0 |
| SQLite (livré avec Python) | domaine public |
| libffi, bzip2, xz/liblzma (livrés avec Python) | MIT, bzip2 (BSD), 0BSD |
| Microsoft Visual C++ Runtime (`VCRUNTIME140*.dll`, livré avec Python) | licence de redistribution Microsoft |
| mcp, mcp-types, pydantic, pydantic-core, annotated-types, anyio, attrs, h11, jsonschema, jsonschema-specifications, referencing, rpds-py, pyjwt, python-frontmatter, pyyaml, bottle, proxy-tools, pythonnet, clr-loader, truststore, typing-inspection | MIT |
| cffi | MIT-0 |
| pywebview, click, idna, pycparser, httpx2, httpcore2, sse-starlette, starlette, uvicorn | BSD-3-Clause |
| cryptography | Apache-2.0 ou BSD-3-Clause |
| packaging | Apache-2.0 ou BSD-2-Clause |
| opentelemetry-api, python-multipart | Apache-2.0 |
| pywin32 | PSF |
| typing-extensions | PSF-2.0 |
| SDK Microsoft WebView2 (`Microsoft.Web.WebView2.*.dll`, `WebView2Loader.dll`, livrés avec pywebview) | licence du SDK WebView2 de Microsoft (redistribution permise) — à faire confirmer |
| Chargeur de PyInstaller (bootloader) | GPL-2.0 avec exception : le programme produit garde sa propre licence |

L'installateur lui-même est produit par Inno Setup (licence Inno Setup, usage
commercial permis). Le moteur WebView2 n'est pas livré : il fait partie de Windows.

## 3d-force-graph 1.80.3

- Fichier : `src/radastra/ui/web/vendor/3d-force-graph.min.js` (version UMD minifiée, non modifiée)
- Source : https://github.com/vasturiano/3d-force-graph
- Licence : MIT — Copyright (c) 2017 Vasco Asturiano

Ce fichier regroupe aussi les bibliothèques dont 3d-force-graph dépend :

| Bibliothèque | Licence |
| --- | --- |
| three (Three.js) — Copyright © 2010-2025 three.js authors | MIT |
| three-forcegraph, three-render-objects, kapsule, accessor-fn, data-bind-mapper, float-tooltip, d3-force-3d — Vasco Asturiano | MIT |
| d3-array, d3-scale, d3-scale-chromatic et modules d3 associés — Mike Bostock | ISC |
| ngraph.forcelayout, ngraph.graph — Andrei Kashcha | BSD-3-Clause |
| @tweenjs/tween.js, polished, tinycolor2 | MIT |

Toutes ces licences sont permissives et compatibles avec l'AGPL-3.0.

## Three.js r187

- Fichier : `src/radastra/ui/web/vendor/three.core.js`
- Source : https://github.com/mrdoob/three.js, paquet npm `three` 0.187.0, fichier `build/three.core.js`
  (SHA-256 du fichier d'origine : `613e370f76638fdef83926642bf256dc9615684922de1ce1f63a8583e5d78578`)
- Licence : MIT — Copyright © 2010-2026 three.js authors
- Modification : `scripts/vendor_three.py` remplace la dernière ligne `export { … };` par
  `window.THREE = Object.freeze({ … });` et enveloppe le fichier dans une fonction. Le reste est identique.
  Raison : Chromium refuse les modules ES ouverts depuis un fichier local (`file://`).

## Effet d'éblouissement de Three.js r187

- Fichier : `src/radastra/ui/web/vendor/three-bloom.js`
- Source : paquet npm `three` 0.187.0, dossier `examples/jsm` (SHA-256 des fichiers d'origine) :
  - `postprocessing/UnrealBloomPass.js` : `ba8f2fcadfa6588384c9473498f974d81d120f02f0e63a0e59c265202a006b5a`
  - `postprocessing/Pass.js` : `444b409c235ead986893c472e720da1b779a56985c7d10b279c7944b52bd61c5`
  - `shaders/CopyShader.js` : `a33057d5ac91c43304c186ac0e8816e62bb2ed471d3a00ff3018dfd5c0389718`
  - `shaders/LuminosityHighPassShader.js` : `5044f780b6e6cf863947f64c36fe1587132f7fbe395ada863cd1e5f0388dcf1e`
- Licence : MIT — Copyright © 2010-2026 three.js authors
- Modification : `scripts/vendor_three_bloom.py` réunit les quatre fichiers en un seul script classique,
  dans l'ordre de leurs dépendances ; les lignes `import` deviennent une lecture dans `window.THREE`,
  la dernière ligne `export` de chaque fichier disparaît, et seul `UnrealBloomPass` est rendu visible
  (`window.THREE_BLOOM`). Le reste est identique. Même raison que pour Three.js.

### Texte de la licence MIT

```
Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
