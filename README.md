# Radastra

<!-- mcp-name: io.github.Stealtharrow90/radastra -->

*English · [Français](https://github.com/Stealtharrow90/radastra/blob/HEAD/README.fr.md)*

A memory for Claude, made of your own notes. You write notes in Markdown, grouped by domain (or Claude suggests them); Claude reads them when it needs to, instead of forgetting everything between conversations. The notes stay ordinary files on your computer, readable with or without [Obsidian](https://obsidian.md).

The name comes from the Latin *radix* (root) and *astra* (stars): from the root to the stars.

> Version 0.1: usable, used daily on Windows with Claude Desktop and Claude Code. On every change, the full test suite runs on Windows, macOS and Linux, including opening the real window and clicking "Keep", "Refuse" and "Change vault" in it; daily use on macOS and Linux is not tested yet.

## What Radastra does

- **Claude reads your notes** through the MCP protocol: first a short "wake-up" note, then the summary of a domain, then only the notes it needs. Radastra's tools can neither change nor delete a note.
- **Claude suggests, you decide.** A note suggested by Claude waits in "To review"; no suggestion enters your vault without your click ("Keep", "Correct" or "Refuse"). Anything that looks like a password or a key is flagged before it is kept.
- **Claude Code writes by your rules.** Claude Code has access to the files on your computer, and so to your vault, without going through Radastra. The window prepares rules to copy into its `CLAUDE.md` file: ask you before writing, or write directly what you tell it (only if the vault is tracked by Git, so that it can be undone). This is guidance, not a lock.
- **A window shaped like a galaxy** (`radastra --ui`): one star per note, one colour per domain, the links between notes. Click a star to read the note or edit it. "Read by Claude" shows the notes Claude has read in the last two hours.
- **No blank page to start from**: the "Import what Claude knows about me" button prepares a message to paste into claude.ai; Claude replies with notes that you paste into "To review", then you keep the ones that are right.
- **Nothing is sent anywhere**: no telemetry, no account. Your notes only leave your computer if you turn on remote access yourself (see below).

## Install

**Windows**: download `Radastra-Setup-<version>.exe` from the [Releases page](https://github.com/Stealtharrow90/radastra/releases/latest) and run it. No administrator rights, no Python needed. It adds Radastra to the Start menu and the `radastra` command to the terminal; uninstall it from Settings → Apps (your configuration and your vault are kept). As long as the installer is not code-signed, Windows may show a "Windows protected your PC" warning: "More info" → "Run anyway".

**Other systems, or without the installer**: you need [uv](https://docs.astral.sh/uv/getting-started/installation/), the tool that installs Radastra and the Python it needs. In a terminal:

```powershell
uv tool install radastra
```

On Linux, the window also needs Qt, installed along with Radastra:

```bash
uv tool install radastra --with "pywebview[qt]"
```

Then check the installation:

```powershell
radastra --diagnostic
```

## First steps

1. **Open the window**:

   ```powershell
   radastra --ui
   ```

   On first launch it shows an example vault belonging to Alex, an invented person, and a six-step guided tour explains what you see.

2. **Choose your vault**: "Choose my vault" button in the banner. An empty folder becomes a starter vault, ready to fill; a folder that already holds Markdown notes (an Obsidian vault, for example) is used as it is. Radastra writes the configuration file itself.

3. **Connect Radastra to Claude** (see below), then restart the Claude app.

4. **Fill your vault**: write your notes, or use "To review" → "Import what Claude knows about me".

## Connect Radastra to Claude

**Claude Code**: in a terminal,

```powershell
claude mcp add --scope user radastra -- radastra
```

To have Claude Code keep your notes up to date as well, open the window: "To review" → "Writing rules for Claude Code".

**Claude Desktop**: Settings → Developer → "Edit Config", which opens the `claude_desktop_config.json` file. Add:

```json
{
  "mcpServers": {
    "radastra": {
      "command": "radastra"
    }
  }
}
```

With the Windows installer, use the full path: `"C:\\Users\\<you>\\AppData\\Local\\Programs\\Radastra\\radastra.exe"`. With uv, if Claude cannot find the command, replace `"radastra"` with its full path, given by `uv tool dir --bin` (on Windows: `C:\\Users\\<you>\\.local\\bin\\radastra.exe`, with doubled backslashes). Restart Claude Desktop: Radastra appears in the list of connectors.

**claude.ai (web, phone)**: possible with `radastra --http`, behind a Cloudflare tunnel protected by Cloudflare Access. Only the domains you choose are visible, and Claude can only drop suggestions into "To review". This setup needs a domain name and a Cloudflare account; step-by-step guide: [`docs/remote-access.md`](https://github.com/Stealtharrow90/radastra/blob/HEAD/docs/remote-access.md).

## Connect Radastra to ChatGPT

Tried in December 2026 with the ChatGPT app for Windows, on the free plan, in "Work" mode. In "Chat" mode, ChatGPT does not see Radastra. Other systems and the chatgpt.com website have not been tried.

1. First choose your vault in the Radastra window (see "First steps").
2. In ChatGPT, open the settings, then the Plugins page, and add an MCP server from its "Add" menu (tried with the app in French; the English labels may differ slightly).
3. Name: `radastra`. Type: "STDIO". Command to launch, with the Windows installer: `C:\Users\<you>\AppData\Local\Programs\Radastra\radastra.exe` (single backslashes, no quotes). Leave the rest empty, then save.
4. Start a new conversation in "Work" mode and ask, for example: "According to my Radastra memory, …".

The notes ChatGPT reads are sent to OpenAI, just as the ones Claude reads are sent to Anthropic. Radastra's tools stay read-only, but in "Work" mode ChatGPT can change files itself if you tell it where your vault folder is. Radastra asks it to follow your rules or, without rules, to wait for your approval: this is guidance, not a lock.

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

## Code signing policy

*Status: application to SignPath Foundation in progress. Until it is accepted, the Windows installer and programs are not signed.*

Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org).

- Committers and reviewers: [Stealtharrow90](https://github.com/Stealtharrow90)
- Approvers: [Stealtharrow90](https://github.com/Stealtharrow90)

Only the programs built from this repository are signed: `radastra.exe`, `radastra-ui.exe` and the installer. GitHub Actions builds them from the source code ([`windows.yml`](https://github.com/Stealtharrow90/radastra/blob/HEAD/.github/workflows/windows.yml)), and each release is approved by hand before it is signed. Files from other projects included in the installer (Python, its libraries, Windows runtime files) keep their own signature, or have none.

Privacy: this program will not transfer any information to other networked systems unless specifically requested by the user or the person installing or operating it. In Radastra, that only happens if you set up remote access (Cloudflare) or run `radastra --diagnostic --online`.

## Support

Radastra is free and will stay free. If it is useful to you, you can support its development on [GitHub Sponsors](https://github.com/sponsors/Stealtharrow90).

## Licence

Copyright (C) 2026 Stealtharrow90

[AGPL-3.0-or-later](https://github.com/Stealtharrow90/radastra/blob/HEAD/LICENSE)
