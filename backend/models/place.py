from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class PlaceBase(BaseModel):
    google_place_id: Optional[str] = Field(
        default=None, alias="googlePlaceID"
    )
    name: str
    description: Optional[str] = None
    address: Optional[str] = None
    latitude: Optional[Decimal] = None
    longitude: Optional[Decimal] = None
    category: Optional[str] = None
    photo_name: Optional[str] = Field(default=None, alias="photoName")

    model_config = ConfigDict(populate_by_name=True)


class PlaceCreate(PlaceBase):
    pass


class PlaceResponse(PlaceBase):
    place_id: int = Field(alias="placeID")