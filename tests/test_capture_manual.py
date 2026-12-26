"""Test MANUEL de capture réelle — À LANCER SUR LE BUREAU KALI (session X11 ouverte).

Il effectue une VRAIE capture d'écran : il échoue (volontairement) s'il n'y a pas
de session graphique. Ne jamais considérer ce test comme « réussi » sans l'avoir
exécuté sur Kali avec le bureau ouvert.

Usage, depuis un terminal ouvert SUR le bureau Kali :
    python3 tests/test_capture_manual.py
ou via SSH avec l'environnement graphique forcé :
    ssh kali "MCP_DISPLAY=:0 MCP_XAUTHORITY=/home/kali/.Xauthority \\
        python3 /opt/kali-screenshot-mcp/tests/test_capture_manual.py"
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import screenshot  # noqa: E402
import evidence  # noqa: E402


def main() -> int:
    print("== Diagnostic session graphique ==")
    print(json.dumps(screenshot.detect(), indent=2, ensure_ascii=False))

    print("\n== Capture ==")
    try:
        png = screenshot.capture_png()
    except screenshot.NoGraphicalSession as exc:
        print(f"ÉCHEC (attendu si pas de bureau ouvert) : {exc}")
        return 1
    print(f"OK — {len(png)} octets PNG")

    meta = evidence.save_evidence(png, description="test_capture_manual")
    print("\n== Preuve enregistrée ==")
    print(json.dumps(meta, indent=2, ensure_ascii=False))

    # Vérif intégrité : le hash enregistré correspond au fichier écrit.
    recomputed = evidence.sha256_file(Path(meta["path"]))
    assert recomputed == meta["sha256"], "Le SHA-256 ne correspond pas au fichier !"
    print("\nSHA-256 vérifié : le hash correspond au fichier sur disque.")
    print(f"Image : {meta['path']}")
    print("Ouvre-la pour confirmer que le panneau XFCE et l'horloge sont visibles.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
