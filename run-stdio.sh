#!/usr/bin/env bash
# Lanceur STDIO pour le serveur MCP de capture du bureau Kali.
# À référencer tel quel dans la config de l'agent (claude mcp add / opencode mcp add).
# Il force l'environnement graphique et le dossier de preuves avant de lancer le serveur.
set -euo pipefail

# Répertoire de ce script (le projet est copié dans /opt/kali-screenshot-mcp par défaut).
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# --- Environnement graphique (indispensable quand lancé par SSH) ---
export MCP_DISPLAY="${MCP_DISPLAY:-:0}"
export MCP_XAUTHORITY="${MCP_XAUTHORITY:-$HOME/.Xauthority}"

# --- Dossier de preuves (dans l'arborescence d'audit) ---
export MCP_EVIDENCE_DIR="${MCP_EVIDENCE_DIR:-$HOME/audit/current/findings/caps}"

# --- Transport ---
export MCP_TRANSPORT=stdio

# Utilise le Python du venv s'il existe (le README installe les deps dedans),
# sinon le python3 du système.
PY="$HERE/venv/bin/python"
[ -x "$PY" ] || PY="$HERE/.venv/bin/python"
[ -x "$PY" ] || PY="$(command -v python3)"
exec "$PY" "$HERE/server.py"
