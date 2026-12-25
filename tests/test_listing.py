"""Fiches des annuaires (section 31) : à jour avec le paquet, sinon le registre refuse la version."""

import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_fiche_du_registre_mcp():
    """G1, G2 : même version que le paquet, nom prouvé par le README, description assez courte."""
    server = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert server["version"] == project["version"]
    assert [(p["registryType"], p["identifier"], p["version"]) for p in server["packages"]] == [
        ("pypi", project["name"], project["version"])]
    assert f"mcp-name: {server['name']} " in (ROOT / "README.md").read_text(encoding="utf-8")
    assert len(server["description"]) <= 100


def test_images_des_readme():
    """G3 : adresses complètes (PyPI n'a pas les fichiers du dépôt), et chaque image existe."""
    for name in ("README.md", "README.fr.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        images = re.findall(r"!\[[^\]]+\]\(([^)]+)\)", text)
        assert images and all(url.startswith("https://") for url in images), name
        ours = [url.rsplit("/", 1)[1] for url in images if "/docs/images/" in url]
        assert ours and all((ROOT / "docs" / "images" / image).is_file() for image in ours), name
        assert not re.search(r"\]\((?!https?://|#)", text), name
