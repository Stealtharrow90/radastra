# Logo de Radastra

Une étoile dorée au sommet de racines tressées : « de la racine aux étoiles ».
Chaque racine est une âme rouge lumineuse dans une gaine de verre blanc, sur un ciel noir
traversé d'une nébuleuse de fumée et d'étoiles rouges.

Le logo est entièrement produit par les fichiers de ce dossier, sans image ni police tierce,
et suit la licence du projet (AGPL-3.0).

| Fichier | Rôle |
|---|---|
| `roots.json` | Géométrie figée des racines : une courbe par racine, points `[x, y, rayon, profondeur]` dans un cadre de 256 unités |
| `render_logo.py` | Scène Blender (Cycles) : racines, étoile, nébuleuse, couleurs |
| `export_icon.py` | Outil d'atelier : prépare les images de l'icône Windows à partir des rendus |
| `logo-1024.png` | Le logo complet, 1024 × 1024 |

## Refaire le logo et l'icône

Il faut Blender (testé avec la version 5.3). Depuis la racine du dépôt, dans PowerShell :

```powershell
$blender = "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
$out = "$env:TEMP\radastra-logo"; New-Item -ItemType Directory -Force $out | Out-Null
& $blender -b --factory-startup -P packaging\logo\render_logo.py -- "$out\complete.png"
$env:VARIANT = "medium"; & $blender -b --factory-startup -P packaging\logo\render_logo.py -- "$out\medium.png"
$env:VARIANT = "small";  & $blender -b --factory-startup -P packaging\logo\render_logo.py -- "$out\small.png"
Remove-Item Env:VARIANT
uv run --no-project --with pillow python packaging\logo\export_icon.py $out
uv run python packaging\windows\make_icon.py
```

Les trois versions servent aux différentes tailles de l'icône :

| Taille | Version | Contenu |
|---|---|---|
| 16 et 24 px | `small` | l'étoile et les 4 brins de la tresse, épaissis |
| 32 à 64 px | `medium` | l'étoile, la tresse et 6 racines, sans décor |
| 128 et 256 px | `complete` | le logo entier, nébuleuse comprise |

Les coins de l'icône sont arrondis. Pour un fond d'écran 3840 × 2160, lancer le rendu avec
`$env:WALLPAPER = "1"`.

La construction de l'installateur (`packaging/windows/build.ps1`) n'appelle que
`make_icon.py`, qui assemble les PNG de `packaging/windows/icon/` sans dépendance : Blender
et Pillow ne servent que lorsqu'on modifie le logo.
