"""Tests use the bundled manual-only configuration regardless of local overrides."""
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def safe_model_config(monkeypatch):
    path = Path(__file__).with_name("models.test.yaml")
    assert path.is_file(), "Bundled test model configuration missing"
    monkeypatch.setenv("PB_MODELS_CONFIG", str(path))
