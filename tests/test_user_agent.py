"""The User-Agents name the v2 repository as contact and the package version (T6.1)."""

from src import config


def test_user_agent_names_the_v2_repository_and_the_version():
    """Overpass, Open-Meteo, Ticketmaster and the link check get the v2 contact and version."""
    assert config.HTTP_USER_AGENT == (
        "kids-events-finder/0.2.0 (+https://github.com/NMH1988/kids-events-finder-v2)"
    )
    assert config.APP_VERSION in config.HTTP_USER_AGENT


def test_transitous_gets_the_same_user_agent():
    """Transitous's usage policy asks for the app name, version and a contact."""
    assert config.TRANSITOUS_USER_AGENT == config.HTTP_USER_AGENT
