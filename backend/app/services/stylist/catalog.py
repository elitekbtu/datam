import uuid
from decimal import Decimal
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.catalog import Category, Product, ProductVariant
from app.services.commerce.common import price_for
from app.services.stylist.sizes import Sizes, fits, size_of
from utils.enums import Audience, Currency


class Offer(NamedTuple):
    product: Product
    variant: ProductVariant | None
    price: Decimal
    size_matched: bool = False


def suggested_variant(product: Product, size: str | None = None) -> ProductVariant | None:

    return min(
        (
            v
            for v in product.variants
            if v.is_active and v.stock > 0 and (size is None or size_of(v) == size)
        ),
        key=lambda variant: price_for(product, variant),
        default=None,
    )


def in_size(offers: list[Offer], sizes: Sizes, shoes: frozenset[uuid.UUID]) -> list[Offer]:
    """Drop what is sold out in the requested size and suggest that size for the rest."""
    kept = []
    for offer in offers:
        size = sizes.shoes if offer.product.category_id in shoes else sizes.clothing
        if size is None or not fits(offer.product, size):
            kept.append(offer)
        elif variant := suggested_variant(offer.product, size):
            kept.append(Offer(offer.product, variant, price_for(offer.product, variant), True))
    return kept


async def sellable(db: AsyncSession, audience: Audience | None) -> list[Offer]:

    query = (
        select(Product)
        .join(Category, Product.category_id == Category.id)
        .where(
            Product.is_active.is_(True),
            Category.is_active.is_(True),
            Product.currency == Currency.KZT,
        )
        .order_by(Product.created_at.desc(), Product.id)
    )
    if audience is not None:
        query = query.where(Product.audience.in_([audience, Audience.UNISEX]))

    offers = []
    for product in (await db.scalars(query)).unique():
        if product.in_stock:
            variant = suggested_variant(product)
            offers.append(Offer(product, variant, price_for(product, variant)))
    return offers


async def active_categories(db: AsyncSession) -> list[Category]:
    return list(await db.scalars(select(Category).where(Category.is_active.is_(True))))


def descendants(root: uuid.UUID, categories: list[Category]) -> frozenset[uuid.UUID]:

    found, frontier = {root}, [root]
    while frontier:
        parent = frontier.pop()
        for category in categories:
            if category.parent_id == parent and category.id not in found:
                found.add(category.id)
                frontier.append(category.id)
    return frozenset(found)
