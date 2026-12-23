"""Output schemas for the eight tools. Money is whole rupees (₹), times are minutes, ids stay as
supplied (R001, D0001).

Each published schema allows either the tool's normal fields or, for a refusal (marked isError),
only {"error": {"code", "message", "next_step"}}. MCP clients check results against the schema even
when isError is set, so both shapes must fit: every top-level field is optional and `error` is added.
"""
from pydantic import BaseModel, Field, create_model


class ErrorInfo(BaseModel):
    code: str = Field(description="Stable code, e.g. ALLERGEN_BLOCKED")
    message: str
    next_step: str = Field(description="What to do next; follow it")


def tool_output(model: type[BaseModel]) -> type[BaseModel]:
    """`model` with every top-level field optional, plus `error` for refusals."""
    fields = {name: (f.annotation | None, Field(default=None, description=f.description))
              for name, f in model.model_fields.items()}
    return create_model(model.__name__, __doc__=model.__doc__,
                        error=(ErrorInfo | None, Field(default=None, description="Present only when refused")),
                        **fields)


class Dish(BaseModel):
    id: str
    name: str
    price: int = Field(description="Rupees")
    veg_type: str = Field(description="veg, egg or nonveg")
    jain_friendly: bool
    spice_level: int = Field(description="0 (none) to 5 (very hot); spicy is 4-5, medium 2-3")
    allergens: list[str]
    rating: float
    eta_minutes: int = Field(description="Delivery estimate in minutes")
    allowed: bool = Field(description="False means this user can't order it; see blocked_reason")
    blocked_reason: str | None


class SearchRestaurant(BaseModel):
    id: str
    name: str
    cuisine: str
    rating: float
    is_open: bool
    distance_km: float
    eta_minutes: int = Field(description="Fastest delivery among the dishes shown, in minutes")
    matching_dishes: int = Field(description="Safe dishes here that match; the best are in dishes")
    dishes: list[Dish]


class ClosedMatch(BaseModel):
    id: str
    name: str
    matching_dishes: int


class WordHint(BaseModel):
    words_found_alone: list[str] = Field(description="Words of the query that match dishes here on their own")
    try_instead: dict[str, list[str]] = Field(description="Dish words to try for a query word no dish uses")
    search_again_with: list[str] = Field(description="Words for the next search")


class SearchOut(BaseModel):
    city: str
    restaurants: list[SearchRestaurant] = Field(description="Open restaurants with dishes this user can order")
    closed_matches: list[ClosedMatch] = Field(description="Closed restaurants that would match; can't be ordered")
    explanation: str | None = Field(description="Why nothing was found, when restaurants is empty")
    used_as_filters: list[str] = Field(default_factory=list, description=(
        "Diet and allergen words taken out of query or cuisine: diet comes from the profile, allergens were "
        "added to exclude_allergens. They are never matched as text."))
    cuisine_searched_as_text: str | None = Field(default=None, description=(
        "A cuisine no restaurant in the city has, so its words were looked for in dish and restaurant names"))
    word_hint: WordHint | None = Field(default=None, description=(
        "When no dish has every word of query: words that match alone, and dish words to try instead"))


class MenuRestaurant(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    open_hours: str = Field(description="Information only; is_open decides")
    distance_km: float


class MenuOut(BaseModel):
    restaurant: MenuRestaurant
    outside_city: bool = Field(description="True when the restaurant is not in the user's delivery city")
    dishes: list[Dish]


class CartRestaurant(BaseModel):
    id: str
    name: str
    is_open: bool


class CartItem(BaseModel):
    dish_id: str
    name: str
    price: int = Field(description="Rupees each")
    quantity: int
    line_total: int = Field(description="Rupees")
    allowed: bool
    blocked_reason: str | None


class CartOut(BaseModel):
    restaurant: CartRestaurant | None
    items: list[CartItem]
    item_count: int
    total: int = Field(description="Rupees; the sum of dish prices, no fees")
    eta_minutes: int | None
    extra_allergens: list[str] = Field(description="Allergens stated in this conversation; added to the profile's")
    max_total: int | None = Field(description="Spending limit for this order in rupees, if the user gave one")
    warnings: list[str]
    can_order: bool


class LineItem(BaseModel):
    dish_id: str
    name: str
    price: int = Field(description="Rupees each")
    quantity: int
    line_total: int = Field(description="Rupees")


class NamedRestaurant(BaseModel):
    id: str
    name: str


class PreviewOut(BaseModel):
    confirmation_id: str = Field(description="Pass to place_order only after the user says yes to this preview")
    level: int = Field(description="1, or 2 for the second confirmation above ₹2,000")
    needs_reconfirmation: bool = Field(description="True above ₹2,000: place_order will ask for a second yes")
    expires_at: str
    valid_minutes: int
    restaurant: NamedRestaurant
    items: list[LineItem]
    total: int = Field(description="Rupees; no fees")
    eta_minutes: int
    address: str
    city: str
    max_total: int | None
    extra_allergens: list[str]
    warnings: list[str]


class TimelineStep(BaseModel):
    status: str
    at: str
    reached: bool


class OrderOut(BaseModel):
    id: str
    status: str = Field(description="PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED or CANCELLED")
    can_cancel: bool = Field(description="Only while PLACED or ACCEPTED")
    minutes_left: int
    eta_minutes: int = Field(description="The real delivery estimate in minutes, saved when the order was placed")
    delivery_minutes: int = Field(description="Minutes the timeline uses (shorter in demo mode)")
    demo_mode: bool
    restaurant: NamedRestaurant
    items: list[LineItem]
    total: int = Field(description="Rupees")
    address: str
    city: str
    placed_at: str
    cancelled_at: str | None
    timeline: list[TimelineStep]


# What the tools publish as outputSchema: normal fields or {"error": ...}.
SearchResult = tool_output(SearchOut)
MenuResult = tool_output(MenuOut)
CartResult = tool_output(CartOut)
PreviewResult = tool_output(PreviewOut)
OrderResult = tool_output(OrderOut)
