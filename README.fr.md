# Radastra

*[English](https://github.com/Stealtharrow90/radastra/blob/HEAD/README.md) · Français*

Une mémoire pour Claude, faite de vos propres notes. Vous écrivez (ou Claude propose) des notes Markdown rangées par domaine ; Claude les lit quand il en a besoin, au lieu de tout oublier d'une conversation à l'autre. Les notes restent des fichiers ordinaires sur votre ordinateur, lisibles avec ou sans [Obsidian](https://obsidian.md).

Le nom vient du latin *radix* (racine) et *astra* (étoiles) : de la racine aux étoiles.

> Version 0.1 : utilisable, utilisée chaque jour sous Windows avec Claude de bureau et Claude Code. À chaque modification, toute la suite de tests tourne sous Windows, macOS et Linux, y compris l'ouverture de la vraie fenêtre et les clics sur « Garder », « Refuser » et « Changer de coffre » ; l'usage quotidien sous macOS et Linux n'est pas encore testé.

## Ce que fait Radastra

- **Claude lit vos notes** par le protocole MCP : d'abord un court « réveil », puis le sommaire d'un domaine, puis seulement les notes utiles. Les outils de Radastra ne peuvent ni modifier ni supprimer une note.
- **Claude propose, vous décidez.** Une note proposée par Claude attend dans « À valider » ; aucune proposition n'entre dans votre coffre sans votre clic (« Garder », « Corriger » ou « Refuser »). Ce qui ressemble à un mot de passe ou à une clé est signalé avant d'être gardé.
- **Claude Code écrit selon vos règles.** Claude Code a accès aux fichiers de votre ordinateur, donc aussi à votre coffre, sans passer par Radastra. La fenêtre prépare des règles à copier dans son fichier `CLAUDE.md` : vous demander avant d'écrire, ou écrire directement ce que vous lui dites (seulement si le coffre est suivi par Git, pour pouvoir annuler). C'est une consigne, pas un verrou.
- **Une fenêtre en forme de galaxie** (`radastra --ui`) : une étoile par note, une couleur par domaine, les liens entre les notes. Cliquez une étoile pour lire la note ou la modifier. « Lu par Claude » montre les notes que Claude a lues ces deux dernières heures.
- **Démarrer sans page blanche** : le bouton « Importer ce que Claude sait de moi » prépare un message à coller dans claude.ai ; Claude répond avec des notes que vous collez dans « À valider », puis vous gardez celles qui sont justes.
- **Rien n'est envoyé** : aucune télémétrie, aucun compte. Vos notes ne quittent l'ordinateur que si vous activez vous-même l'accès à distance (voir plus bas).

## Installer

**Windows** : téléchargez `Radastra-Setup-<version>.exe` sur la [page des versions (Releases)](https://github.com/Stealtharrow90/radastra/releases/latest) et lancez-le. Ni droits d'administrateur ni Python nécessaires. Il ajoute Radastra au menu Démarrer et la commande `radastra` au terminal ; la désinstallation se fait dans Paramètres → Applications (votre configuration et votre coffre sont gardés). Tant que l'installateur n'est pas signé, Windows peut afficher « Windows a protégé votre ordinateur » : « Informations complémentaires » → « Exécuter quand même ».

**Autres systèmes, ou sans l'installateur** : il faut [uv](https://docs.astral.sh/uv/getting-started/installation/), l'outil qui installe Radastra et le Python dont il a besoin. Dans un terminal (PowerShell sous Windows) :

```powershell
uv tool install radastra
```

Sous Linux, la fenêtre a aussi besoin de Qt, à installer avec Radastra :

```bash
uv tool install radastra --with "pywebview[qt]"
```

Vérifiez ensuite l'installation :

```powershell
radastra --diagnostic
```

## Premiers pas

1. **Ouvrez la fenêtre** :

   ```powershell
   radastra --ui
   ```

   Au premier lancement, elle montre un coffre d'exemple, celui de Camille, une personne inventée, et une visite guidée en six étapes explique ce que vous voyez.

2. **Choisissez votre coffre** : bouton « Choisir mon coffre » dans le bandeau. Un dossier vide devient un coffre de départ, prêt à remplir ; un dossier qui contient déjà des notes Markdown (un coffre Obsidian, par exemple) est utilisé tel quel. Radastra écrit lui-même le fichier de configuration.

3. **Branchez Radastra à Claude** (voir ci-dessous), puis redémarrez l'application Claude.

4. **Remplissez votre coffre** : écrivez vos notes, ou utilisez « À valider » → « Importer ce que Claude sait de moi ».

## Brancher Radastra à Claude

**Claude Code** : dans un terminal,

```powershell
claude mcp add --scope user radastra -- radastra
```

Pour que Claude Code tienne aussi vos notes à jour, ouvrez la fenêtre : « À valider » → « Règles d'écriture pour Claude Code ».

**Claude de bureau** : menu Réglages → Développeur → « Modifier la configuration », ce qui ouvre le fichier `claude_desktop_config.json`. Ajoutez-y :

```json
{
  "mcpServers": {
    "radastra": {
      "command": "radastra"
    }
  }
}
```

Avec l'installateur Windows, utilisez le chemin complet : `"C:\\Users\\<vous>\\AppData\\Local\\Programs\\Radastra\\radastra.exe"`. Avec uv, si Claude ne trouve pas la commande, remplacez `"radastra"` par son chemin complet, que donne `uv tool dir --bin` (sous Windows : `C:\\Users\\<vous>\\.local\\bin\\radastra.exe`, avec des barres doublées). Redémarrez Claude de bureau : Radastra apparaît dans la liste des connecteurs.

**claude.ai (web, téléphone)** : possible avec `radastra --http`, derrière un tunnel Cloudflare protégé par Cloudflare Access. Seuls les domaines que vous choisissez sont visibles, et Claude ne peut que déposer des propositions dans « À valider ». Cette installation demande un nom de domaine et un compte Cloudflare ; mode d'emploi pas à pas : [`docs/acces-a-distance.md`](https://github.com/Stealtharrow90/radastra/blob/HEAD/docs/acces-a-distance.md).

## Brancher Radastra à ChatGPT

Essayé en décembre 2026 avec l'application ChatGPT pour Windows, forfait gratuit, en mode « Work ». En mode « Chat », ChatGPT ne voit pas Radastra. Les autres systèmes et le site chatgpt.com n'ont pas été essayés.

1. Choisissez d'abord votre coffre dans la fenêtre Radastra (voir « Premiers pas »).
2. Dans ChatGPT : Paramètres → Plugins → « Ajouter » → « Ajouter un serveur MCP ».
3. Nom : `radastra`. Type : « STDIO ». Commande à lancer, avec l'installateur Windows : `C:\Users\<vous>\AppData\Local\Programs\Radastra\radastra.exe` (barres simples, sans guillemets). Laissez le reste vide, puis « Enregistrer ».
4. Ouvrez une nouvelle conversation en mode « Work » et demandez par exemple : « D'après ma mémoire Radastra, … ».

Les notes que ChatGPT lit sont transmises à OpenAI, comme celles que Claude lit le sont à Anthropic. Les outils de Radastra restent en lecture seule, mais en mode « Work », ChatGPT peut modifier lui-même des fichiers si vous lui indiquez le dossier de votre coffre. Radastra lui demande de suivre vos règles ou, sans règles, d'attendre votre accord : c'est une consigne, pas un verrou.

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

## Politique de signature du code (Code signing policy)

*État : candidature auprès de SignPath Foundation en cours. Tant qu'elle n'est pas acceptée, l'installateur et les programmes Windows ne sont pas signés.*

Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org) (signature du code gratuite fournie par SignPath.io, certificat de SignPath Foundation).

- Auteurs et relecteurs : [Stealtharrow90](https://github.com/Stealtharrow90)
- Approbateurs : [Stealtharrow90](https://github.com/Stealtharrow90)

Seuls les programmes fabriqués à partir de ce dépôt sont signés : `radastra.exe`, `radastra-ui.exe` et l'installateur. GitHub Actions les fabrique à partir du code source ([`windows.yml`](https://github.com/Stealtharrow90/radastra/blob/HEAD/.github/workflows/windows.yml)), et chaque version est approuvée à la main avant d'être signée. Les fichiers d'autres projets inclus dans l'installateur (Python, ses bibliothèques, fichiers d'exécution de Windows) gardent leur propre signature, ou n'en ont pas.

Vie privée : ce programme ne transmet aucune information à d'autres systèmes en réseau, sauf si l'utilisateur, ou la personne qui l'installe ou l'utilise, le demande expressément. Dans Radastra, cela n'arrive que si vous mettez en place l'accès à distance (Cloudflare) ou lancez `radastra --diagnostic --online`.

## Soutenir

Radastra est gratuit et le restera. S'il vous est utile, vous pouvez soutenir son développement sur [GitHub Sponsors](https://github.com/sponsors/Stealtharrow90).

## Licence

Copyright (C) 2026 Stealtharrow90

[AGPL-3.0-or-later](https://github.com/Stealtharrow90/radastra/blob/HEAD/LICENSE)
