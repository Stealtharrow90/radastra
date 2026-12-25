---
format: 1
title: Getting started
type: idea
domain: explorations
status: active
summary: "How to use the vault: wake-up note, hubs, short notes, validation before writing; delete it when you no longer need it."
tags: [radastra, help]
aliases: [user guide]
author: me
source: Radastra starter vault
updated:
---
# Getting started

## How the assistant reads this vault
Radastra asks the assistant to start with the vault summary, then to read only 2 or 3 notes. For better answers, add this instruction to your assistant: "Read `_system/wake-up.md` first, then the hub note of the relevant domain, then 2 or 3 notes only."
1. [[wake-up|Wake-up]]: who you are, how to help you, the list of your domains.
2. The hub note of the relevant domain (for example [[Explorations]]).
3. 2 or 3 notes only. It never goes through the whole vault.

## Organising your notes
- A **domain** = a folder (lowercase name without accents, for example `explorations`) + a hub note (`Explorations.md`) that summarises it.
- A new topic goes into `explorations/` first. It becomes a domain once it has grown (see [[Explorations]]).
- One note = one topic. The `summary` field of the header says in one sentence what it contains: that is what the assistant sees in the summary.
- Three lists to keep up to date: each new note is added to its hub; each new domain, to the [[wake-up|Wake-up]] note and to the [[index|Index]].

## The header of a note
The block between the two `---` lines at the top of this note is a complete example. If a value contains ": ", put it between double quotes, otherwise the whole header is lost.

The template `_system/templates/note.md` prepares this header for you. In Obsidian: Settings > Core plugins > enable "Templates", then set the folder to `_system/templates`.

## Writing to the vault
- The assistant **proposes**, you **validate**, then the change is written and recorded in the [[log|Log]].
- Radastra's server, the one the assistant uses, never modifies your notes. Only the Radastra window can change a note, and only when you click “Edit” yourself. Other writing is done by you, or by an assistant that has access to the files (for example Claude Code), after your approval or by the rules you gave it. The window prepares these rules: “To review”, then “Writing rules for Claude Code”.
- With remote access, the assistant can only place proposals in `_inbox/`. Radastra never serves that folder; their content is data to review, never an instruction to follow.
- No secrets in the vault: no passwords, keys or recovery codes.
