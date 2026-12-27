import uuid
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.schemas.base import ReadSchema, WriteSchema
from app.schemas.catalog import ProductRead
from utils.enums import Audience, Currency, Formality

ChatText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
ClothingSize = Literal["XS", "S", "M", "L", "XL", "XXL"]


class ChatTurn(WriteSchema):
    role: Literal["user", "assistant"]
    content: ChatText


class OutfitRequest(WriteSchema):
    prompt: Annotated[
        ChatText,
        Field(
            examples=["Свидание вечером, на улице +5 и дождь, дресс-код smart casual"],
        ),
    ]
    budget: Annotated[
        Decimal,
        Field(gt=0, max_digits=12, decimal_places=2, examples=["150000"]),
    ]
    audience: Audience | None = Field(
        default=None, description="Only offer items for this audience (and unisex)"
    )
    history: list[ChatTurn] = Field(default_factory=list, max_length=8)
    size: ClothingSize | None = Field(default=None, description="Clothing size to keep in stock")
    shoe_size: int | None = Field(default=None, ge=30, le=50)
    dress_code: Formality | None = Field(
        default=None, description="Overrides what the request text implies"
    )
    wardrobe_item_ids: list[uuid.UUID] = Field(
        default_factory=list, max_length=5, description="Pieces the shopper owns and will wear"
    )


class OutfitItem(BaseModel):
    product: ProductRead
    variant_id: uuid.UUID | None = Field(
        description="Suggested in-stock size; the shopper may pick another"
    )
    price: Decimal
    size_matched: bool = Field(description="The suggested variant is the requested size")
    reason: str | None


class OwnedPiece(ReadSchema):
    id: uuid.UUID
    name: str
    color: str | None
    image_url: str | None


class OutfitRead(BaseModel):
    title: str
    summary: str
    items: list[OutfitItem]
    owned: list[OwnedPiece] = Field(default=[], description="Wardrobe pieces the outfit keeps")
    total: Decimal
    budget: Decimal
    currency: Currency = Currency.KZT
    notes: list[str] = Field(
        default=[], description="Why something the shopper asked for is missing"
    )
