from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field
from app.auth.dependencies import ReadIdentity, get_read_identity, planning
from app.domain.errors import DomainError

router = APIRouter(tags=["Location selection"])


@router.get(
    "/locations/tiles/{z}/{x}/{y}.png",
    response_class=Response,
    responses={200: {"content": {"image/png": {}}}},
)
def tile(z: int, x: int, y: int, request: Request, p: ReadIdentity = Depends(get_read_identity)):
    content = request.app.state.map_tiles.image(request.app.state.settings, z, x, y)
    return Response(content, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


class LocationResult(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    label: str
    district: str


def geocoder(request):
    return request.app.state.geocoder


@router.get("/locations/search", response_model=list[LocationResult])
def search(
    request: Request,
    q: str = Query(min_length=3, max_length=250),
    p: ReadIdentity = Depends(get_read_identity),
):
    planning(p)
    if len(q.strip()) < 3:
        raise DomainError(422, "VALIDATION_ERROR", "En az 3 karakterlik adres yazın.")
    return geocoder(request).lookup(
        request.app.state.settings,
        p.org_id,
        p.user_id,
        "search",
        {"text": q.strip(), "limit": 5, "filter": "countrycode:tr"},
    )


@router.get("/locations/reverse", response_model=list[LocationResult])
def reverse(
    request: Request,
    lat: float = Query(ge=-90, le=90),
    lng: float = Query(ge=-180, le=180),
    p: ReadIdentity = Depends(get_read_identity),
):
    planning(p)
    return geocoder(request).lookup(
        request.app.state.settings, p.org_id, p.user_id, "reverse", {"lat": lat, "lon": lng, "limit": 1}
    )
