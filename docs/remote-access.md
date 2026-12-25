# Remote access: Radastra in claude.ai (web and phone)

*English · [Français](https://github.com/Stealtharrow90/radastra/blob/HEAD/docs/acces-a-distance.md)*

*Advanced option. Guide written for Radastra 0.1.0 on Windows; allow about an hour. Cloudflare's menus change often: if a name differs slightly, look for the closest one.*

Without this guide, Radastra never leaves your computer: Claude Code and Claude Desktop start it themselves. claude.ai (website and mobile app) runs on Anthropic's servers and cannot reach your computer. This guide makes it possible with three pieces:

1. **`radastra --http`**: Radastra answers on your computer, at the local address `http://127.0.0.1:8765/mcp`, invisible from the Internet.
2. **Cloudflare Tunnel**: publishes that address on the Internet over HTTPS (for example `https://memory.your-domain.com/mcp`), without opening any port on your router.
3. **Cloudflare Access**: lets only you through. It handles the sign-in (OAuth) that claude.ai asks for, then passes on a signed token; Radastra checks that token itself on every request.

## What claude.ai will be able to do, and not do

- Read, search and list the notes **of the domains you choose, and only those** (setting `[remote] domains`, empty by default). Other domains, the system folder and the "To review" inbox stay invisible.
- Drop note suggestions into "To review" (the `memory_write` tool). No suggestion enters your vault without your click in the window.
- Nothing else: no editing, no deleting.
- At most 60 requests per minute (setting `[remote] rate_limit`).
- **Your computer must be on, your Windows session open and `radastra --http` running.** Otherwise claude.ai shows a connection error.

## What you need

- Radastra installed, with your vault chosen (the window works).
- A Cloudflare account (free) and its **Zero Trust** space, free plan ("Free").
- A **domain name managed by Cloudflare**, for example bought from Cloudflare (about 10 USD a year). Free quick tunnels (`trycloudflare.com`) will not do: Access cannot protect them.

In this guide, `your-domain.com` is your domain name and `memory` the subdomain chosen for Radastra.

## Step 1: choose the visible domains

Open your configuration file (its location is given in the README, section "Where things are") and list the domains claude.ai may read:

```toml
[remote]
domains = ["explorations"]
```

Never list a domain that holds sensitive information (health, money, identity): everything listed here can be read from claude.ai.

## Step 2: create the Cloudflare Access application

Cloudflare recommends creating the protection **before** the tunnel, so that the address is never open to everyone.

1. In the Cloudflare dashboard, open **Zero Trust**, then **Access controls → Applications**.
2. **Create new application**, then **Self-hosted and private**.
3. **Add public hostname**: subdomain `memory`, domain `your-domain.com`.
4. **Access policies**: create an **Allow** rule that includes (**Include**) **Emails** with your own email address only.
5. **Authentication**: choose **One-time PIN** (a code sent by email) or a Google account.
6. **Create**.
7. Open the application again (three dots → **Edit**), **Advanced settings** tab: turn on **Managed OAuth**. In **Allowed redirect URIs**, add `https://claude.ai/api/mcp/auth_callback`. **Save**.
8. Write down two values for step 4:
   - the **Application Audience (AUD) Tag**, in the application's settings (**Additional settings**);
   - your Zero Trust **team name** ("Team name" or "Team domain", in the Zero Trust settings): your team address is `<name>.cloudflareaccess.com`.

## Step 3: create the tunnel

1. In Zero Trust, **Networking → Tunnels → Create a tunnel**. Give it a name (for example `radastra`).
2. Choose **Windows**. Cloudflare shows an install command: open PowerShell **as administrator** and paste it. It installs `cloudflared` as a Windows service, which starts by itself with the computer.
3. Wait until the tunnel is **Healthy**, then **Continue**.
4. **Routes** tab → **Add route → Published application**:
   - subdomain `memory`, domain `your-domain.com`;
   - **Service URL**: `http://127.0.0.1:8765` (not `localhost`, which may point to another address).
5. **Add route**.

## Step 4: configure Radastra

Complete your configuration file with the values from step 2:

```toml
[server]
host = "127.0.0.1"
port = 8765

[remote]
domains = ["explorations"]
team_domain = "<name>.cloudflareaccess.com"
audience = "<the AUD value you copied>"
public_host = "memory.your-domain.com"
rate_limit = 60
```

Start Radastra in HTTP mode in PowerShell:

```powershell
radastra --http
```

Leave that window open, then check from a second PowerShell window:

```powershell
radastra --diagnostic --online
```

What you should read:

- local server: **OK** (it refuses requests without a token, answer 403);
- public address: **OK** (Cloudflare Access protects it, answer 401 or 403).

If either line says **error** with an answer 200, stop everything: the address is not protected. Check step 2 again before going on.

## Step 5: add the connector in claude.ai

1. On claude.ai: **Settings → Connectors → Add custom connector**.
2. Name: `Radastra`. URL: `https://memory.your-domain.com/mcp`.
3. **Connect**: a Cloudflare page opens; enter your email, then the code you receive.
4. The connector also shows up in the Claude mobile app. Try: "Search Radastra for what I wrote about…".

## Step 6: start Radastra by itself when you sign in

To avoid starting `radastra --http` by hand, create a scheduled task. First close the window from step 4, then, in PowerShell (no administrator rights needed):

```powershell
$exe = (Get-Command radastra).Source
$action = New-ScheduledTaskAction -Execute $exe -Argument "--http"
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero)
Register-ScheduledTask -TaskName "Radastra HTTP" -Action $action -Trigger $trigger -Settings $settings
```

Each time you sign in, a Radastra window opens: minimise it, do not close it. To start it right away:

```powershell
Start-ScheduledTask -TaskName "Radastra HTTP"
```

## Cutting access

- From your phone: in claude.ai, disconnect or remove the connector; in Cloudflare Zero Trust, revoke your session for the application.
- From the computer:

```powershell
Stop-ScheduledTask -TaskName "Radastra HTTP"
```

- To remove everything: `Unregister-ScheduledTask -TaskName "Radastra HTTP"`, then delete the tunnel and the application in Zero Trust.

## Troubleshooting

- **claude.ai cannot connect**: is your computer on, and `radastra --http` running? Then run `radastra --diagnostic --online`.
- **"radastra" is not recognised** in PowerShell: close and reopen PowerShell after installing (the program's path is only read when PowerShell starts).
- **`radastra --http` refuses to start**: it needs `team_domain` and `audience`, both filled in (step 4).
- **Configuration not found**: if Claude Desktop created your configuration, it is in `%LOCALAPPDATA%\Packages\Claude_…\LocalCache\Roaming\Radastra\config.toml`. Radastra finds it there by itself.
- **"Too many requests"**: raise `rate_limit` (a search from claude.ai costs about 5 requests).

The detailed behaviour (token check, error cases) is described in the [specification](https://github.com/Stealtharrow90/radastra/blob/HEAD/docs/specification.md) (in French), sections 12 and 17.
