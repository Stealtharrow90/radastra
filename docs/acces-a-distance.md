# Accès à distance : Radastra dans claude.ai (web et téléphone)

*[English](https://github.com/Stealtharrow90/radastra/blob/HEAD/docs/remote-access.md) · Français*

*Option avancée. Guide écrit pour Radastra 0.1.0 sous Windows ; comptez environ une heure. Les menus de Cloudflare changent souvent : si un nom diffère un peu, cherchez le plus proche.*

Sans ce guide, Radastra ne quitte pas votre ordinateur : Claude Code et Claude de bureau le lancent eux-mêmes. claude.ai (site web et application mobile) fonctionne sur les serveurs d'Anthropic et ne peut pas joindre votre ordinateur. Ce guide le rend possible avec trois pièces :

1. **`radastra --http`** : Radastra répond sur votre ordinateur, à l'adresse locale `http://127.0.0.1:8765/mcp`, invisible depuis Internet.
2. **Cloudflare Tunnel** : publie cette adresse sur Internet en HTTPS (par exemple `https://memoire.votre-domaine.com/mcp`), sans ouvrir de port sur votre box.
3. **Cloudflare Access** : ne laisse passer que vous. Il s'occupe de la connexion (OAuth) que claude.ai demande, puis transmet un jeton signé ; Radastra vérifie lui-même ce jeton à chaque requête.

## Ce que claude.ai pourra faire, et ne pas faire

- Lire, chercher et lister les notes **des seuls domaines que vous choisissez** (réglage `[remote] domains`, vide par défaut). Les autres domaines, le dossier système et la boîte « À valider » restent invisibles.
- Déposer des propositions de notes dans « À valider » (outil `memory_write`). Aucune proposition n'entre dans votre coffre sans votre clic dans la fenêtre.
- Rien d'autre : ni modification, ni suppression.
- 60 requêtes par minute au plus (réglage `[remote] rate_limit`).
- **Votre ordinateur doit être allumé, votre session Windows ouverte et `radastra --http` lancé.** Sinon, claude.ai affiche une erreur de connexion.

## Ce qu'il vous faut

- Radastra installé, avec votre coffre choisi (la fenêtre fonctionne).
- Un compte Cloudflare (gratuit) et son espace **Zero Trust**, formule gratuite (« Free »).
- Un **nom de domaine géré par Cloudflare**, par exemple acheté chez Cloudflare (environ 10 USD par an). Les tunnels rapides gratuits (`trycloudflare.com`) ne conviennent pas : Access ne peut pas les protéger.

Dans ce guide, `votre-domaine.com` est votre nom de domaine et `memoire` le sous-domaine choisi pour Radastra.

## Étape 1 : choisir les domaines visibles

Ouvrez votre fichier de configuration (son emplacement est donné dans le README, rubrique « Où sont les choses ») et listez les domaines que claude.ai pourra lire :

```toml
[remote]
domains = ["explorations"]
```

N'y mettez jamais un domaine qui contient des informations sensibles (santé, argent, identité) : tout ce qui est listé ici peut être lu depuis claude.ai.

## Étape 2 : créer l'application Cloudflare Access

Cloudflare recommande de créer la protection **avant** le tunnel, pour que l'adresse ne soit jamais ouverte à tous.

1. Dans le tableau de bord Cloudflare, ouvrez **Zero Trust**, puis **Access controls → Applications**.
2. **Create new application**, puis **Self-hosted and private**.
3. **Add public hostname** : sous-domaine `memoire`, domaine `votre-domaine.com`.
4. **Access policies** : créez une règle **Allow** qui inclut (**Include**) **Emails** avec votre seule adresse e-mail.
5. **Authentication** : choisissez **One-time PIN** (un code envoyé par e-mail) ou un compte Google.
6. **Create**.
7. Rouvrez l'application (les trois points → **Edit**), onglet **Advanced settings** : activez **Managed OAuth**. Dans **Allowed redirect URIs**, ajoutez `https://claude.ai/api/mcp/auth_callback`. **Save**.
8. Notez deux valeurs pour l'étape 4 :
   - **Application Audience (AUD) Tag**, dans les réglages de l'application (**Additional settings**) ;
   - votre **nom d'équipe** Zero Trust (« Team name » ou « Team domain », dans les réglages de Zero Trust) : votre adresse d'équipe est `<nom>.cloudflareaccess.com`.

## Étape 3 : créer le tunnel

1. Dans Zero Trust, **Networking → Tunnels → Create a tunnel**. Donnez-lui un nom (par exemple `radastra`).
2. Choisissez **Windows**. Cloudflare affiche une commande d'installation : ouvrez PowerShell **en tant qu'administrateur** et collez-la. Elle installe `cloudflared` comme service Windows, qui démarre tout seul avec l'ordinateur.
3. Attendez que le tunnel soit **Healthy**, puis **Continue**.
4. Onglet **Routes → Add route → Published application** :
   - sous-domaine `memoire`, domaine `votre-domaine.com` ;
   - **Service URL** : `http://127.0.0.1:8765` (et non `localhost`, qui peut viser une autre adresse).
5. **Add route**.

## Étape 4 : configurer Radastra

Complétez votre fichier de configuration avec les valeurs de l'étape 2 :

```toml
[server]
host = "127.0.0.1"
port = 8765

[remote]
domains = ["explorations"]
team_domain = "<nom>.cloudflareaccess.com"
audience = "<la valeur AUD copiée>"
public_host = "memoire.votre-domaine.com"
rate_limit = 60
```

Lancez Radastra en mode HTTP dans PowerShell :

```powershell
radastra --http
```

Laissez cette fenêtre ouverte, puis, dans une deuxième fenêtre PowerShell, vérifiez :

```powershell
radastra --diagnostic --online
```

Ce que vous devez lire :

- serveur local : **OK** (il refuse les requêtes sans jeton, réponse 403) ;
- adresse publique : **OK** (Cloudflare Access protège, réponse 401 ou 403).

Si l'une des deux lignes dit **erreur** avec une réponse 200, arrêtez tout : l'adresse n'est pas protégée. Revérifiez l'étape 2 avant de continuer.

## Étape 5 : ajouter le connecteur dans claude.ai

1. Sur claude.ai : **Paramètres → Connecteurs → Ajouter un connecteur personnalisé**.
2. Nom : `Radastra`. Adresse : `https://memoire.votre-domaine.com/mcp`.
3. **Se connecter** : une page Cloudflare s'ouvre ; entrez votre e-mail, puis le code reçu.
4. Le connecteur apparaît aussi dans l'application mobile Claude. Essayez : « Cherche dans Radastra ce que j'ai noté sur… ».

## Étape 6 : lancer Radastra tout seul à l'ouverture de session

Pour ne pas relancer `radastra --http` à la main, créez une tâche planifiée. Fermez d'abord la fenêtre de l'étape 4, puis, dans PowerShell (sans droits d'administrateur) :

```powershell
$exe = (Get-Command radastra).Source
$action = New-ScheduledTaskAction -Execute $exe -Argument "--http"
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero)
Register-ScheduledTask -TaskName "Radastra HTTP" -Action $action -Trigger $trigger -Settings $settings
```

À chaque ouverture de session, une fenêtre de Radastra s'ouvre : réduisez-la, ne la fermez pas. Pour la démarrer tout de suite :

```powershell
Start-ScheduledTask -TaskName "Radastra HTTP"
```

## Couper l'accès

- Depuis le téléphone : dans claude.ai, déconnectez ou supprimez le connecteur ; dans Cloudflare Zero Trust, révoquez votre session pour l'application.
- Depuis l'ordinateur :

```powershell
Stop-ScheduledTask -TaskName "Radastra HTTP"
```

- Pour tout supprimer : `Unregister-ScheduledTask -TaskName "Radastra HTTP"`, puis supprimez le tunnel et l'application dans Zero Trust.

## En cas de problème

- **claude.ai n'arrive pas à se connecter** : votre ordinateur est-il allumé, et `radastra --http` lancé ? Puis `radastra --diagnostic --online`.
- **« radastra » n'est pas reconnu** dans PowerShell : fermez et rouvrez PowerShell après l'installation (le chemin du programme n'est lu qu'à l'ouverture).
- **`radastra --http` refuse de démarrer** : il lui faut `team_domain` et `audience`, tous deux remplis (étape 4).
- **Configuration introuvable** : si c'est Claude de bureau qui a créé votre configuration, elle se trouve dans `%LOCALAPPDATA%\Packages\Claude_…\LocalCache\Roaming\Radastra\config.toml`. Radastra l'y trouve tout seul.
- **« Trop de requêtes »** : augmentez `rate_limit` (une recherche depuis claude.ai coûte environ 5 requêtes).

Le fonctionnement détaillé (vérification du jeton, cas d'erreur) est décrit dans la [spécification](https://github.com/Stealtharrow90/radastra/blob/HEAD/docs/specification.md), sections 12 et 17.
