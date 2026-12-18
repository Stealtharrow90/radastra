"""Index en mémoire du coffre : recherche et voisins (section 21).

Une base SQLite qui n'existe que le temps que le programme tourne : jamais
écrite sur le disque, donc jamais corrompue ni en retard. À chaque appel, la
liste des fichiers (chemin, date, taille) est comparée à celle de la dernière
construction ; au moindre écart, tout est relu (X2). Pour quelques centaines de
notes, c'est l'affaire de quelques millisecondes.

L'index ne contient que les notes que ce mode a le droit de servir (X1) : une
note cachée n'y entre jamais, donc ne peut sortir ni par la recherche ni par
les voisins (X9).
"""

import re
import sqlite3
import threading
from dataclasses import dataclass

from radastra import vault
from radastra.config import Config
from radastra.notes import all_files, as_date, isolated, normalize, parse_note, resolve

SEARCH_LIMIT = 10  # X5
TITLE_WEIGHT = 5.0  # X5 : un mot du titre compte 5 fois plus qu'un mot du texte
WORD = re.compile(r"\w+")

SCHEMA = """
CREATE TABLE notes (path TEXT PRIMARY KEY, title TEXT, summary TEXT, folder TEXT,
                    type TEXT, updated TEXT, author TEXT);
CREATE TABLE links (source TEXT, target TEXT, relation TEXT);
CREATE INDEX links_source ON links (source);
CREATE INDEX links_target ON links (target);
CREATE VIRTUAL TABLE fts USING fts5(path UNINDEXED, title, text, tokenize = 'unicode61 remove_diacritics 2');
"""


@dataclass(frozen=True)
class Neighbor:
    """Une note voisine : « out » = la note y mène, « in » = elle mène à la note."""

    direction: str
    path: str
    title: str
    summary: str
    relations: tuple[str, ...] = ()


def fts_query(query: str) -> str:
    """Requête FTS5 sûre : chaque mot entre guillemets, cherché en début de mot (X4, X6).

    Les guillemets, étoiles, deux-points et mots comme AND ou NEAR ne passent
    jamais tels quels : seuls les mots (lettres, chiffres) sont gardés.
    """
    return " ".join(f'"{word}"*' for word in WORD.findall(query))


def best_line(text: str, query: str) -> str:
    """Première ligne qui contient le plus de mots cherchés (X5)."""
    words = [vault._fold(word) for word in WORD.findall(query)]
    best, best_count = "", 0
    for line in text.splitlines():
        folded = vault._fold(line)
        count = sum(1 for word in words if word in folded)
        if count > best_count:
            best, best_count = line.strip(), count
    return best


class VaultIndex:
    """Index d'un coffre, pour une configuration donnée (donc un mode donné)."""

    def __init__(self, config: Config):
        self.config = config
        self.builds = 0  # nombre de constructions, pour les tests (X2)
        self._lock = threading.Lock()  # X12
        self._signature: tuple | None = None
        self._db = sqlite3.connect(":memory:", check_same_thread=False)
        self._db.executescript(SCHEMA)

    def _current_signature(self) -> tuple:
        """Chemin, date et taille de chaque note servie, et liste de tous les fichiers."""
        entries = []
        for path in vault.iter_notes(self.config):
            try:
                info = path.stat()
            except OSError:  # supprimée entre-temps
                continue
            relative = path.resolve().relative_to(self.config.vault_path).as_posix()
            entries.append((relative, info.st_mtime_ns, info.st_size))
        return tuple(entries), tuple(all_files(self.config))

    def _refresh(self) -> None:
        signature = self._current_signature()
        if signature != self._signature:
            self._build(signature)
            self._signature = signature

    def _build(self, signature: tuple) -> None:
        entries, files = signature
        db = self._db
        db.execute("DELETE FROM notes")
        db.execute("DELETE FROM links")
        db.execute("DELETE FROM fts")
        for relative, _, _ in entries:
            note = parse_note(self.config, self.config.vault_path.joinpath(*relative.split("/")))
            if note.error == "unreadable":
                continue  # X3 : rien à indexer, mais pas de plantage
            summary = str(note.meta.get("summary") or "")
            updated = as_date(note.meta.get("updated"))
            db.execute(
                "INSERT INTO notes VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    note.path, note.title, summary, note.folder,
                    str(note.meta.get("type") or ""),
                    updated.isoformat() if updated else "",
                    str(note.meta.get("author") or ""),
                ),
            )
            db.execute("INSERT INTO fts VALUES (?, ?, ?)", (note.path, note.title, note.text))
            for target, relation in note.links:
                found = resolve(target, list(files))
                if len(found) == 1 and found[0] != note.path:  # X7, X11
                    db.execute("INSERT INTO links VALUES (?, ?, ?)", (note.path, found[0], relation))
        db.commit()
        self.builds += 1

    def search(self, query: str) -> list[vault.SearchHit]:
        """Notes classées par pertinence, une ligne chacune (X4 à X6)."""
        match = fts_query(query)
        if not match:
            return []
        with self._lock:
            self._refresh()
            rows = self._db.execute(
                "SELECT path, title, text FROM fts WHERE fts MATCH ? "
                "ORDER BY bm25(fts, 0.0, ?, 1.0), path LIMIT ?",
                (match, TITLE_WEIGHT, SEARCH_LIMIT),
            ).fetchall()
        return [vault.SearchHit(path, title, best_line(text, query)) for path, title, text in rows]

    def neighbors(self, path: str) -> list[Neighbor] | None:
        """Liens sortants et rétroliens ; None si la note n'est pas servie ici (X7 à X11)."""
        with self._lock:
            self._refresh()
            paths = [row[0] for row in self._db.execute("SELECT path FROM notes")]
            wanted = normalize(path.replace("\\", "/"))
            own = next((p for p in paths if normalize(p) == wanted), None)
            if own is None:
                return None  # X8 : même réponse qu'une note inexistante
            outgoing = self._db.execute(
                "SELECT l.target, n.title, n.summary, l.relation FROM links l "
                "JOIN notes n ON n.path = l.target WHERE l.source = ?",
                (own,),
            ).fetchall()
            incoming = self._db.execute(
                "SELECT l.source, n.title, n.summary, l.relation FROM links l "
                "JOIN notes n ON n.path = l.source WHERE l.target = ?",
                (own,),
            ).fetchall()
        folder = own.split("/")[0] if "/" in own else ""
        grouped: dict[tuple[str, str], tuple[str, str, set[str]]] = {}
        for direction, rows in (("out", outgoing), ("in", incoming)):
            for other, title, summary, relation in rows:
                if isolated(folder, other, self.config):  # X10
                    continue
                key = (direction, other)
                grouped.setdefault(key, (title, summary, set()))
                if relation:
                    grouped[key][2].add(relation)
        order = {"out": 0, "in": 1}
        return [
            Neighbor(direction, other, title, summary, tuple(sorted(relations)))
            for (direction, other), (title, summary, relations) in sorted(
                grouped.items(), key=lambda item: (order[item[0][0]], item[0][1])
            )
        ]


    def graph(self) -> tuple[list[dict], list[tuple[str, str, tuple[str, ...]]]]:
        """Toutes les notes (sans leur texte) et les liens entre elles, pour la galaxie (E3, E4).

        Un lien par paire source -> cible, relations fusionnées ; seuls les liens
        dont les deux bouts sont des notes de l'index.
        """
        with self._lock:
            self._refresh()
            rows = self._db.execute(
                "SELECT path, title, summary, folder, type, updated, author FROM notes ORDER BY path"
            ).fetchall()
            pairs = self._db.execute(
                "SELECT l.source, l.target, l.relation FROM links l "
                "JOIN notes a ON a.path = l.source JOIN notes b ON b.path = l.target"
            ).fetchall()
        keys = ("path", "title", "summary", "folder", "type", "updated", "author")
        notes = [dict(zip(keys, row)) for row in rows]
        merged: dict[tuple[str, str], set[str]] = {}
        for source, target, relation in pairs:
            merged.setdefault((source, target), set())
            if relation:
                merged[(source, target)].add(relation)
        links = [(source, target, tuple(sorted(rel))) for (source, target), rel in sorted(merged.items())]
        return notes, links


_INDEXES: dict[Config, VaultIndex] = {}
_INDEXES_LOCK = threading.Lock()


def get_index(config: Config) -> VaultIndex:
    """Index partagé pour cette configuration : construit une fois, actualisé à chaque appel."""
    with _INDEXES_LOCK:
        if config not in _INDEXES:
            _INDEXES[config] = VaultIndex(config)
        return _INDEXES[config]
