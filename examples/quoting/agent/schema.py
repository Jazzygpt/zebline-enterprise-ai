"""What the agent must read out of an enquiry."""
from typing import Literal, Optional

from pydantic import BaseModel, Field

from examples.quoting.tools import RoomType


class Room(BaseModel):
    room: RoomType
    length: Optional[float] = Field(None, description="As written by the customer. Leave empty if not stated.")
    width: Optional[float] = Field(None, description="As written by the customer. Leave empty if not stated.")
    area: Optional[float] = Field(None, description="Only if the customer states an area. Do not calculate it.")
    unit: Literal["m", "ft"] = "m"


class Requirements(BaseModel):
    service: Literal["air_conditioning", "other"] = Field(description="'other' for boilers, solar, water heating, repairs or anything else")
    property_type: Literal["home", "business", "unknown"] = "unknown"
    rooms: list[Room] = Field(default_factory=list, description="One entry per room the customer wants cooled or heated")
    postcode: Optional[str] = Field(None, description="Leave empty if not stated")
    concerns: list[Literal["listed_building", "conservation_area", "electrical_fault"]] = Field(default_factory=list)
