"""GET /api/v1/meta: the public texts, for the web app and any later client."""

from fastapi import APIRouter, Depends

from api.app.schemas.meta import PublicMeta
from api.app.security.requests import no_query_parameters
from api.app.services.meta import public_meta

router = APIRouter(tags=["meta"])


@router.get(
    "/meta",
    response_model=PublicMeta,
    operation_id="getMeta",
    dependencies=[Depends(no_query_parameters)],
)
def get_meta() -> PublicMeta:
    """Return the AI notice, the answer label, the attributions and the version."""
    return public_meta()
