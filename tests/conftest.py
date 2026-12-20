"""Tests run offline and never touch the user's real cache."""
import pytest
import requests

from f1_analysis import config


@pytest.fixture(autouse=True)
def offline_and_isolated_cache(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "cache")

    def refuse_network(*args, **kwargs):
        raise requests.ConnectionError("network disabled in tests")

    monkeypatch.setattr(requests.Session, "get", refuse_network)
