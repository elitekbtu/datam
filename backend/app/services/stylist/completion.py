"""Turns the model's picks into a wearable outfit: a dress or a top and a bottom, plus shoes."""

from collections.abc import Iterable
from decimal import Decimal
from operator import itemgetter
from typing import NamedTuple

from app.services.stylist.catalog import Offer
from app.services.stylist.prompts import tenge
from app.services.stylist.understand import Group
from utils.enums import Audience, Formality

SLOTS = {
    "dresses": "dress",
    "shirts": "top",
    "knitwear": "top",
    "trousers": "bottom",
    "blazers": "blazer",
    "outerwear": "outerwear",
    "shoes": "shoes",
    "sneakers": "shoes",
    "boots": "shoes",
    "bags": "bag",
}
CORE = {"dress", "top", "bottom", "shoes"}
LAYERS = {"top", "blazer", "outerwear", "bag"}
NAMES = {"dress": "Платье", "top": "Верх", "bottom": "Низ", "shoes": "Обувь"}
REASONS = {
    "dress": "Основа образа",
    "top": "Верх к этому образу",
    "bottom": "Низ к этому образу",
    "shoes": "Обувь к этому образу",
}
LEVEL = {Formality.CASUAL: 0, Formality.SMART_CASUAL: 1, Formality.FORMAL: 2}


class Piece(NamedTuple):
    offer: Offer
    reason: str | None


def slot_of(slug: str | None) -> str | None:
    return SLOTS.get(slug or "")


def offer_slot(offer: Offer) -> str | None:
    return slot_of(offer.product.category.slug)


def missing(have: set[str], available: set[str]) -> list[str]:
    if "dress" in have:
        body = []
    elif have & {"top", "bottom"}:
        body = [slot for slot in ("top", "bottom") if slot not in have]
    else:
        body = ["dress"] if "dress" in available else ["top", "bottom"]
    return body if "shoes" in have else [*body, "shoes"]


def split(pieces: list[Piece]) -> tuple[list[Piece], list[Piece]]:
    """One core piece per slot; layers over a dress and second tops are extras."""
    slots = [offer_slot(piece.offer) for piece in pieces]
    core = {"dress", "shoes"} if "dress" in slots else CORE
    kept, extras = [], []
    for index, piece in enumerate(pieces):
        first = slots[index] in core and slots[index] not in slots[:index]
        (kept if first else extras).append(piece)
    return kept, extras


def make_room(
    kept: list[Piece], offers: list[Offer], need: Decimal, left: Decimal
) -> tuple[list[Piece], Decimal]:
    """Trade picks for cheaper ones of the same kind, but only if the missing piece then fits."""
    pieces, room = list(kept), left
    while room < need:
        swaps = [
            (piece.offer.price - offer.price, index, offer)
            for index, piece in enumerate(pieces)
            for offer in offers
            if offer_slot(offer) == offer_slot(piece.offer) and offer.price < piece.offer.price
        ]
        if not swaps:
            return kept, left
        enough = [swap for swap in swaps if room + swap[0] >= need]
        by_saving = itemgetter(0)
        saving, index, offer = min(enough, key=by_saving) if enough else max(swaps, key=by_saving)
        pieces[index] = Piece(offer, REASONS[offer_slot(offer)])
        room += saving
    return pieces, room


def same_audience(pieces: list[Piece], offers: Iterable[Offer]) -> list[Offer]:
    audiences = {piece.offer.product.audience for piece in pieces} - {Audience.UNISEX}
    if len(audiences) != 1:
        return list(offers)
    return [o for o in offers if o.product.audience in (*audiences, Audience.UNISEX)]


def add_named(
    pieces: list[Piece], groups: list[Group], offers: Iterable[Offer], budget: Decimal
) -> list[Piece]:
    """The model sometimes skips a garment the shopper asked for by name."""
    kept, offers = list(pieces), same_audience(pieces, offers)
    left = budget - sum((piece.offer.price for piece in kept), Decimal(0))
    for group in groups:
        options = [o for o in offers if group.covers(o)]
        if not options or any(group.covers(p.offer) for p in kept):
            continue
        cheapest = min(options, key=lambda offer: offer.price)
        kept, left = make_room(kept, offers, cheapest.price, left)
        if cheapest.price <= left:
            kept.append(Piece(cheapest, None))
            left -= cheapest.price
    return kept


def complete(
    pieces: list[Piece],
    offers: Iterable[Offer],
    owned: set[str],
    budget: Decimal,
    formal: bool,
) -> tuple[list[Piece], list[str]]:
    """Fill the missing core pieces first, then keep the layers and bags that still fit."""
    offers = same_audience(pieces, offers)
    kept, extras = split(pieces)

    levels = [LEVEL.get(piece.offer.product.formality, 1) for piece in pieces]
    target = LEVEL[Formality.FORMAL] if formal else min(levels, default=1)

    available = {offer_slot(offer) for offer in offers}
    have = owned | {offer_slot(piece.offer) for piece in kept}
    unmatched = {"top", "bottom"} & set(missing(have, available)) - available
    if unmatched and "dress" in available and not owned & {"top", "bottom"}:
        kept = [piece for piece in kept if offer_slot(piece.offer) == "shoes"]
        have = owned | {offer_slot(piece.offer) for piece in kept}
    left = budget - sum((piece.offer.price for piece in kept), Decimal(0))

    notes = []
    for slot in missing(have, available):
        options = [offer for offer in offers if offer_slot(offer) == slot]
        if options:
            kept, left = make_room(kept, offers, min(o.price for o in options), left)
        fitting = [offer for offer in options if offer.price <= left]
        if fitting:
            best = min(
                fitting,
                key=lambda o: (abs(LEVEL.get(o.product.formality, 1) - target), o.price),
            )
            kept.append(Piece(best, REASONS[slot]))
            left -= best.price
        elif options:
            cheapest = min(offer.price for offer in options)
            notes.append(f"{NAMES[slot]}: от {tenge(cheapest)}, в остаток бюджета не помещается.")
    worn = {piece.offer.product.id for piece in kept}
    for piece in extras:
        if offer_slot(piece.offer) not in LAYERS or piece.offer.product.id in worn:
            continue
        if piece.offer.price <= left:
            kept.append(piece)
            left -= piece.offer.price
    return kept, notes
