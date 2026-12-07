"""Tests for the frozen profile schema (phase 4) and the service files (phase 5)."""

import json
from pathlib import Path

from src.uc2_extractor import export_schema as ES
from src.uc2_extractor.extract import extract_profile

ROOT = Path(__file__).resolve().parents[1]


def test_schema_file_matches_the_model():
    # if this fails, the profile changed: give it a new version and a new file, do not edit 1.0
    assert ES.SCHEMA_FILE.read_text(encoding="utf-8") == ES.text()


def test_a_profile_fits_the_frozen_schema():
    schema = json.loads(ES.SCHEMA_FILE.read_text(encoding="utf-8"))
    profile = extract_profile("My wife and I want 10 nights in Kerala in March 2027, budget USD 9,000.")
    data = profile.model_dump(mode="json")
    assert set(data) <= set(schema["properties"])
    assert schema["additionalProperties"] is False
    assert all(k in data for k in schema.get("required", []))


def test_dockerfile_copies_only_code_and_never_data_or_models():
    docker = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    copies = [line.split()[1] for line in docker.splitlines() if line.startswith("COPY")]
    assert copies == ["requirements-api.txt", "src/", "app/"]
    ignore = (ROOT / ".dockerignore").read_text(encoding="utf-8").split()
    assert ignore[ignore.index("*") if "*" in ignore else 0] == "*"
    assert "USER apiuser" in docker and '"--host", "0.0.0.0"' in docker


def test_api_requirements_use_the_installed_versions():
    pins = lambda f: dict(l.strip().split("==") for l in (ROOT / f).read_text(encoding="utf-8-sig").splitlines()  # noqa: E731
                          if "==" in l and not l.startswith("#"))
    lock, api = pins("requirements-lock.txt"), pins("requirements-api.txt")
    assert api and all(lock[k] == v for k, v in api.items())
    assert "pyarrow" in api                    # the saved rate models cannot be loaded without it


def test_api_listens_on_this_computer_by_default():
    src = (ROOT / "app" / "uc2_api.py").read_text(encoding="utf-8")
    assert 'parser.add_argument("--host", default="127.0.0.1"' in src
