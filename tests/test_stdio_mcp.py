"""Test d'intégration STDIO : lance run-stdio.sh et parle le protocole MCP.

Il vérifie que le serveur démarre, expose les 4 outils, et que
`take_desktop_screenshot` répond correctement :
  - avec un écran (réel ou Xvfb) -> renvoie une image ;
  - sans écran                   -> renvoie une erreur EXPLICITE (pas de fausse image).

À lancer avec le Python du venv (où `mcp` est installé) :

    # avec un écran virtuel :
    xvfb-run -a sh -c 'MCP_XAUTHORITY=$XAUTHORITY venv/bin/python tests/test_stdio_mcp.py'
    # ou sur le bureau réel (DISPLAY défini) :
    MCP_DISPLAY=:0 venv/bin/python tests/test_stdio_mcp.py

Code de sortie 0 = OK.
"""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

PROJECT = Path(__file__).resolve().parent.parent
RUN_STDIO = PROJECT / "run-stdio.sh"
EXPECTED_TOOLS = {
    "take_desktop_screenshot",
    "list_evidence",
    "get_evidence",
    "get_system_information",
}


async def _run() -> int:
    tmp = tempfile.mkdtemp(prefix="mcp-evidence-")
    env = dict(os.environ)
    env["MCP_EVIDENCE_DIR"] = tmp
    env.setdefault("MCP_DISPLAY", os.environ.get("DISPLAY", ":0"))

    params = StdioServerParameters(command="bash", args=[str(RUN_STDIO)], env=env)

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = {t.name for t in (await session.list_tools()).tools}
            print("Outils exposés :", sorted(tools))
            missing = EXPECTED_TOOLS - tools
            if missing:
                print(f"ÉCHEC : outils manquants : {missing}")
                return 1

            result = await session.call_tool("take_desktop_screenshot", {"description": "integration test"})
            kinds = [getattr(c, "type", "?") for c in (result.content or [])]
            print("isError =", result.isError, "| contenus =", kinds)

            if result.isError:
                text = " ".join(getattr(c, "text", "") for c in (result.content or []))
                if "graphique" in text.lower() or "session" in text.lower():
                    print("OK : pas d'écran -> erreur explicite renvoyée (comportement attendu).")
                    return 0
                print(f"ÉCHEC : erreur inattendue : {text}")
                return 1

            if "image" in kinds:
                print("OK : écran présent -> image capturée et renvoyée via MCP.")
                # vérifie qu'une preuve a bien été écrite
                shots = list(Path(tmp, "screenshots").glob("evidence_*.png"))
                print("Preuves écrites :", [p.name for p in shots])
                return 0 if shots else 1

            print("ÉCHEC : ni image ni erreur explicite.")
            return 1


def main() -> int:
    if not RUN_STDIO.exists():
        print(f"ÉCHEC : {RUN_STDIO} introuvable")
        return 1
    try:
        return asyncio.run(_run())
    except Exception as exc:  # noqa: BLE001
        print(f"ÉCHEC : exception pendant le dialogue MCP : {exc!r}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
