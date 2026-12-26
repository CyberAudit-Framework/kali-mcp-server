"""Serveur MCP — capture du bureau Kali comme preuve d'audit.

Outils exposés à l'agent IA :
  - take_desktop_screenshot : capture le bureau complet (horloge visible)
  - list_evidence           : liste les preuves déjà capturées
  - get_evidence            : renvoie l'image PNG d'une preuve par son id
  - get_system_information  : infos système Kali (heure, fuseau, NTP…)

Transports :
  - stdio (défaut)     : lancé via SSH ou en local (aucun port / token)
  - http (streamable)  : protégé par bearer token, à n'exposer que sur LAN/VPN

Sécurité : aucun shell arbitraire, aucun accès fichier arbitraire. La lecture
de preuves est restreinte au dossier de preuves, les id sont validés, les
chemins vérifiés contre la traversée de répertoire.
"""
from __future__ import annotations

import json
import sys

from mcp.server.fastmcp import FastMCP, Image

import config
import evidence
import screenshot

mcp = FastMCP(config.SERVER_NAME, host=config.HOST, port=config.PORT)


# structured_output=False : la valeur de retour est une liste de contenus MCP
# (image + texte), pas un objet JSON structuré. Si ta version du SDK MCP ne
# connaît pas ce paramètre, retire-le (voir README > Dépannage).
@mcp.tool(structured_output=False)
def take_desktop_screenshot(description: str = "") -> list:
    """Capture l'intégralité du bureau Kali (XFCE/X11), horloge et panneau compris.
    Enregistre un PNG immuable + métadonnées (SHA-256) et renvoie l'image ainsi
    que evidence_id, chemin, heure de capture et hash.

    description : pourquoi cette capture (ex. 'nmap -sV terminé sur 192.0.2.10').
    """
    png = screenshot.capture_png()
    meta = evidence.save_evidence(png, description=description)
    summary = {
        "evidence_id": meta["evidence_id"],
        "path": meta["path"],
        "timestamp_local": meta["timestamp_local"],
        "timestamp_utc": meta["timestamp_utc"],
        "sha256": meta["sha256"],
        "ntp_synchronized": meta["ntp_synchronized"],
        "integrity_note": meta["integrity_note"],
    }
    # Image pour les clients à vision ; le JSON reste exploitable par un modèle
    # sans vision (il utilise le chemin + le hash, pas l'image).
    return [Image(data=png, format="png"), json.dumps(summary, ensure_ascii=False, indent=2)]


@mcp.tool()
def list_evidence() -> str:
    """Liste les preuves capturées : evidence_id, fichier, horodatage, description, sha256."""
    return json.dumps(evidence.list_evidence(), ensure_ascii=False, indent=2)


@mcp.tool()
def get_evidence(evidence_id: str) -> Image:
    """Renvoie l'image PNG d'une preuve existante, par son evidence_id (ex. '001')."""
    path = evidence.get_evidence_path(evidence_id)
    return Image(path=str(path))


@mcp.tool()
def get_system_information() -> str:
    """Infos système Kali : hostname, distribution, bureau, type de session,
    heure système (UTC + locale), fuseau, et état de synchronisation NTP."""
    return json.dumps(evidence.system_information(), ensure_ascii=False, indent=2)


def _run_http() -> None:
    import uvicorn
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.responses import JSONResponse

    token = config.AUTH_TOKEN

    # La spec interdit d'exposer le serveur sans authentification : on refuse de
    # démarrer en HTTP si aucun token n'est défini (plutôt qu'un simple avertissement).
    if not token:
        print(
            "ERREUR : MCP_AUTH_TOKEN vide — refus de démarrer en HTTP sans authentification.\n"
            "Définis un token :  export MCP_AUTH_TOKEN=\"$(openssl rand -hex 32)\"",
            file=sys.stderr,
        )
        raise SystemExit(2)

    class BearerAuth(BaseHTTPMiddleware):
        async def dispatch(self, request, call_next):
            if request.headers.get("authorization", "") != f"Bearer {token}":
                return JSONResponse({"error": "unauthorized"}, status_code=401)
            return await call_next(request)

    app = mcp.streamable_http_app()
    app.add_middleware(BearerAuth)
    uvicorn.run(app, host=config.HOST, port=config.PORT)


def main() -> None:
    evidence.ensure_dirs()
    if config.TRANSPORT == "http":
        _run_http()
    else:
        mcp.run()  # stdio (défaut)


if __name__ == "__main__":
    main()
