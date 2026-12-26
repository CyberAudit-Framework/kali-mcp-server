"""Gestion des preuves : PNG immuable + métadonnées JSON + manifeste.

Règles (chaîne de preuve) :
  - La capture originale n'est JAMAIS modifiée après écriture (fichier en 0444).
  - Aucune date/horloge n'est ajoutée artificiellement à l'image.
  - L'heure système est enregistrée à part, dans les métadonnées.
  - Le SHA-256 prouve l'intégrité du fichier APRÈS capture, pas l'heure réelle
    de capture ; l'horloge visible dans l'image fait foi (si NTP synchronisé).
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import platform
import re
import socket
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import config

# Un evidence_id est purement numérique (évite toute traversée de chemin).
_ID_RE = re.compile(r"^\d{3,}$")

_INTEGRITY_NOTE = (
    "Le SHA-256 établit l'integrite du fichier APRES capture, pas une preuve "
    "independante de l'heure de capture. L'horloge visible sur l'image fait foi, "
    "sous reserve que l'horloge systeme soit synchronisee (NTP)."
)


def _now() -> tuple[datetime, datetime]:
    return datetime.now(timezone.utc), datetime.now().astimezone()


def ensure_dirs() -> None:
    config.SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    config.METADATA_DIR.mkdir(parents=True, exist_ok=True)
    if not config.MANIFEST_PATH.exists():
        config.MANIFEST_PATH.write_text(json.dumps({"evidence": []}, indent=2))


def _load_manifest() -> dict:
    ensure_dirs()
    try:
        return json.loads(config.MANIFEST_PATH.read_text())
    except Exception:
        return {"evidence": []}


def _save_manifest(manifest: dict) -> None:
    config.MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))


@contextlib.contextmanager
def _lock():
    """Verrou INTER-PROCESSUS (flock).

    Plusieurs clients MCP (Claude Code + OpenCode sur plusieurs PC) lancent
    chacun leur propre process server.py sur Kali via SSH : ils écrivent tous
    dans le même dossier de preuves. Le verrou garantit une numérotation unique
    et un manifest.json non corrompu, même en capture simultanée.
    """
    ensure_dirs()
    handle = open(config.EVIDENCE_DIR / ".evidence.lock", "a+")
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            handle.close()


def validate_id(evidence_id: str) -> str:
    evidence_id = str(evidence_id).strip()
    if not _ID_RE.match(evidence_id):
        raise ValueError(f"evidence_id invalide : {evidence_id!r} (attendu : chiffres uniquement)")
    return evidence_id


def next_evidence_id() -> str:
    manifest = _load_manifest()
    n = len(manifest.get("evidence", [])) + 1
    while (config.SCREENSHOTS_DIR / f"evidence_{n:03d}.png").exists():
        n += 1
    return f"{n:03d}"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _run(args: list[str]) -> str:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:
        return ""


def ntp_synchronized() -> str:
    """Retourne 'yes' / 'no' / 'unknown'. Important : le signaler clairement
    car une horloge non synchronisée rend l'heure visible non fiable."""
    value = _run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"]).lower()
    if value in ("yes", "true", "1"):
        return "yes"
    if value in ("no", "false", "0"):
        return "no"
    return "unknown"


def save_evidence(png_bytes: bytes, description: str = "") -> dict:
    """Écrit la capture (immuable) + ses métadonnées, met à jour le manifeste,
    et renvoie le dict de métadonnées (avec la clé 'path' en plus)."""
    ensure_dirs()
    utc, local = _now()
    ntp = ntp_synchronized()  # subprocess hors du verrou pour limiter sa durée
    with _lock():
        evidence_id = next_evidence_id()
        filename = f"evidence_{evidence_id}.png"
        png_path = config.SCREENSHOTS_DIR / filename

        with open(png_path, "wb") as f:
            f.write(png_bytes)
        try:
            os.chmod(png_path, 0o444)  # lecture seule : décourage toute modification
        except OSError:
            pass

        digest = sha256_file(png_path)
        meta = {
            "evidence_id": evidence_id,
            "filename": filename,
            "timestamp_utc": utc.isoformat(),
            "timestamp_local": local.isoformat(),
            "hostname": socket.gethostname(),
            "description": description or "",
            "sha256": digest,
            "ntp_synchronized": ntp,
            "integrity_note": _INTEGRITY_NOTE,
        }
        (config.METADATA_DIR / f"evidence_{evidence_id}.json").write_text(
            json.dumps(meta, indent=2, ensure_ascii=False)
        )

        manifest = _load_manifest()
        manifest.setdefault("evidence", []).append(
            {k: meta[k] for k in ("evidence_id", "filename", "timestamp_utc", "description", "sha256")}
        )
        _save_manifest(manifest)

    meta["path"] = str(png_path)
    return meta


def list_evidence() -> list[dict]:
    return _load_manifest().get("evidence", [])


def _safe_path(base: Path, name: str) -> Path:
    """Résout name sous base et refuse toute sortie de base (anti path-traversal)."""
    base = base.resolve()
    path = (base / name).resolve()
    if base != path.parent:
        raise ValueError("Chemin hors du dossier de preuves (path traversal refusé)")
    return path


def get_evidence_path(evidence_id: str) -> Path:
    evidence_id = validate_id(evidence_id)
    path = _safe_path(config.SCREENSHOTS_DIR, f"evidence_{evidence_id}.png")
    if not path.exists():
        raise FileNotFoundError(f"Aucune preuve avec l'id {evidence_id}")
    return path


def get_metadata(evidence_id: str) -> dict:
    evidence_id = validate_id(evidence_id)
    path = _safe_path(config.METADATA_DIR, f"evidence_{evidence_id}.json")
    if not path.exists():
        raise FileNotFoundError(f"Aucune métadonnée pour l'id {evidence_id}")
    return json.loads(path.read_text())


def system_information() -> dict:
    utc, local = _now()
    distro = _run(["lsb_release", "-ds"]) or platform.platform()
    timezone_name = _run(["timedatectl", "show", "-p", "Timezone", "--value"])
    return {
        "hostname": socket.gethostname(),
        "distribution": distro,
        "kernel": platform.release(),
        "desktop_environment": os.getenv("XDG_CURRENT_DESKTOP", "unknown"),
        "session_type": os.getenv("XDG_SESSION_TYPE", "unknown"),
        "display": config.DISPLAY,
        "system_time_utc": utc.isoformat(),
        "system_time_local": local.isoformat(),
        "timezone": timezone_name or "unknown",
        "ntp_synchronized": ntp_synchronized(),
        "note": (
            "session_type/desktop_environment lus dans l'environnement du process ; "
            "lancé par SSH ils peuvent différer du bureau réel."
        ),
    }
