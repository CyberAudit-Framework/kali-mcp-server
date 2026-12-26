"""Tests unitaires du magasin de preuves — ne nécessitent AUCUN écran.
À lancer sur n'importe quelle machine :  pytest -q
(Les vrais tests de capture sont dans test_capture_manual.py, à lancer sur Kali.)
"""
import hashlib
import json
import sys
from pathlib import Path

import pytest

# Rendre les modules du projet importables (dossier parent).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
import evidence  # noqa: E402

# Un PNG 1x1 valide (transparent).
_PNG_1x1 = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
    "890000000d49444154789c6360000002000154a24f9b0000000049454e44ae426082"
)


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "EVIDENCE_DIR", tmp_path)
    monkeypatch.setattr(config, "SCREENSHOTS_DIR", tmp_path / "screenshots")
    monkeypatch.setattr(config, "METADATA_DIR", tmp_path / "metadata")
    monkeypatch.setattr(config, "MANIFEST_PATH", tmp_path / "manifest.json")
    evidence.ensure_dirs()
    return tmp_path


def test_sha256_matches_file(store):
    meta = evidence.save_evidence(_PNG_1x1, description="test")
    path = Path(meta["path"])
    assert path.exists()
    assert meta["sha256"] == hashlib.sha256(_PNG_1x1).hexdigest()
    # le hash enregistré correspond bien au fichier sur disque
    assert meta["sha256"] == evidence.sha256_file(path)


def test_ids_increment_and_metadata_written(store):
    a = evidence.save_evidence(_PNG_1x1, description="A")
    b = evidence.save_evidence(_PNG_1x1, description="B")
    assert a["evidence_id"] == "001"
    assert b["evidence_id"] == "002"
    meta_file = config.METADATA_DIR / "evidence_002.json"
    assert json.loads(meta_file.read_text())["description"] == "B"


def test_manifest_lists_all(store):
    evidence.save_evidence(_PNG_1x1)
    evidence.save_evidence(_PNG_1x1)
    listed = evidence.list_evidence()
    assert [e["evidence_id"] for e in listed] == ["001", "002"]


def test_get_evidence_path_roundtrip(store):
    meta = evidence.save_evidence(_PNG_1x1)
    path = evidence.get_evidence_path(meta["evidence_id"])
    assert path.read_bytes() == _PNG_1x1


@pytest.mark.parametrize("bad", ["../../etc/passwd", "001; rm -rf /", "../001", "abc", "", "0"])
def test_invalid_ids_rejected(store, bad):
    with pytest.raises((ValueError, FileNotFoundError)):
        evidence.get_evidence_path(bad)


def test_missing_id_raises(store):
    with pytest.raises(FileNotFoundError):
        evidence.get_evidence_path("999")


def test_system_information_keys(store):
    info = evidence.system_information()
    for key in ("hostname", "system_time_utc", "system_time_local", "ntp_synchronized"):
        assert key in info
