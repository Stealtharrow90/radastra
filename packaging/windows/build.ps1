# Construit l'application Windows de Radastra : les deux .exe, puis l'installateur.
#
# Prérequis : uv, et Inno Setup 6 (winget install JRSoftware.InnoSetup).
# Usage, depuis le dossier code :  powershell -File packaging\windows\build.ps1
# Résultat : packaging\windows\Output\Radastra-Setup-<version>.exe

$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$root = Resolve-Path (Join-Path $here "..\..")
Set-Location $root

# Numéro de version lu dans pyproject.toml, recopié dans les .exe et l'installateur.
$version = (Select-String -Path "pyproject.toml" -Pattern '^version = "(.+)"').Matches[0].Groups[1].Value
$parts = ($version.Split(".") + @("0", "0", "0", "0"))[0..3] -join ", "
$info = Get-Content (Join-Path $here "version_info.txt") -Raw -Encoding utf8
$info = $info -replace "\(\d+, \d+, \d+, \d+\)", "($parts)" -replace "'\d+\.\d+\.\d+'", "'$version'"
# La version du paquet installé (radastra --version) doit être celle de pyproject.toml.
$installed = (uv run python -c "import importlib.metadata as m; print(m.version('radastra'))").Trim()
if ($installed -ne $version) { throw "Paquet installé en $installed, pyproject.toml en $version : lancer uv sync" }
$build = Join-Path $here "build"
New-Item -ItemType Directory -Force $build | Out-Null
[IO.File]::WriteAllText((Join-Path $build "version_info.txt"), $info)

# Icône, puis les deux .exe dans dist\Radastra.
uv run python (Join-Path $here "make_icon.py")
uv run pyinstaller --noconfirm --clean --distpath (Join-Path $here "dist") --workpath $build (Join-Path $here "radastra.spec")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller a échoué" }

# Installateur.
$iscc = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 introuvable : winget install JRSoftware.InnoSetup" }
& $iscc "/DAppVersion=$version" (Join-Path $here "radastra.iss")
if ($LASTEXITCODE -ne 0) { throw "Inno Setup a échoué" }
