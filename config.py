"""Configuration du serveur MCP de capture du bureau Kali.

Toutes les valeurs viennent de variables d'environnement, chargées
optionnellement depuis un fichier .env (voir .env.example).
"""
from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    # python-dotenv optionnel : si absent, on lit l'environnement tel quel.
    pass


def _path(value: str) -> Path:
    return Path(os.path.expanduser(os.path.expandvars(value)))


# --- Stockage des preuves ---------------------------------------------------
# Par défaut /opt/kali-mcp-evidence, mais on recommande de le pointer vers
# l'arborescence d'audit pour que le Rédacteur trouve les images et qu'elles
# soient archivées avec current/ (voir .env.example et le README).
EVIDENCE_DIR: Path = _path(os.getenv("MCP_EVIDENCE_DIR", "/opt/kali-mcp-evidence"))
SCREENSHOTS_DIR: Path = EVIDENCE_DIR / "screenshots"
METADATA_DIR: Path = EVIDENCE_DIR / "metadata"
MANIFEST_PATH: Path = EVIDENCE_DIR / "manifest.json"

# --- Session graphique ------------------------------------------------------
# Un process lancé par SSH n'hérite pas du DISPLAY du bureau : on le force ici.
DISPLAY: str = os.getenv("MCP_DISPLAY", os.getenv("DISPLAY", ":0"))
XAUTHORITY: str = os.getenv(
    "MCP_XAUTHORITY",
    os.getenv("XAUTHORITY", os.path.expanduser("~/.Xauthority")),
)

# --- Transport --------------------------------------------------------------
TRANSPORT: str = os.getenv("MCP_TRANSPORT", "stdio").strip().lower()  # stdio | http
HOST: str = os.getenv("MCP_HOST", "127.0.0.1")
PORT: int = int(os.getenv("MCP_PORT", "8976"))
AUTH_TOKEN: str = os.getenv("MCP_AUTH_TOKEN", "").strip()

SERVER_NAME: str = os.getenv("MCP_SERVER_NAME", "kali-screenshot-mcp")

# Limite de sécurité : au-delà, la capture est refusée (évite une image géante).
MAX_PIXELS: int = int(os.getenv("MCP_MAX_PIXELS", str(4096 * 4096)))
