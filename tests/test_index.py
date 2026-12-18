"""Index en mémoire, recherche et voisins (section 21, X1 à X12)."""

import threading
from dataclasses import replace
from pathlib import Path

import pytest
from mcp.client import Client

from radastra import index
from radastra.config import Config
from radastra.i18n import set_language
from radastra.server import build_server


@pytest.fixture(autouse=True)
def french():
    set_language("fr")


def write(root: Path, relative: str, body: str = "", title: str | None = None, summary: str = "résumé", extra: str = "") -> Path:
    path = root.joinpath(*relative.split("/"))
    path.parent.mkdir(parents=True, exist_ok=True)
    title = title or Path(relative).stem
    path.write_text(f"---\ntitle: {title}\nsummary: {summary}\n{extra}---\n{body}", encoding="utf-8")
    return path


@pytest.fixture
def root(tmp_path: Path) -> Path:
    vault_dir = tmp_path / "coffre"
    vault_dir.mkdir()
    return vault_dir


def config_for(root: Path, **settings) -> Config:
    return Config(vault_path=root.resolve(), **settings)


def paths(hits) -> list[str]:
    return [hit.path for hit in hits]


# --- X1, X2 : construction et actualisation --------------------------------------


def test_en_memoire_seulement(root: Path, tmp_path: Path) -> None:
    """X1 : aucun fichier créé, ni dans le coffre ni à côté."""
    write(root, "jardin/Bouture.md", "pothos dans l'eau")
    before = sorted(p for p in tmp_path.rglob("*"))
    idx = index.VaultIndex(config_for(root))
    assert paths(idx.search("pothos")) == ["jardin/Bouture.md"]
    assert sorted(p for p in tmp_path.rglob("*")) == before


def test_actualisation(root: Path) -> None:
    """X2 : ajout, modification, renommage, suppression vus tout de suite ; pas de
    reconstruction quand rien n'a changé."""
    note = write(root, "jardin/Bouture.md", "pothos")
    idx = index.VaultIndex(config_for(root))
    assert paths(idx.search("pothos")) == ["jardin/Bouture.md"]
    idx.search("pothos")
    assert idx.builds == 1
    write(root, "jardin/Nouvelle.md", "pothos encore")
    assert paths(idx.search("pothos")) == ["jardin/Bouture.md", "jardin/Nouvelle.md"]
    note.write_text("---\ntitle: Bouture\n---\nmonstera seulement, rien d'autre\n", encoding="utf-8")
    assert paths(idx.search("pothos")) == ["jardin/Nouvelle.md"]
    (root / "jardin" / "Nouvelle.md").rename(root / "jardin" / "Renommée.md")
    assert paths(idx.search("pothos")) == ["jardin/Renommée.md"]
    (root / "jardin" / "Renommée.md").unlink()
    assert idx.search("pothos") == []
    assert idx.builds == 5


def test_notes_abimees(root: Path) -> None:
    """X3 : fichier illisible ignoré, en-tête cassé quand même cherchable."""
    (root / "jardin").mkdir()
    (root / "jardin" / "Latin1.md").write_bytes("pothos café".encode("latin-1"))
    (root / "jardin" / "Cassée.md").write_text("---\ntitle: a : b\n---\npothos ici\n", encoding="utf-8")
    assert paths(index.VaultIndex(config_for(root)).search("pothos")) == ["jardin/Cassée.md"]


# --- X4 à X6 : recherche ---------------------------------------------------------


def test_mots_partout_et_debut_de_mot(root: Path) -> None:
    """X4."""
    write(root, "aqua/Bac.md", "Vingt néons bleus.\nTempérature 23,5 °C.")
    idx = index.VaultIndex(config_for(root))
    assert paths(idx.search("NEON temperature")) == ["aqua/Bac.md"]  # deux lignes différentes
    assert paths(idx.search("neons")) == ["aqua/Bac.md"]
    assert idx.search("eons") == []  # milieu de mot : plus trouvé
    assert idx.search("neon cardinalis") == []  # tous les mots sont exigés


def test_classement_et_limite(root: Path) -> None:
    """X5 : le titre compte plus ; 10 résultats ; ligne avec le plus de mots."""
    for i in range(12):
        write(root, f"jardin/Note {i:02}.md", "on parle un peu de pothos ici")
    write(root, "jardin/Pothos.md", "une seule mention de pothos", title="Pothos")
    write(root, "jardin/Détail.md", "pothos\nmonstera\npothos et monstera ensemble\n")
    idx = index.VaultIndex(config_for(root))
    hits = idx.search("pothos")
    assert len(hits) == 10
    assert hits[0].path == "jardin/Pothos.md"
    assert idx.search("monstera pothos")[0].line == "pothos et monstera ensemble"


@pytest.mark.parametrize(
    "query", ['"pothos"', "pothos*", 'pothos" OR "x', "(pothos", "pothos:", "NEAR(pothos)", "^pothos", "-pothos"]
)
def test_syntaxe_fts_neutralisee(root: Path, query: str) -> None:
    """X6 : jamais d'erreur ; les opérateurs ne servent pas."""
    write(root, "jardin/Bouture.md", "pothos")
    hits = index.VaultIndex(config_for(root)).search(query)
    if query in ('pothos" OR "x', "NEAR(pothos)"):
        assert hits == []  # « OR », « x », « NEAR » deviennent des mots exigés
    else:
        assert paths(hits) == ["jardin/Bouture.md"]


@pytest.mark.parametrize("query", ["", "   ", '""', "*", "()", ":"])
def test_requete_sans_mot(root: Path, query: str) -> None:
    write(root, "jardin/Bouture.md", "pothos")
    assert index.VaultIndex(config_for(root)).search(query) == []


# --- X7 à X11 : voisins ----------------------------------------------------------


@pytest.fixture
def graph(root: Path) -> Path:
    write(root, "jardin/Hub.md", "[[Bouture]] [[Bouture|encore]] [[Hub]] [[Absente]]", summary="sommaire")
    write(root, "jardin/Bouture.md", "pas de lien sortant", summary="une bouture")
    write(root, "jardin/Bac.md", "", extra='supplies: "[[Bouture]]"\nbased_on: ["[[Bouture]]"]\n')
    write(root, "jardin/Idées.md")
    write(root, "aqua/Idées.md")
    write(root, "jardin/Ambiguë.md", "[[Idées]]")
    return root


def test_voisins(graph: Path) -> None:
    """X7 : deux sens, relations, sans doublon ni la note elle-même ; X11 : cassé ou ambigu absent."""
    idx = index.VaultIndex(config_for(graph))
    found = idx.neighbors("jardin/Bouture.md")
    assert [(n.direction, n.path, n.relations) for n in found] == [
        ("in", "jardin/Bac.md", ("based_on", "supplies")),
        ("in", "jardin/Hub.md", ()),
    ]
    hub = idx.neighbors("jardin/Hub.md")
    assert [(n.direction, n.path, n.summary) for n in hub] == [("out", "jardin/Bouture.md", "une bouture")]
    assert idx.neighbors("jardin/Ambiguë.md") == []
    assert idx.neighbors("JARDIN/bouture.md") == found  # casse ignorée, comme la lecture


@pytest.mark.parametrize("path", ["jardin/Absente.md", "../dehors.md", "_a_valider/P.md", "_systeme/modeles/note.md", "finances/Secret.md"])
def test_voisins_note_non_servie(graph: Path, path: str) -> None:
    """X8 : None, donc la même réponse qu'une note inexistante."""
    write(graph, "_a_valider/P.md", "[[Bouture]]")
    write(graph, "_systeme/modeles/note.md", "[[Bouture]]")
    write(graph, "finances/Secret.md", "[[Bouture]]")
    config = config_for(graph, visible_domains=frozenset({"jardin"}))
    assert index.VaultIndex(config).neighbors(path) is None


def test_domaine_cache_invisible(root: Path) -> None:
    """X9 : à distance, une note cachée ne laisse aucune trace, dans un sens ou dans l'autre."""
    write(root, "jardin/Bouture.md", "[[Hub]]")
    write(root, "jardin/Hub.md", "[[Bouture]]")
    config = config_for(root, visible_domains=frozenset({"jardin"}))
    before = index.VaultIndex(config).neighbors("jardin/Bouture.md")
    write(root, "finances/Secret.md", "[[Bouture]]")
    write(root, "jardin/Bouture.md", "[[Hub]] [[Secret]]")
    after = index.VaultIndex(config).neighbors("jardin/Bouture.md")
    assert after == before
    local = index.VaultIndex(config_for(root)).neighbors("jardin/Bouture.md")
    assert {n.path for n in local} == {"jardin/Hub.md", "finances/Secret.md"}  # en local, visible


def test_cloisonnement(root: Path) -> None:
    """X10 : un lien entre domaines cloisonnés ne fait pas un voisin."""
    write(root, "cuisine/Recette.md", "[[Bouture]] [[Bac]]")
    write(root, "jardin/Bouture.md")
    write(root, "aqua/Bac.md")
    config = config_for(root, isolation=(frozenset({"cuisine", "jardin"}),))
    idx = index.VaultIndex(config)
    assert [n.path for n in idx.neighbors("cuisine/Recette.md")] == ["aqua/Bac.md"]
    assert idx.neighbors("jardin/Bouture.md") == []


@pytest.mark.anyio
async def test_outil_memory_neighbors(graph: Path) -> None:
    """X7, X8 par le protocole MCP : format des lignes, note absente."""
    server = build_server(config_for(graph))
    async with Client(server) as client:
        result = await client.call_tool("memory_neighbors", {"path": "jardin/Bouture.md"})
        missing = await client.call_tool("memory_neighbors", {"path": "jardin/Absente.md"})
        lonely = await client.call_tool("memory_neighbors", {"path": "jardin/Ambiguë.md"})
    text = result.content[0].text
    assert text.splitlines() == [
        "Notes that link to jardin/Bouture.md:",
        "jardin/Bac.md | Bac | résumé (based_on, supplies)",
        "jardin/Hub.md | Hub | sommaire",
    ]
    assert "jardin/Absente.md" in missing.content[0].text and "|" not in missing.content[0].text
    assert lonely.content[0].text == "Aucune note liée à jardin/Ambiguë.md."


# --- X12 : appels simultanés ------------------------------------------------------


def test_appels_simultanes(root: Path) -> None:
    write(root, "jardin/Hub.md", "[[Bouture]] pothos")
    note = write(root, "jardin/Bouture.md", "pothos")
    idx = index.VaultIndex(config_for(root))
    errors: list[BaseException] = []

    def reader() -> None:
        try:
            for _ in range(30):
                idx.search("pothos")
                idx.neighbors("jardin/Hub.md")
        except BaseException as error:  # noqa: BLE001 - on veut tout voir
            errors.append(error)

    def writer() -> None:
        for i in range(30):
            note.write_text(f"---\ntitle: Bouture\n---\npothos {'x' * i}\n", encoding="utf-8")

    threads = [threading.Thread(target=reader) for _ in range(6)] + [threading.Thread(target=writer)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert errors == []


def test_index_partage_par_configuration(root: Path) -> None:
    config = config_for(root)
    assert index.get_index(config) is index.get_index(replace(config))
    assert index.get_index(config) is not index.get_index(replace(config, visible_domains=frozenset()))
