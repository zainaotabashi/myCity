
from datetime import date, time
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class EventBase(BaseModel):
    name: str
    place_id: Optional[int] = Field(default=None, alias="placeID")
    description: Optional[str] = None
    event_date: Optional[date] = Field(default=None, alias="eventDate")
    end_date: Optional[date] = Field(default=None, alias="endDate")
    start_time: Optional[time] = Field(default=None, alias="startTime")
    end_time: Optional[time] = Field(default=None, alias="endTime")
    source_name: Optional[str] = Field(default=None, alias="sourceName")
    source_url: Optional[str] = Field(default=None, alias="sourceURL")
    category: Optional[str] = None
    address: Optional[str] = None
    image_url: Optional[str] = Field(default=None, alias="imageURL")
    is_holiday: bool = Field(default=False, alias="isHoliday")
    holiday_name: Optional[str] = Field(default=None, alias="holidayName")

    model_config = ConfigDict(populate_by_name=True)


class EventCreate(EventBase):
    pass


class EventResponse(EventBase):
    event_id: int = Field(alias="eventID")



