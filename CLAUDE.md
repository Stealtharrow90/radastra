# Radastra — conventions du code

Radastra est une mémoire persistante pour assistants IA : des notes Markdown compatibles Obsidian, un index SQLite jetable, un serveur MCP local. Licence AGPL-3.0.

## Règles
- Python 3.11+, géré avec uv. Chemins toujours avec `pathlib`, jamais de `/` ou `\` écrits à la main.
- Noms (variables, fonctions, fichiers) en anglais ; commentaires et docstrings en français.
- Aucun texte affiché en dur : tout passe par `src/radastra/locales/<langue>.json` ; une clé absente retombe sur l'anglais.
- Descriptions des outils MCP en anglais.
- Rien de personnel dans le dépôt : chemins, domaines et couleurs viennent de la configuration (voir `config.example.toml`).
- Aucun secret, aucune note, aucune télémétrie.
- Fichiers lus et écrits en UTF-8 avec des fins de ligne `\n`.
- Les fichiers Markdown font foi ; l'index SQLite doit pouvoir être reconstruit à tout moment.
- Le comportement attendu est décrit dans `docs/specification.md` ; chaque cas doit avoir son test dans `tests/`.
- Dépendances : licences permissives ou libres compatibles avec la GPL uniquement — MIT, MIT-0, BSD, Apache-2.0, PSF, GPL-3.0 ou AGPL-3.0 (PSF et MIT-0 acceptées pour les dépendances du SDK `mcp`).
