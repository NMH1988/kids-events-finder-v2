"""The public texts every page needs: the AI notice, the answer label, attributions, version."""

from pydantic import BaseModel, ConfigDict


class Attributions(BaseModel):
    """Short source labels of tool results; the full credits with licence links come later (6.3)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    openstreetmap: str
    ticketmaster: str
    weather: str
    geocoding: str
    transitous: str


class PublicMeta(BaseModel):
    """Public texts and the version; the web build prerenders them from packages/meta/meta.json."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    version: str
    ai_notice: str
    ai_badge: str
    ai_warning: str
    attributions: Attributions
