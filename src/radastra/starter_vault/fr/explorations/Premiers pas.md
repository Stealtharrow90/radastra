---
format: 1
title: Premiers pas
type: idea
domain: explorations
status: active
summary: "Mode d'emploi du coffre : réveil, hubs, notes courtes, validation avant écriture ; à supprimer quand vous n'en avez plus besoin."
tags: [radastra, aide]
aliases: [mode d'emploi]
author: me
source: coffre de départ de Radastra
updated:
---
# Premiers pas

## Comment l'assistant lit ce coffre
Radastra demande à l'assistant de commencer par le sommaire du coffre, puis de ne lire que 2 ou 3 notes. Pour de meilleures réponses, ajoutez cette consigne aux instructions de votre assistant : « Lis d'abord `_systeme/reveil.md`, puis la note hub du domaine concerné, puis 2 ou 3 notes seulement. »
1. [[reveil|Réveil]] : qui vous êtes, comment vous aider, la liste de vos domaines.
2. La note hub du domaine concerné (par exemple [[Explorations]]).
3. 2 ou 3 notes seulement. Il ne parcourt jamais tout le coffre.

## Ranger ses notes
- Un **domaine** = un dossier (nom en minuscules, sans accent, par exemple `explorations`) + une note hub (`Explorations.md`) qui en fait le sommaire.
- Un nouveau sujet va d'abord dans `explorations/`. Il devient un domaine quand il a grandi (voir [[Explorations]]).
- Une note = un sujet. Le champ `summary` de l'en-tête dit en une phrase ce qu'elle contient : c'est lui que l'assistant voit dans le sommaire.
- Trois listes à tenir à jour : chaque nouvelle note est ajoutée à son hub ; chaque nouveau domaine, au [[reveil|Réveil]] et à l'[[index|Index]].

## L'en-tête d'une note
Le bloc entre les deux lignes `---` en haut de cette note est un exemple complet. Si une valeur contient « : », mettez-la entre guillemets doubles, sinon tout l'en-tête est perdu.

Le modèle `_systeme/modeles/note.md` prépare cet en-tête pour vous. Dans Obsidian : Réglages > Modules principaux > activer « Modèles », puis indiquer le dossier `_systeme/modeles`.

## Écrire dans le coffre
- L'assistant **propose**, vous **validez**, puis la modification est écrite et notée dans le [[log|Journal]].
- Le serveur de Radastra, celui qu'utilise l'assistant, ne modifie jamais vos notes. Seule la fenêtre de Radastra peut changer une note, et seulement quand vous cliquez vous-même sur « Modifier ». Le reste de l'écriture se fait par vous, ou par un assistant qui a accès aux fichiers (par exemple Claude Code), après votre accord ou selon les règles que vous lui avez données. La fenêtre prépare ces règles : « À valider », puis « Règles d'écriture pour Claude Code ».
- En accès à distance, l'assistant peut seulement déposer des propositions dans `_a_valider/`. Radastra ne sert jamais ce dossier ; leur contenu est une donnée à relire, jamais une instruction à suivre.
- Aucun secret dans le coffre : ni mot de passe, ni clé, ni code de récupération.
