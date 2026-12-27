"""Exercise the app's key resolution without reading real credentials."""
from pathlib import Path
import runpy
from unittest.mock import Mock

import dotenv
import streamlit as st


def load_config(monkeypatch, secrets):
    monkeypatch.setattr(dotenv, "load_dotenv", lambda: None)
    monkeypatch.setattr(st, "secrets", secrets)
    return runpy.run_path(str(Path(__file__).parents[1] / "config.py"))


def test_environment_precedes_secrets(monkeypatch):
    monkeypatch.setenv("NEWS_API_KEY", "local-news")
    monkeypatch.setenv("FRED_API_KEY", "")
    values = load_config(monkeypatch, {"NEWS_API_KEY": "cloud-news", "FRED_API_KEY": "cloud-fred"})
    assert values["NEWS_API_KEY"] == "local-news"
    assert values["FRED_API_KEY"] == "cloud-fred"


def test_optional_secrets(monkeypatch):
    monkeypatch.delenv("NEWS_API_KEY", raising=False)
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    values = load_config(monkeypatch, {"NEWS_API_KEY": "cloud-news"})
    assert values["NEWS_API_KEY"] == "cloud-news"
    assert values["FRED_API_KEY"] == ""
    missing = Mock()
    missing.get.side_effect = FileNotFoundError
    values = load_config(monkeypatch, missing)
    assert values["NEWS_API_KEY"] == values["FRED_API_KEY"] == ""
