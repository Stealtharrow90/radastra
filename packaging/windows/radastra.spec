# Recette PyInstaller de l'application Windows.
#
# Deux programmes partagent un seul dossier `dist/Radastra` :
# - `radastra.exe` (console) : serveur MCP pour Claude, commandes du terminal ;
# - `radastra-ui.exe` (sans console) : la fenêtre « galaxie », lancée par le raccourci.
# Les fichiers livrés avec le paquet (page de la fenêtre, langues, coffres
# d'exemple et de départ, listes de mots) sont recopiés tels quels (E9, K13, J9).
#
# Construction : `packaging/windows/build.ps1`.

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

HERE = Path(SPECPATH)
ICON = str(HERE / "radastra.ico")

# Radastra importe ses modules au moment où une commande en a besoin :
# PyInstaller ne les verrait pas tous en lisant le code.
hidden = collect_submodules("radastra") + collect_submodules("uvicorn")
datas = collect_data_files("radastra") + copy_metadata("radastra")  # radastra --version (I11)


def analysis(script: str) -> Analysis:
    return Analysis(
        [str(HERE / script)],
        pathex=[str(HERE.parent.parent / "src")],
        datas=datas,
        hiddenimports=hidden,
        excludes=["tkinter", "pytest", "setuptools", "pkg_resources"],
        noarchive=False,
    )


console = analysis("radastra_console.py")
window = analysis("radastra_window.py")

console_exe = EXE(
    PYZ(console.pure),
    console.scripts,
    [],
    exclude_binaries=True,
    name="radastra",
    console=True,
    icon=ICON,
    version=str(HERE / "build" / "version_info.txt"),
)
window_exe = EXE(
    PYZ(window.pure),
    window.scripts,
    [],
    exclude_binaries=True,
    name="radastra-ui",
    console=False,
    icon=ICON,
    version=str(HERE / "build" / "version_info.txt"),
)

COLLECT(
    console_exe,
    console.binaries,
    console.datas,
    window_exe,
    window.binaries,
    window.datas,
    name="Radastra",
)
