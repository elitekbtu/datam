import re
from typing import NamedTuple

from app.models.catalog import Product, ProductVariant
from app.schemas.stylist import OutfitRequest

LETTERS = ("XS", "S", "M", "L", "XL", "XXL")
SHOES = range(35, 48)
CYRILLIC = str.maketrans("СМЛХ", "SMLX")
MENTION = re.compile(r"размер\w*\s*[:—-]?\s*(\d{2}|[a-zа-я]{1,3})\b", re.IGNORECASE)


class Sizes(NamedTuple):
    clothing: str | None = None
    shoes: str | None = None


def size_of(variant: ProductVariant) -> str:
    return str((variant.options or {}).get("size") or variant.name).upper()


def fits(product: Product, size: str) -> bool:
    """Whether the product is sold on the same scale: letters and numbers do not compare."""
    labels = [size_of(variant) for variant in product.variants]
    return any(label.isdigit() == size.isdigit() for label in labels)


def requested(payload: OutfitRequest) -> Sizes:
    """Sizes from the form; whatever is left empty is read from the shopper's own messages."""
    clothing = payload.size
    shoes = str(payload.shoe_size) if payload.shoe_size else None
    messages = [turn.content for turn in payload.history if turn.role == "user"]
    for text in reversed([*messages, payload.prompt]):
        for found in MENTION.findall(text):
            size = found.upper().translate(CYRILLIC)
            if size in LETTERS:
                clothing = clothing or size
            elif size.isdigit() and int(size) in SHOES:
                shoes = shoes or size
    return Sizes(clothing, shoes)
