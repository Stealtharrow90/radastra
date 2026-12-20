"""Radastra : mémoire persistante pour assistants IA."""

import argparse
import sys


def version() -> str:
    """Numéro de version du paquet installé (I11) ; « ? » si ses métadonnées manquent."""
    from importlib.metadata import PackageNotFoundError, version as package_version

    try:
        return package_version("radastra")
    except PackageNotFoundError:
        return "?"


def _text_output() -> None:
    """Commandes texte (I12) : un caractère que la sortie ne sait pas écrire devient « ? ».

    Sortie redirigée vers un fichier ou un autre programme : Windows prend souvent
    l'ancien jeu de caractères (cp1252), sans « ≈ » ; sans ce garde-fou, le rapport
    s'arrêtait sur une trace d'erreur Python.
    """
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(errors="replace")


def main() -> None:
    """Point d'entrée de la commande `radastra`.

    Sans option : serveur MCP sur stdio (Claude Code, Claude de bureau).
    Avec --usage : affiche la mesure des tokens servis, puis s'arrête (section 18).
    Avec --lint : contrôle le coffre, en lecture seule, puis s'arrête (section 19).
    Avec --ui : ouvre la fenêtre « galaxie », en lecture seule (section 22).
    Avec --diagnostic : vérifie l'installation, puis s'arrête (section 20) ; avec
    --online en plus, vérifie aussi l'adresse publique.
    Avec --http : serveur MCP en HTTP sur l'adresse locale de la configuration,
    pour l'accès à distance via un tunnel et Cloudflare Access (spécification,
    sections 10 à 12).

    En mode stdio, stdout sert au protocole MCP : toute erreur s'écrit sur
    stderr, sinon l'application Claude recevrait du texte qu'elle ne comprend pas.
    """
    from radastra.config import ConfigError, ConfigMissing, expected_config_path, load_config
    from radastra.i18n import set_language, t

    parser = argparse.ArgumentParser(prog="radastra")
    parser.add_argument("--http", action="store_true", help="streamable HTTP instead of stdio")
    parser.add_argument("--usage", action="store_true", help="show estimated tokens served, then exit")
    parser.add_argument("--lint", action="store_true", help="check the vault (read-only), then exit")
    parser.add_argument("--diagnostic", action="store_true", help="check the installation, then exit")
    parser.add_argument("--online", action="store_true", help="with --diagnostic: also check the public address")
    parser.add_argument("--ui", action="store_true", help="open the galaxy window (read-only)")
    parser.add_argument("--version", action="version", version=f"radastra {version()}")
    args = parser.parse_args()
    if args.diagnostic or args.usage or args.lint:
        _text_output()

    if args.diagnostic:
        # Avant load_config : une configuration absente est un résultat du diagnostic (I2).
        from radastra.doctor import diagnose, report as diagnostic_report

        try:
            set_language(load_config().language)
        except ConfigError:
            pass
        text, code = diagnostic_report(diagnose(online=args.online))
        print(text, end="")
        sys.exit(code)

    if args.ui:
        # K9 : sans configuration, la fenêtre s'ouvre quand même, sur le coffre d'exemple.
        from radastra.ui.app import run_ui

        try:
            config = load_config()
        except ConfigMissing:
            sys.exit(run_ui(None, expected_config_path().parent))
        except ConfigError as error:
            print(error, file=sys.stderr)
            sys.exit(1)
        set_language(config.language)
        sys.exit(run_ui(config))

    try:
        config = load_config()
        set_language(config.language)
        if args.usage:
            from radastra.usage import report

            print(report(config))
        elif args.lint:
            from radastra.lint import report as lint_report

            print(lint_report(config), end="")
        elif args.http:
            from radastra.remote import run_http

            if not config.remote_domains:
                print(t("remote.no_domains"), file=sys.stderr)
            run_http(config)
        else:
            from radastra.server import build_server

            build_server(config).run()
    except ConfigError as error:
        print(error, file=sys.stderr)
        sys.exit(1)
