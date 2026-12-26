# Radastra

<!-- mcp-name: io.github.Stealtharrow90/radastra -->

*English · [Français](https://github.com/Stealtharrow90/radastra/blob/HEAD/README.fr.md)*

**See what Claude remembers. Decide what it keeps.**

Radastra gives Claude a memory made of your own Markdown notes, on your computer. A window shows that memory as a galaxy: which notes Claude has just read, and which ones it would like to add. Nothing it suggests goes in without your click.

![Radastra: the notes Claude has read light up, a suggested note is opened, then kept](https://raw.githubusercontent.com/Stealtharrow90/radastra/HEAD/docs/images/demo-en.webp)

[![PyPI](https://img.shields.io/pypi/v/radastra)](https://pypi.org/project/radastra/)
[![Tests](https://github.com/Stealtharrow90/radastra/actions/workflows/tests.yml/badge.svg)](https://github.com/Stealtharrow90/radastra/actions/workflows/tests.yml)
[![AGPL-3.0](https://img.shields.io/badge/licence-AGPL--3.0-blue)](https://github.com/Stealtharrow90/radastra/blob/HEAD/LICENSE)

## What you get

- **You see what Claude read.** Notes read in the last two hours are circled in the galaxy and listed under "Read by Claude".
- **You decide what it keeps.** A note suggested by Claude waits in "To review": "Keep", "Correct" or "Refuse". Anything that looks like a password or a key is flagged first. Claude only suggests when you ask it to remember something.
- **Outdated notes get fixed, not piled up.** Tell Claude that something has changed: it suggests a change to the note, the window shows the text before and after, and you apply it or refuse it.
- **It stays yours.** Plain Markdown files, readable with or without [Obsidian](https://obsidian.md). An existing Obsidian vault works as it is.
- **Claude reads little.** A short "wake-up" note first, then the summary of a domain, then only the notes it needs.
- **No blank page.** "Import what Claude knows about me" prepares a message for claude.ai; you paste the reply into "To review" and keep what is right.
- **No account, no telemetry.** Radastra itself sends nothing anywhere. The notes Claude reads do go to Anthropic, like anything you write to Claude.

## Install

**Windows**: download `Radastra-Setup-<version>.exe` from the [Releases page](https://github.com/Stealtharrow90/radastra/releases/latest) and run it. No administrator rights, no Python needed. The installer is not code-signed yet, so Windows may show "Windows protected your PC": "More info" → "Run anyway".

**macOS, Linux, or Windows without the installer**: install [uv](https://docs.astral.sh/uv/getting-started/installation/), then in a terminal:

```bash
uv tool install radastra
```

On Linux, the window also needs Qt:

```bash
uv tool install radastra --with "pywebview[qt]"
```

## First steps

1. **Open the window**: Start menu on Windows, or `radastra --ui` in a terminal. It opens on an example vault belonging to Alex, an invented person, with a short guided tour.
2. **Choose your vault**: "Choose my vault" button in the banner. An empty folder becomes a starter vault; a folder that already holds Markdown notes is used as it is.
3. **Connect to Claude**: quit Claude Desktop, then click "Connect to Claude" in the window. Radastra adds itself to Claude Desktop's settings, after making a copy of them. The same panel gives the command for Claude Code and for other assistants.
4. **Open Claude and ask**: "What is in my Radastra memory?"

If something does not work, `radastra --diagnostic` says what is wrong.

## Is it for you?

**Yes, if** you use Claude Desktop or Claude Code, you want to know what it remembers about you, and you like keeping your notes in files you can open yourself.

**Probably not, if** you want a memory that fills itself without asking you, search by meaning rather than by words, or a memory shared by a team. Other tools do that better.

**How far along is it?** Version 0.1, by one person, used every day on Windows with Claude Desktop and Claude Code. The full test suite runs on Windows, macOS and Linux on every change, including clicks in the real window; daily use on macOS and Linux has not been tested yet. If you try it there, [tell me how it went](https://github.com/Stealtharrow90/radastra/issues).

## Connect by hand

The "Connect to Claude" button does this for you. By hand:

**Claude Code**: in a terminal,

```powershell
claude mcp add --scope user radastra -- radastra
```

To have Claude Code keep your notes up to date as well, open the window: "To review" → "Writing rules for Claude Code". Claude Code can reach the files on your computer, and so your vault, without going through Radastra: these rules are guidance, not a lock.

**Claude Desktop**: Settings → Developer → "Edit Config", then add:

```json
{
  "mcpServers": {
    "radastra": {
      "command": "radastra"
    }
  }
}
```

If Claude cannot find the command, use the full path shown in the window's "Connect to Claude" panel, with doubled backslashes on Windows. On Windows, "Edit Config" sometimes opens a file that Claude does not read; the button in the window picks the right one. Quit Claude completely, then open it again.

**claude.ai (web, phone)**: possible with `radastra --http`, behind a Cloudflare tunnel protected by Cloudflare Access. Only the domains you choose are visible, and Claude can only drop suggestions into "To review". This setup needs a domain name and a Cloudflare account; step-by-step guide: [`docs/remote-access.md`](https://github.com/Stealtharrow90/radastra/blob/HEAD/docs/remote-access.md).

## Connect Radastra to ChatGPT

Tried in December 2026 with the ChatGPT app for Windows, on the free plan, in "Work" mode. In "Chat" mode, ChatGPT does not see Radastra. Other systems and the chatgpt.com website have not been tried.

1. First choose your vault in the Radastra window (see "First steps").
2. In ChatGPT, open the settings, then the Plugins page, and add an MCP server from its "Add" menu (tried with the app in French; the English labels may differ slightly).
3. Name: `radastra`. Type: "STDIO". Command to launch: the one the "Connect to Claude" panel gives under "Another assistant", for example `C:\Users\<you>\AppData\Local\Programs\Radastra\radastra.exe` (single backslashes, no quotes). Leave the rest empty, then save.
4. Start a new conversation in "Work" mode and ask, for example: "According to my Radastra memory, …".

The notes ChatGPT reads are sent to OpenAI, just as the ones Claude reads are sent to Anthropic. Radastra's tools cannot change your notes (since version 0.1.6 they can drop a suggestion into "To review"; not tried with ChatGPT yet), but in "Work" mode ChatGPT can change files itself if you tell it where your vault folder is. Radastra asks it to follow your rules or, without rules, to leave the files alone: this is guidance, not a lock.

## Commands

| Command | What it does |
| --- | --- |
| `radastra --ui` | Opens the galaxy window |
| `radastra --diagnostic` | Checks the installation and the configuration (`--online`: also checks the public address) |
| `radastra --lint` | Checks the vault without changing anything: stale notes, broken links, invalid headers |
| `radastra --usage` | Estimates the tokens served to Claude |
| `radastra` | Local MCP server; the Claude app starts it |
| `radastra --http` | MCP server for remote access |

## Where things are

- **Your notes**: in the vault folder you chose. The files are the source of truth; the search index is rebuilt in memory at each launch.
- **The configuration**: `%APPDATA%\Radastra\config.toml` on Windows, `~/Library/Application Support/Radastra/config.toml` on macOS, `~/.config/Radastra/config.toml` on Linux. Commented example: [`config.example.toml`](https://github.com/Stealtharrow90/radastra/blob/HEAD/config.example.toml).
- **The detailed behaviour**, case by case: [`docs/specification.md`](https://github.com/Stealtharrow90/radastra/blob/HEAD/docs/specification.md) (in French).

## For developers

```powershell
uv sync
uv run pytest -q
```

Windows installer (needs [Inno Setup 6](https://jrsoftware.org/isinfo.php)): `powershell -File packaging\windows\build.ps1`, result in `packaging\windows\Output`.

Code conventions: [`CLAUDE.md`](https://github.com/Stealtharrow90/radastra/blob/HEAD/CLAUDE.md). Third-party libraries and their licences: [`THIRD-PARTY.md`](https://github.com/Stealtharrow90/radastra/blob/HEAD/THIRD-PARTY.md). How to contribute: [`CONTRIBUTING.md`](https://github.com/Stealtharrow90/radastra/blob/HEAD/CONTRIBUTING.md).

Radastra is written with the help of Claude Code (Anthropic).

## Support

Radastra is free and will stay free. If it is useful to you, you can support its development on [GitHub Sponsors](https://github.com/sponsors/Stealtharrow90).

## Code signing policy

*Status: application to SignPath Foundation planned, not sent yet. Until it is accepted, the Windows installer and programs are not signed.*

Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org).

- Committers and reviewers: [Stealtharrow90](https://github.com/Stealtharrow90)
- Approvers: [Stealtharrow90](https://github.com/Stealtharrow90)

Only the programs built from this repository are signed: `radastra.exe`, `radastra-ui.exe` and the installer. GitHub Actions builds them from the source code ([`windows.yml`](https://github.com/Stealtharrow90/radastra/blob/HEAD/.github/workflows/windows.yml)), and each release is approved by hand before it is signed. Files from other projects included in the installer (Python, its libraries, Windows runtime files) keep their own signature, or have none.

Privacy: this program will not transfer any information to other networked systems unless specifically requested by the user or the person installing or operating it. In Radastra, that only happens if you set up remote access (Cloudflare) or run `radastra --diagnostic --online`.

## Licence

Copyright (C) 2026 Stealtharrow90

[AGPL-3.0-or-later](https://github.com/Stealtharrow90/radastra/blob/HEAD/LICENSE)
