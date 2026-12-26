"""Capture de l'intégralité du bureau Kali (XFCE / X11) en PNG.

Stratégie :
  1. Forcer DISPLAY / XAUTHORITY (un process SSH n'en hérite pas).
  2. Vérifier que le serveur X est joignable (xdpyinfo) -> sinon erreur explicite.
  3. Capturer avec mss (pur Python) ; repli sur scrot / xfce4-screenshooter /
     maim / import (ImageMagick) s'ils sont présents.
  4. Ne JAMAIS fabriquer une fausse image en cas d'échec : on lève une erreur.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile

import config


class NoGraphicalSession(RuntimeError):
    """Levée quand aucune session graphique n'est joignable."""


def _apply_x_env() -> dict:
    env = dict(os.environ)
    env["DISPLAY"] = config.DISPLAY
    if config.XAUTHORITY:
        env["XAUTHORITY"] = config.XAUTHORITY
    # mss lit os.environ directement : on l'aligne aussi.
    os.environ["DISPLAY"] = config.DISPLAY
    if config.XAUTHORITY:
        os.environ["XAUTHORITY"] = config.XAUTHORITY
    return env


def detect() -> dict:
    """Renseigne l'état de la session graphique (diagnostic, sans capturer)."""
    tools = {t: bool(shutil.which(t)) for t in ("scrot", "xfce4-screenshooter", "maim", "import", "xdpyinfo")}
    try:
        import mss  # noqa: F401
        has_mss = True
    except Exception:
        has_mss = False
    return {
        "display": config.DISPLAY,
        "xauthority": config.XAUTHORITY,
        "xauthority_exists": bool(config.XAUTHORITY) and os.path.exists(config.XAUTHORITY),
        "session_type_env": os.getenv("XDG_SESSION_TYPE", "unknown"),
        "tools": tools,
        "python_mss": has_mss,
        "display_reachable": _display_reachable(),
    }


def _display_reachable() -> bool:
    env = _apply_x_env()
    if shutil.which("xdpyinfo"):
        try:
            return subprocess.run(["xdpyinfo"], env=env, capture_output=True, timeout=5).returncode == 0
        except Exception:
            return False
    # Pas de xdpyinfo : on suppose joignable si le fichier XAUTHORITY existe.
    return bool(config.XAUTHORITY) and os.path.exists(config.XAUTHORITY)


def _capture_with_mss() -> bytes | None:
    try:
        import mss
        import mss.tools
    except Exception:
        return None
    try:
        with mss.mss() as sct:
            monitor = sct.monitors[0]  # 0 = écran virtuel complet (tous les moniteurs)
            if monitor["width"] * monitor["height"] > config.MAX_PIXELS:
                raise NoGraphicalSession(
                    f"Résolution {monitor['width']}x{monitor['height']} au-delà de la limite "
                    f"({config.MAX_PIXELS} pixels). Ajuste MCP_MAX_PIXELS si c'est voulu."
                )
            raw = sct.grab(monitor)
            return mss.tools.to_png(raw.rgb, raw.size)
    except NoGraphicalSession:
        raise
    except Exception:
        return None


def _capture_with_tool() -> bytes | None:
    env = _apply_x_env()
    fd, tmp = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    try:
        candidates = [
            ["scrot", "--overwrite", tmp],
            ["xfce4-screenshooter", "-f", "-s", tmp],
            ["maim", tmp],
            ["import", "-window", "root", tmp],
        ]
        last_err = ""
        for cmd in candidates:
            if not shutil.which(cmd[0]):
                continue
            try:
                proc = subprocess.run(cmd, env=env, capture_output=True, timeout=20)
                if proc.returncode == 0 and os.path.exists(tmp) and os.path.getsize(tmp) > 0:
                    with open(tmp, "rb") as f:
                        return f.read()
                last_err = proc.stderr.decode(errors="replace").strip()
            except Exception as exc:  # noqa: BLE001
                last_err = str(exc)
        if last_err:
            raise NoGraphicalSession(f"Échec des outils de capture. Dernière erreur : {last_err}")
        return None
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def capture_png() -> bytes:
    """Capture le bureau entier et renvoie des octets PNG.
    Lève NoGraphicalSession si aucune session graphique n'est disponible."""
    if not _display_reachable():
        raise NoGraphicalSession(
            f"Aucune session graphique joignable (DISPLAY={config.DISPLAY}, "
            f"XAUTHORITY={config.XAUTHORITY}). Vérifie qu'une session XFCE est ouverte "
            f"et déverrouillée, et que DISPLAY/XAUTHORITY sont corrects."
        )

    png = _capture_with_mss()
    if png:
        return png

    png = _capture_with_tool()
    if png:
        return png

    raise NoGraphicalSession(
        "Capture impossible : ni mss ni les outils (scrot/xfce4-screenshooter/maim/import) "
        "n'ont fonctionné. Installe au moins l'un d'eux (voir README)."
    )
