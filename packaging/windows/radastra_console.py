"""Lanceur de la commande `radastra.exe` pour l'application Windows.

Programme console : c'est lui que Claude de bureau et Claude Code lancent
pour le serveur MCP (stdio), et lui qu'on tape dans un terminal
(`radastra --diagnostic`, `radastra --ui`…).
"""

from radastra import main

if __name__ == "__main__":
    main()
