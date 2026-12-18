"""Fabrique src/radastra/ui/web/demo-data.js à partir du coffre d'exemple (section 23).

À relancer après chaque changement d'une note de src/radastra/example_vault/fr :
    uv run python scripts/build_demo.py
"""

from radastra.ui.app import WEB_DIR
from radastra.ui.demo import demo_script

if __name__ == "__main__":
    target = WEB_DIR / "demo-data.js"
    target.write_bytes(demo_script("fr").encode("utf-8"))
    print(f"Écrit : {target}")
