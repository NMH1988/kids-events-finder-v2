"""Builds the public texts from the constants the Streamlit app also uses (one source)."""

from api.app.schemas.meta import Attributions, PublicMeta
from src import config
from src.tools import external


def public_meta() -> PublicMeta:
    """Return the AI notice, the answer badge and warning, the attributions and the version."""
    return PublicMeta(
        version=config.APP_VERSION,
        ai_notice=config.AI_NOTICE,
        ai_badge=config.AI_BADGE,
        ai_warning=config.AI_WARNING,
        attributions=Attributions(
            openstreetmap=external.ATTRIBUTION_OSM,
            ticketmaster=external.ATTRIBUTION_TICKETMASTER,
            weather=external.ATTRIBUTION_WEATHER,
            geocoding=external.ATTRIBUTION_GEOCODING,
            transitous=external.ATTRIBUTION_TRANSITOUS,
        ),
    )
