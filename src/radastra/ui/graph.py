"""Données de la galaxie : étoiles, liens, couleurs et textes (section 22).

Tout ce que la page reçoit passe par ici : jamais le texte d'une note (E4),
seulement de quoi dessiner et remplir la fiche au survol.
"""

from dataclasses import replace
from datetime import date

from radastra import version
from radastra.config import Config
from radastra.i18n import t
from radastra.index import get_index
from radastra.lint import stale_age
from radastra.notes import near, normalize
from radastra.ui.region import regional_formats

# Palette Okabe-Ito, lisible par les daltoniens (E6), éclaircie pour un fond
# sombre : bleu ciel, orange, vert, jaune, bleu, vermillon, rose, blanc.
PALETTE = ("#56B4E9", "#E69F00", "#2EC4A0", "#F0E442", "#5A9BEF", "#E8743B", "#E08DC0", "#EDEDED")
NO_DOMAIN = ""  # notes à la racine du coffre

# Textes de la page (E11), clés des fichiers locales.
TEXT_KEYS = (
    "inbox_hidden", "inbox_err_note_changed", "search_newer",
    "inbox_change", "inbox_change_old", "inbox_change_new", "inbox_change_summary", "inbox_change_text", "inbox_change_apply", "inbox_change_done", "inbox_err_stale", "inbox_err_note_missing",
    "search", "search_hint", "search_none",
    "connect", "connect_no_vault", "connect_temporary", "connect_missing", "connect_unreadable", "connect_off", "connect_broken", "connect_on", "connect_what", "connect_go", "connect_done", "connect_failed", "connect_code", "connect_other", "connect_other_hint", "connect_copy", "connect_copied", "connect_copy_failed",
    "title", "calm", "calm_off", "legend", "notes", "links", "updated", "author",
    "domain", "no_domain", "stale", "loading", "empty", "no_webgl", "help", "spacing", "settings", "sky_fixed", "flat", "speed",
    "theme", "theme_realistic", "theme_contrast", "theme_custom", "colors_reset",
    "comets", "twinkle", "legend_claude", "show_links", "read_marks", "comet_pace", "note_close", "note_missing", "note_truncated", "note_edit", "note_save", "note_cancel", "note_saving", "note_saved", "note_changed", "note_refused", "note_failed", "note_discard", "note_discard_yes", "note_discard_no", "date", "note_shortcut", "type", "shapes", "shapes_legend", "shapes_other", "type_project", "type_client", "type_equipment", "type_idea", "type_decision", "type_person", "type_preference", "type_hub", "type_reference", "legend_hide", "legend_show", "fresh", "old", "star_color", "intro", "logo_opening", "whats_new", "whats_new_hint", "brightness",
    "inbox", "inbox_empty", "inbox_unavailable", "inbox_keep", "inbox_refuse", "inbox_refuse_confirm", "inbox_domain", "inbox_domain_pick", "inbox_domain_new", "inbox_new_domain", "inbox_new_domain_yes", "inbox_cancel", "inbox_kept", "inbox_kept_nolog", "inbox_refused", "inbox_refresh", "inbox_err_missing", "inbox_err_invalid", "inbox_err_domain", "inbox_err_exists", "inbox_err_failed", "inbox_back",
    "inbox_hint", "inbox_too_big", "inbox_more",
    "inbox_edit", "inbox_edit_title", "inbox_edit_body", "inbox_edit_hint", "inbox_edit_cancel", "inbox_discard", "inbox_discard_yes", "inbox_discard_no", "inbox_sensitive", "inbox_sensitive_keep", "inbox_sensitive_yes", "inbox_sensitive_fix", "inbox_err_changed", "inbox_err_too_long",
    "inbox_paste", "inbox_paste_hint", "inbox_paste_label", "inbox_paste_add", "inbox_paste_added", "inbox_paste_skipped", "inbox_paste_sensitive", "inbox_paste_refused", "inbox_paste_block", "inbox_paste_block_titled", "inbox_paste_none", "inbox_paste_too_many", "inbox_paste_too_long", "inbox_paste_failed",
    "inbox_import", "inbox_import_step1", "inbox_import_step2", "inbox_import_step3", "inbox_import_plans", "inbox_import_cost", "inbox_import_label", "inbox_import_copy", "inbox_import_copied", "inbox_import_copy_failed", "inbox_import_paste",
    "inbox_rules", "inbox_rules_intro", "inbox_rules_ask", "inbox_rules_direct", "inbox_rules_no_git", "inbox_rules_step1", "inbox_rules_step2", "inbox_rules_step3", "inbox_rules_limit", "inbox_rules_label", "inbox_rules_copy", "inbox_rules_copied", "inbox_rules_copy_failed",
    "sensitive_password", "sensitive_api_key", "sensitive_recovery_phrase", "sensitive_amount", "sensitive_in_title", "sensitive_in_summary", "sensitive_in_tags", "sensitive_in_body",
    "time", "date_format", "time_format", "format_auto", "time_24", "time_12",
    "tour_welcome_title", "tour_welcome", "tour_domains_title", "tour_domains", "tour_age_title", "tour_age", "tour_links_title", "tour_links", "tour_read_title", "tour_read", "tour_vault_example_title", "tour_vault_example", "tour_vault_real_title", "tour_vault_real", "tour_next", "tour_prev", "tour_skip", "tour_done", "tour_step", "tour_open_folder", "tour_folder_failed", "tour_age_none_title", "tour_age_none", "tour_links_none", "tour_twinkle_none", "tour_twinkle_off", "tour_more", "tour_more_step", "tour_again", "tour_twinkle_title", "tour_twinkle", "tour_reads_title", "tour_reads", "tour_inbox_title", "tour_inbox", "tour_settings_title", "tour_settings",
    "vault_section", "vault_choose", "vault_change", "vault_empty", "vault_empty_yes", "vault_no_notes", "vault_no_notes_yes", "vault_cancel", "vault_ok", "vault_refused_root", "vault_refused_radastra", "vault_refused_missing", "vault_failed", "vault_changed", "example_banner", "example_reset", "example_reset_confirm", "example_back", "example_open", "example_switch_failed",
    "help_what", "help_domain", "help_age", "help_twinkle", "help_links", "help_type", "help_author", "help_tokens",
    "reads", "reads_hint", "reads_empty", "reads_off", "reads_total", "reads_tokens", "reads_desktop", "reads_remote",
)


def domain_colors(domains: list[str]) -> dict[str, str]:
    """Couleur de chaque domaine, dans l'ordre alphabétique : stable d'un lancement à l'autre (E6).

    Ordre sans accents (« Élevage » entre « cuisine » et « jardin »), puis forme
    exacte pour départager deux noms qui ne diffèrent que par un accent.
    """
    ordered = sorted(domains, key=lambda domain: (near(domain), normalize(domain), domain))
    return {domain: PALETTE[i % len(PALETTE)] for i, domain in enumerate(ordered)}


def graph_data(config: Config, today: date | None = None) -> dict:
    """Ce que `get_graph()` envoie à la page (E3 à E6, E11)."""
    config = replace(config, visible_domains=None)  # E1 : mode local, tous les domaines
    today = today or date.today()
    notes, links = get_index(config).graph()
    degree: dict[str, int] = {note["path"]: 0 for note in notes}
    for source, target, _ in links:
        degree[source] += 1
        degree[target] += 1
    system = normalize(config.system_folder)
    colors = domain_colors(sorted({note["folder"] for note in notes}))
    nodes = []
    for note in notes:
        updated = date.fromisoformat(note["updated"]) if note["updated"] else None
        is_system = normalize(note["path"].split("/")[0]) == system and "/" in note["path"]
        age = stale_age(note["type"], updated, is_system, today, config)
        nodes.append(
            {
                "id": note["path"],
                "title": note["title"],
                "domain": note["folder"],
                "summary": note["summary"],
                "type": note["type"],
                "updated": note["updated"],
                "author": note["author"],
                # Âge en jours depuis `updated` (None sans date) : le thème réaliste
                # colore l'étoile selon sa fraîcheur (E22).
                "age": (today - updated).days if updated else None,
                "links": degree[note["path"]],
                "stale": age is not None,
                "color": colors[note["folder"]],
            }
        )
    return {
        "nodes": nodes,
        "links": [{"source": s, "target": d, "relations": list(r)} for s, d, r in links],
        "domains": [{"id": d, "color": c} for d, c in colors.items()],
        "texts": {key: t(f"ui.{key}") for key in TEXT_KEYS},
        # Format régional de Windows (E44, E45) : la page en a besoin pour « Automatique ».
        "formats": regional_formats(),
        "version": version(),  # bas des Réglages (E57)
    }
