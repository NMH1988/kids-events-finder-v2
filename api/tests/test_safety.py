"""The root conftest's safety fixtures also guard the API tests (T6.1)."""

import os

import pytest
import requests

from src import config


def test_requests_are_blocked_in_api_tests():
    """A real HTTP request fails here too."""
    with pytest.raises(requests.ConnectionError):
        requests.get("https://example.test/")


def test_no_key_is_set_in_api_tests():
    """No key is in the environment and get_secret returns nothing."""
    assert "OPENROUTER_API_KEY" not in os.environ
    assert "TICKETMASTER_API_KEY" not in os.environ
    assert config.get_secret("OPENROUTER_API_KEY") is None


def test_memory_stays_in_a_temporary_folder(tmp_path):
    """Long-term memory never points at data/memory/ in a test."""
    assert config.MEMORY_FILE.is_relative_to(tmp_path)
    assert not config.MEMORY_FILE.is_relative_to(config.DATA_DIR)
