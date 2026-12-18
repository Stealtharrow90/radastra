"""Format régional de la date et de l'heure, pour la fenêtre (E44, E45).

Le moteur de la fenêtre suit la langue de Windows, pas ses réglages régionaux :
c'est donc Python qui demande à Windows le format choisi par l'utilisateur et le
passe à la page sous forme de modèle (« {dd}.{MM}.{yyyy} »). Ailleurs que sous
Windows, ou si le format n'est pas purement numérique, la page retombe sur le
format de la langue de l'interface.
"""

import re
import sys

# Codes de GetLocaleInfoEx (winnls.h).
LOCALE_SSHORTDATE = 0x1F
LOCALE_SSHORTTIME = 0x79
LOCALE_S1159 = 0x28  # « AM »
LOCALE_S2359 = 0x29  # « PM »

# Morceaux compris par la page (dates.js). Les plus longs d'abord : « yyyy » avant « yy ».
TOKENS = ("yyyy", "yy", "MM", "M", "dd", "d", "HH", "H", "hh", "h", "mm", "ss", "tt")
_TOKEN = re.compile("|".join(TOKENS))


def to_template(pattern: str) -> str | None:
    """Modèle de la page tiré d'un format Windows (« dd.MM.yyyy » → « {dd}.{MM}.{yyyy} »).

    Le texte entre apostrophes est gardé tel quel. Renvoie None pour un format que
    la page ne sait pas écrire (nom du mois « MMM », du jour « ddd », ère « g ») :
    la page prend alors le format de la langue.
    """
    if not pattern:
        return None
    out: list[str] = []
    i = 0
    while i < len(pattern):
        char = pattern[i]
        if char == "'":
            end = pattern.find("'", i + 1)
            end = len(pattern) if end < 0 else end
            out.append(pattern[i + 1 : end].replace("{", "").replace("}", ""))
            i = end + 1
            continue
        if char in "Mdg" and pattern.startswith(char * 3, i) or char == "g":
            return None
        found = _TOKEN.match(pattern, i)
        if found:
            out.append("{" + found.group() + "}")
            i = found.end()
            continue
        if char.isalpha():  # lettre inconnue (« t » seul, « f »…) : on ne devine pas
            return None
        out.append(char if char not in "{}" else "")
        i += 1
    return "".join(out)


def _windows_info(code: int) -> str:
    import ctypes

    buffer = ctypes.create_unicode_buffer(100)
    if not ctypes.windll.kernel32.GetLocaleInfoEx(None, code, buffer, len(buffer)):
        return ""
    return buffer.value


def regional_formats() -> dict[str, str | None]:
    """Ce que la page reçoit dans `formats` : modèles de date et d'heure, mots AM et PM.

    Chaque valeur vaut None quand on ne la connaît pas (autre système, appel refusé).
    """
    if sys.platform != "win32":
        return {"date": None, "time": None, "am": None, "pm": None}
    try:
        return {
            "date": to_template(_windows_info(LOCALE_SSHORTDATE)),
            "time": to_template(_windows_info(LOCALE_SSHORTTIME)),
            "am": _windows_info(LOCALE_S1159) or None,
            "pm": _windows_info(LOCALE_S2359) or None,
        }
    except (OSError, AttributeError):
        return {"date": None, "time": None, "am": None, "pm": None}
