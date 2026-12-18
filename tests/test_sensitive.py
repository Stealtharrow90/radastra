"""Repérer ce qui ressemble à un secret (section 25, V11)."""

import hashlib
import unicodedata
from pathlib import Path

import pytest

from radastra import sensitive
from radastra.sensitive import find_sensitive

ENGLISH = (sensitive.WORDLISTS / "bip39-english.txt").read_text(encoding="utf-8").split()
FRENCH = [unicodedata.normalize("NFC", w) for w in (sensitive.WORDLISTS / "bip39-french.txt").read_text(encoding="utf-8").split()]


def kinds(text: str) -> list[str]:
    return [hit["kind"] for hit in find_sensitive({"body": text})]


def test_listes_officielles() -> None:
    """V11 : les deux listes BIP39 livrées sont les listes officielles, sans changement."""
    assert hashlib.sha256((sensitive.WORDLISTS / "bip39-english.txt").read_bytes()).hexdigest() \
        == "2f5eed53a4727b4bf8880d8f3f199efc90e58503646d9ff8eff3a2ed3b24dbda"
    assert hashlib.sha256((sensitive.WORDLISTS / "bip39-french.txt").read_bytes()).hexdigest() \
        == "ebc3959ab7801a1df6bac4fa7d970652f1df76b683cd2f4003c941c63d517e59"
    assert len(set(ENGLISH)) == len(set(FRENCH)) == 2048


@pytest.mark.parametrize("text", [
    "Mot de passe : Hunter2!", "mdp=azerty123", "password: correcthorse", "Code PIN : 4821", "wifi pwd = abc-def",
])
def test_mot_de_passe(text: str) -> None:
    assert kinds(text) == ["password"]


@pytest.mark.parametrize("text", [
    "sk-ant-api03-abcdefghijklmnopqrstuvwxyz", "ghp_" + "a" * 36, "AKIAABCDEFGHIJKLMNOP", "AIza" + "b" * 35,
    "xoxb-1234567890-abcdef", "glpat-abcdefghijklmnopqrst", "-----BEGIN OPENSSH PRIVATE KEY-----",
    "clé d'API : 9f8e7d6c5b4a39281706f5e4", "token = abcdefghijklmnop1234",
])
def test_cle_api(text: str) -> None:
    assert kinds(text) == ["api_key"]


@pytest.mark.parametrize("words", [ENGLISH[100:112], ENGLISH[1000:1024], FRENCH[500:512]])
def test_phrase_de_recuperation_bip39(words: list[str]) -> None:
    """V11 : 12 mots ou plus d'une même liste, sur une ligne, numérotés ou un par ligne."""
    assert kinds(" ".join(words)) == ["recovery_phrase"]
    assert kinds("\n".join(f"{i}. {w}" for i, w in enumerate(words, 1))) == ["recovery_phrase"]


def test_phrase_francaise_sans_accents() -> None:
    plain = "".join(c for c in unicodedata.normalize("NFKD", " ".join(FRENCH[700:712])) if not unicodedata.combining(c))
    assert kinds(plain) == ["recovery_phrase"]


def test_onze_mots_ne_suffisent_pas() -> None:
    assert kinds(" ".join(ENGLISH[:11])) == []


def test_mot_cle_de_phrase() -> None:
    """V11 : le mot-clé suivi d'un texte alerte ; le mot seul, non (une note peut parler du sujet)."""
    assert kinds("Phrase de récupération : voir l'enveloppe") == ["recovery_phrase"]
    assert kinds("Jamais de phrases de récupération dans ce dossier.") == []


@pytest.mark.parametrize("text", [
    "3,2 BTC", "eth 1.5", "Solde du portefeuille : 12 500 CHF", "compte épargne 3'000 francs", "wallet balance $420",
])
def test_montant(text: str) -> None:
    assert kinds(text) == ["amount"]


@pytest.mark.parametrize("text", [
    "Macarons à 12 CHF la boîte.", "Créer un compte Cloudflare, environ 10 CHF par an.",
    "Hier, nous avons tourné la vidéo avec Aurélia. Le levain doit être nourri plus souvent en hiver.",
    "I went to the market this morning to buy fresh bread, cheese and some apples for the picnic.",
    "Le mot de passe est rangé dans le gestionnaire.",
])
def test_texte_ordinaire(text: str) -> None:
    """V11 : du texte ordinaire ne déclenche rien."""
    assert kinds(text) == []


def test_place_sans_recopier_le_secret() -> None:
    """V11 : sorte, champ et ligne (pour le texte seulement), jamais la valeur trouvée."""
    found = find_sensitive({"title": "mdp: Hunter2!", "summary": "ok", "tags": ["pin: 4821"],
                            "body": "ligne\nmot de passe : Hunter2!\r\n3 BTC"})
    assert found == [
        {"kind": "password", "field": "title", "line": None},
        {"kind": "password", "field": "tags", "line": None},
        {"kind": "password", "field": "body", "line": 2},
        {"kind": "amount", "field": "body", "line": 3},
    ]
    assert "Hunter2" not in str(found)


def test_au_plus_vingt() -> None:
    assert len(find_sensitive({"body": "\n".join(["mdp: abcdef"] * 50)})) == sensitive.MAX_FINDINGS == 20


@pytest.mark.parametrize("value", [None, 3, "", [], {"x": 1}])
def test_champs_vides_ou_bizarres(value) -> None:
    assert find_sensitive({"title": value, "body": value}) == []
