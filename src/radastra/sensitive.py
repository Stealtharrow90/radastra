"""Repérer ce qui ressemble à un secret dans une proposition (section 25, V11).

Quatre sortes : mot de passe, clé d'API, phrase de récupération et montant
(portefeuille, compte, crypto). Le but est seulement de PRÉVENIR la personne
avant qu'elle garde la proposition : rien n'est bloqué, rien n'est envoyé.
La détection se trompe dans les deux sens (un mot de passe écrit en pleine
phrase passe, une phrase anodine peut alerter) : la spécification le dit.

Le texte analysé vient d'Internet : il est seulement comparé à des motifs,
jamais interprété. Le résultat ne recopie jamais le secret trouvé, seulement
sa sorte et sa place (champ, ligne).
"""

import re
import unicodedata
from functools import cache
from pathlib import Path

KINDS = ("password", "api_key", "recovery_phrase", "amount")
FIELDS = ("title", "summary", "tags", "body")
MAX_FINDINGS = 20  # au-delà, la liste n'aide plus à corriger
MIN_PHRASE = 12  # une phrase de récupération compte 12, 15, 18, 21 ou 24 mots
WORDLISTS = Path(__file__).resolve().parent / "wordlists"

# Mot de passe : un mot-clé suivi de « : » ou « = » et d'une valeur.
PASSWORD = re.compile(
    r"\b(?:mots? de passe|mdp|password|passwd|pwd|passcode|passphrase|code pin|pin|kennwort|contraseña)"
    r"\s*[:=]\s*\S{3,}",
    re.IGNORECASE,
)

# Clé d'API : débuts connus (sensibles à la casse), ou un mot-clé suivi d'une longue valeur.
API_KEY_PREFIXES = re.compile(
    r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}"
    r"|\bgh[pousr]_[A-Za-z0-9]{30,}"
    r"|\bgithub_pat_[A-Za-z0-9_]{30,}"
    r"|\bAKIA[0-9A-Z]{16}\b"
    r"|\bAIza[0-9A-Za-z_-]{35}"
    r"|\bxox[abprs]-[A-Za-z0-9-]{10,}"
    r"|\bglpat-[A-Za-z0-9_-]{20,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
)
API_KEY_WORDS = re.compile(
    r"\b(?:cl[ée]s? d['’]api|cl[ée]s? api|api[ _-]?keys?|access[ _-]?keys?|client[ _-]?secret|secret|tokens?|jetons?)"
    r"\s*[:=]\s*[\"'`]?[A-Za-z0-9_\-./+=]{16,}",
    re.IGNORECASE,
)

# Le mot seul ne suffit pas (une note peut dire « jamais de phrase de récupération ici ») :
# il faut « : » ou « = » et un texte. Sans mot-clé, la liste BIP39 reconnaît la phrase elle-même.
RECOVERY_WORDS = re.compile(
    r"\b(?:phrases? de r[ée]cup[ée]ration|phrases? secr[èe]tes?|phrases? mn[ée]moniques?|mots de r[ée]cup[ée]ration"
    r"|seed ?phrases?|recovery phrases?|secret phrases?|mnemonics?)"
    r"\s*[:=]\s*\S{3,}",
    re.IGNORECASE,
)

# Montant : toujours en crypto ; en monnaie ordinaire seulement si la ligne parle d'argent gardé
# (« compte » seul est trop courant : « créer un compte, 10 CHF par an »).
NUMBER = r"\d[\d'’ .,]*"
CRYPTO = r"(?:btc|eth|sol|usdt|usdc|xrp|ada|doge|ltc|xmr|bnb|sats?|satoshis?)"
CRYPTO_AMOUNT = re.compile(rf"(?:{NUMBER}\s?{CRYPTO}\b|\b{CRYPTO}\s?\d|₿\s?\d)", re.IGNORECASE)
MONEY = r"(?:chf|eur|euros?|usd|dollars?|francs?|gbp|€|\$|£)"
MONEY_AMOUNT = re.compile(rf"(?:{NUMBER}\s?{MONEY}|{MONEY}\s?\d|\bfr\.\s?\d)", re.IGNORECASE)
MONEY_WORDS = re.compile(
    r"portefeuille|solde|wallet|balance|comptes? (?:bancaires?|[ée]pargne|courants?)|[ée]pargne|savings"
    r"|bank account|avoirs|holdings",
    re.IGNORECASE,
)

WORD = re.compile(r"[^\W\d_]+")


def _plain(word: str) -> str:
    """Mot sans accents, pour reconnaître aussi « elephant » écrit pour « éléphant »."""
    return "".join(c for c in unicodedata.normalize("NFKD", word) if not unicodedata.combining(c))


@cache
def _wordlists() -> tuple[frozenset[str], ...]:
    """Les listes BIP39 (anglais, français), en minuscules, avec et sans accents."""
    lists = []
    for path in sorted(WORDLISTS.glob("bip39-*.txt")):
        words = {unicodedata.normalize("NFC", w.strip()).casefold() for w in path.read_text(encoding="utf-8").split()}
        lists.append(frozenset(words | {_plain(w) for w in words}))
    return tuple(lists)


def _phrase_lines(text: str) -> list[int]:
    """Lignes (à partir de 1) où commence une suite d'au moins 12 mots d'une même liste BIP39.

    Les numéros et la ponctuation entre les mots ne coupent pas la suite :
    « 1. abandon 2. ability… » et un mot par ligne sont reconnus.
    """
    words = []
    for number, line in enumerate(text.split("\n"), start=1):
        for match in WORD.finditer(unicodedata.normalize("NFC", line)):
            words.append((match.group().casefold(), number))
    found = []
    for wordlist in _wordlists():
        run_start, run = 0, 0
        for word, number in words + [("", 0)]:  # le mot vide ferme la dernière suite
            if word in wordlist:
                if run == 0:
                    run_start = number
                run += 1
                continue
            if run >= MIN_PHRASE:
                found.append(run_start)
            run = 0
    return sorted(set(found))


def _line_kinds(line: str) -> list[str]:
    kinds = []
    if PASSWORD.search(line):
        kinds.append("password")
    if API_KEY_PREFIXES.search(line) or API_KEY_WORDS.search(line):
        kinds.append("api_key")
    if RECOVERY_WORDS.search(line):
        kinds.append("recovery_phrase")
    if CRYPTO_AMOUNT.search(line) or (MONEY_WORDS.search(line) and MONEY_AMOUNT.search(line)):
        kinds.append("amount")
    return kinds


def find_sensitive(fields: dict[str, object]) -> list[dict]:
    """Ce qui ressemble à un secret dans les champs d'une proposition.

    `fields` : « title », « summary », « tags » (liste ou texte) et « body ».
    Renvoie au plus 20 trouvailles {"kind", "field", "line"} dans l'ordre des
    champs puis des lignes ; `line` n'est donnée que pour le texte (« body »),
    sinon None. Jamais le texte trouvé lui-même.
    """
    found: list[dict] = []
    seen = set()

    def add(kind: str, field: str, line: int | None) -> None:
        if (kind, field, line) not in seen and len(found) < MAX_FINDINGS:
            seen.add((kind, field, line))
            found.append({"kind": kind, "field": field, "line": line})

    for field in FIELDS:
        value = fields.get(field)
        if isinstance(value, (list, tuple)):
            value = " ".join(str(item) for item in value)
        if not isinstance(value, str) or not value:
            continue
        text = value.replace("\r\n", "\n").replace("\r", "\n")
        hits = []
        for number, line in enumerate(text.split("\n"), start=1):
            hits.extend((kind, number) for kind in _line_kinds(line))
        hits.extend(("recovery_phrase", number) for number in _phrase_lines(text))
        for kind, number in sorted(hits, key=lambda hit: (hit[1], KINDS.index(hit[0]))):
            add(kind, field, number if field == "body" else None)
    return found
