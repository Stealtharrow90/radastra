# Radastra

*[English](https://github.com/Stealtharrow90/radastra/blob/HEAD/README.md) · Français*

**Voyez ce que Claude retient. Décidez ce qu'il garde.**

Radastra donne à Claude une mémoire faite de vos propres notes Markdown, sur votre ordinateur. Une fenêtre montre cette mémoire comme une galaxie : les notes que Claude vient de lire, et celles qu'il aimerait ajouter. Rien de ce qu'il propose n'entre sans votre clic.

![Radastra : les notes lues par Claude s'allument, une note proposée est ouverte, puis gardée](https://raw.githubusercontent.com/Stealtharrow90/radastra/HEAD/docs/images/demo-fr.webp)

[![PyPI](https://img.shields.io/pypi/v/radastra)](https://pypi.org/project/radastra/)
[![Tests](https://github.com/Stealtharrow90/radastra/actions/workflows/tests.yml/badge.svg)](https://github.com/Stealtharrow90/radastra/actions/workflows/tests.yml)
[![AGPL-3.0](https://img.shields.io/badge/licence-AGPL--3.0-blue)](https://github.com/Stealtharrow90/radastra/blob/HEAD/LICENSE)

## Ce que vous y gagnez

- **Vous voyez ce que Claude a lu.** Les notes lues ces deux dernières heures sont entourées dans la galaxie et listées sous « Lu par Claude ».
- **Vous décidez ce qu'il garde.** Une note proposée par Claude attend dans « À valider » : « Garder », « Corriger » ou « Refuser ». Ce qui ressemble à un mot de passe ou à une clé est signalé avant. Claude ne propose que si vous lui demandez de retenir quelque chose.
- **Les notes dépassées se corrigent, elles ne s'empilent pas.** Dites à Claude que quelque chose a changé : il propose une modification de la note, la fenêtre montre l'avant et l'après, et vous l'appliquez ou la refusez.
- **Tout reste à vous.** Des fichiers Markdown ordinaires, lisibles avec ou sans [Obsidian](https://obsidian.md). Un coffre Obsidian existant marche tel quel.
- **Claude lit peu.** D'abord un court « réveil », puis le sommaire d'un domaine, puis seulement les notes utiles.
- **Pas de page blanche.** « Importer ce que Claude sait de moi » prépare un message pour claude.ai ; vous collez la réponse dans « À valider » et gardez ce qui est juste.
- **Aucun compte, aucune télémétrie.** Radastra lui-même n'envoie rien. Les notes que Claude lit sont transmises à Anthropic, comme tout ce que vous écrivez à Claude.

## Installer

**Windows** : téléchargez `Radastra-Setup-<version>.exe` sur la [page des versions](https://github.com/Stealtharrow90/radastra/releases/latest) et lancez-le. Ni droits d'administrateur ni Python nécessaires. L'installateur n'est pas encore signé : Windows peut afficher « Windows a protégé votre ordinateur » ; cliquez alors sur « Informations complémentaires » → « Exécuter quand même ».

**macOS, Linux, ou Windows sans l'installateur** : installez [uv](https://docs.astral.sh/uv/getting-started/installation/), puis dans un terminal :

```bash
uv tool install radastra
```

Sous Linux, la fenêtre a aussi besoin de Qt :

```bash
uv tool install radastra --with "pywebview[qt]"
```

## Premiers pas

1. **Ouvrez la fenêtre** : menu Démarrer sous Windows, ou `radastra --ui` dans un terminal. Elle s'ouvre sur un coffre d'exemple, celui de Camille, une personne inventée, avec une courte visite guidée.
2. **Choisissez votre coffre** : bouton « Choisir mon coffre » dans le bandeau. Un dossier vide devient un coffre de départ ; un dossier qui contient déjà des notes Markdown est utilisé tel quel.
3. **Branchez-le à Claude** : quittez Claude de bureau, puis cliquez sur « Brancher à Claude » dans la fenêtre. Radastra s'ajoute aux réglages de Claude de bureau, après en avoir fait une copie. Le même panneau donne la commande pour Claude Code et pour d'autres assistants.
4. **Ouvrez Claude et demandez** : « Qu'y a-t-il dans ma mémoire Radastra ? »

Si quelque chose ne marche pas, `radastra --diagnostic` dit quoi.

## Est-ce pour vous ?

**Oui, si** vous utilisez Claude de bureau ou Claude Code, si vous voulez savoir ce qu'il retient de vous, et si vous aimez garder vos notes dans des fichiers que vous pouvez ouvrir vous-même.

**Sans doute pas, si** vous cherchez une mémoire qui se remplit sans rien demander, une recherche par le sens plutôt que par les mots, ou une mémoire partagée en équipe. D'autres outils font cela mieux.

**Où en est-il ?** Version 0.1, faite par une seule personne, utilisée chaque jour sous Windows avec Claude de bureau et Claude Code. À chaque modification, toute la suite de tests tourne sous Windows, macOS et Linux, y compris des clics dans la vraie fenêtre ; l'usage quotidien sous macOS et Linux n'est pas encore testé. Si vous l'essayez là, [dites-moi comment ça s'est passé](https://github.com/Stealtharrow90/radastra/issues).

## Brancher à la main

Le bouton « Brancher à Claude » le fait pour vous. À la main :

**Claude Code** : dans un terminal,

```powershell
claude mcp add --scope user radastra -- radastra
```

Pour que Claude Code tienne aussi vos notes à jour, ouvrez la fenêtre : « À valider » → « Règles d'écriture pour Claude Code ». Claude Code a accès aux fichiers de votre ordinateur, donc à votre coffre, sans passer par Radastra : ces règles sont une consigne, pas un verrou.

**Claude de bureau** : Réglages → Développeur → « Modifier la configuration », puis ajoutez :

```json
{
  "mcpServers": {
    "radastra": {
      "command": "radastra"
    }
  }
}
```

Si Claude ne trouve pas la commande, utilisez le chemin complet affiché dans le panneau « Brancher à Claude » de la fenêtre, avec des barres doublées sous Windows. Sous Windows, « Modifier la configuration » ouvre parfois un fichier que Claude ne lit pas ; le bouton de la fenêtre choisit le bon. Quittez complètement Claude, puis rouvrez-le.

**claude.ai (web, téléphone)** : possible avec `radastra --http`, derrière un tunnel Cloudflare protégé par Cloudflare Access. Seuls les domaines que vous choisissez sont visibles, et Claude ne peut que déposer des propositions dans « À valider ». Cette installation demande un nom de domaine et un compte Cloudflare ; mode d'emploi pas à pas : [`docs/acces-a-distance.md`](https://github.com/Stealtharrow90/radastra/blob/HEAD/docs/acces-a-distance.md).

## Brancher Radastra à ChatGPT

Essayé en décembre 2026 avec l'application ChatGPT pour Windows, forfait gratuit, en mode « Work ». En mode « Chat », ChatGPT ne voit pas Radastra. Les autres systèmes et le site chatgpt.com n'ont pas été essayés.

1. Choisissez d'abord votre coffre dans la fenêtre Radastra (voir « Premiers pas »).
2. Dans ChatGPT : Paramètres → Plugins → « Ajouter » → « Ajouter un serveur MCP ».
3. Nom : `radastra`. Type : « STDIO ». Commande à lancer : celle que donne le panneau « Brancher à Claude » sous « Autre assistant », par exemple `C:\Users\<vous>\AppData\Local\Programs\Radastra\radastra.exe` (barres simples, sans guillemets). Laissez le reste vide, puis « Enregistrer ».
4. Ouvrez une nouvelle conversation en mode « Work » et demandez par exemple : « D'après ma mémoire Radastra, … ».

Les notes que ChatGPT lit sont transmises à OpenAI, comme celles que Claude lit le sont à Anthropic. Les outils de Radastra ne peuvent pas modifier vos notes (depuis la version 0.1.6, ils peuvent déposer une proposition dans « À valider » ; pas encore essayé avec ChatGPT), mais en mode « Work », ChatGPT peut modifier lui-même des fichiers si vous lui indiquez le dossier de votre coffre. Radastra lui demande de suivre vos règles ou, sans règles, de ne pas toucher aux fichiers : c'est une consigne, pas un verrou.

## Commandes

| Commande | Ce qu'elle fait |
| --- | --- |
| `radastra --ui` | Ouvre la fenêtre galaxie |
| `radastra --diagnostic` | Vérifie l'installation et la configuration (`--online` : vérifie aussi l'adresse publique) |
| `radastra --lint` | Contrôle le coffre sans rien modifier : notes périmées, liens cassés, en-têtes invalides |
| `radastra --usage` | Estime les tokens servis à Claude |
| `radastra` | Serveur MCP local ; c'est l'application Claude qui le lance |
| `radastra --http` | Serveur MCP pour l'accès à distance |

## Où sont les choses

- **Vos notes** : dans le dossier du coffre que vous avez choisi. Ce sont les fichiers qui font foi ; l'index de recherche est reconstruit en mémoire à chaque lancement.
- **La configuration** : `%APPDATA%\Radastra\config.toml` sous Windows, `~/Library/Application Support/Radastra/config.toml` sous macOS, `~/.config/Radastra/config.toml` sous Linux. Exemple commenté : [`config.example.toml`](https://github.com/Stealtharrow90/radastra/blob/HEAD/config.example.toml).
- **Le comportement détaillé**, cas par cas : [`docs/specification.md`](https://github.com/Stealtharrow90/radastra/blob/HEAD/docs/specification.md).

## Pour les développeurs

```powershell
uv sync
uv run pytest -q
```

Installateur Windows (il faut [Inno Setup 6](https://jrsoftware.org/isinfo.php)) : `powershell -File packaging\windows\build.ps1`, résultat dans `packaging\windows\Output`.

Conventions du code : [`CLAUDE.md`](https://github.com/Stealtharrow90/radastra/blob/HEAD/CLAUDE.md). Bibliothèques tierces et leurs licences : [`THIRD-PARTY.md`](https://github.com/Stealtharrow90/radastra/blob/HEAD/THIRD-PARTY.md). Comment contribuer : [`CONTRIBUTING.md`](https://github.com/Stealtharrow90/radastra/blob/HEAD/CONTRIBUTING.md).

Radastra est écrit avec l'aide de Claude Code (Anthropic).

## Soutenir

Radastra est gratuit et le restera. S'il vous est utile, vous pouvez soutenir son développement sur [GitHub Sponsors](https://github.com/sponsors/Stealtharrow90).

## Politique de signature du code (Code signing policy)

*État : candidature auprès de SignPath Foundation prévue, pas encore envoyée. Tant qu'elle n'est pas acceptée, l'installateur et les programmes Windows ne sont pas signés.*

Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org) (signature du code gratuite fournie par SignPath.io, certificat de SignPath Foundation).

- Auteurs et relecteurs : [Stealtharrow90](https://github.com/Stealtharrow90)
- Approbateurs : [Stealtharrow90](https://github.com/Stealtharrow90)

Seuls les programmes fabriqués à partir de ce dépôt sont signés : `radastra.exe`, `radastra-ui.exe` et l'installateur. GitHub Actions les fabrique à partir du code source ([`windows.yml`](https://github.com/Stealtharrow90/radastra/blob/HEAD/.github/workflows/windows.yml)), et chaque version est approuvée à la main avant d'être signée. Les fichiers d'autres projets inclus dans l'installateur (Python, ses bibliothèques, fichiers d'exécution de Windows) gardent leur propre signature, ou n'en ont pas.

Vie privée : ce programme ne transmet aucune information à d'autres systèmes en réseau, sauf si l'utilisateur, ou la personne qui l'installe ou l'utilise, le demande expressément. Dans Radastra, cela n'arrive que si vous mettez en place l'accès à distance (Cloudflare) ou lancez `radastra --diagnostic --online`.

## Licence

Copyright (C) 2026 Stealtharrow90

[AGPL-3.0-or-later](https://github.com/Stealtharrow90/radastra/blob/HEAD/LICENSE)
