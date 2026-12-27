"""MCP tools for the quoting agent. Also usable from Claude Desktop or any other MCP client.

No tool accepts a price, cost or discount, so no caller can change what a job costs.
"""
from typing import Literal

from mcp.server import MCPServer
from pydantic import BaseModel, Field

from examples.quoting.pricing import quote
from examples.quoting.pricing.engine import PricingError

RoomType = Literal["bedroom", "living_room", "kitchen", "office", "loft", "conservatory", "other"]


class RoomInput(BaseModel):
    room: RoomType
    area_m2: float = Field(gt=0, le=500, description="Floor area in square metres")


server = MCPServer("zebline-quoting", instructions="Sizes and prices air conditioning for homes. Quotes are drafts until a person approves them.")


@server.tool()
def find_system(room: RoomType, area_m2: float) -> dict:
    """Find the smallest listed air conditioning system that covers a room. Indicative only: an engineer confirms the size."""
    try:
        system = quote.find_system(room, area_m2)
    except PricingError as error:
        return {"ok": False, "reason": str(error)}
    return {"ok": True, "system": system["code"], "kw": system["kw"], "needed_kw": system["needed_kw"]}


@server.tool()
def price_quote(rooms: list[RoomInput]) -> dict:
    """Price a home installation, one separate system per room. Returns a draft quote, or the reason it cannot be priced."""
    try:
        return {"ok": True, **quote.quote_rooms([r.model_dump() for r in rooms])}
    except PricingError as error:
        return {"ok": False, "reason": str(error)}


if __name__ == "__main__":
    server.run()
