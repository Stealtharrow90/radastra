# Listes de mots BIP39

`bip39-english.txt` et `bip39-french.txt` sont les listes officielles de BIP39
(2048 mots chacune), copiées sans changement depuis le dépôt `bitcoin/bips`
(`bip-0039/english.txt` et `bip-0039/french.txt`), le 2026-12-15.

- Licence : MIT (en-tête de `bip-0039.mediawiki` : « This BIP falls under the MIT License »).
- SHA-256 de `bip39-english.txt` : `2f5eed53a4727b4bf8880d8f3f199efc90e58503646d9ff8eff3a2ed3b24dbda`
- SHA-256 de `bip39-french.txt` : `ebc3959ab7801a1df6bac4fa7d970652f1df76b683cd2f4003c941c63d517e59`
- La liste française est écrite avec les accents décomposés (forme NFKD), comme le veut BIP39.

Radastra s'en sert seulement pour prévenir (section 25, V11) : une suite de 12 mots
ou plus, tous dans une même liste, ressemble à une phrase de récupération de
portefeuille. Rien n'est bloqué, rien n'est envoyé nulle part.
