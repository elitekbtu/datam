"""“Replace the shoes” keeps the rest of the previous outfit."""

import re
from typing import NamedTuple

from app.schemas.stylist import OutfitRequest
from app.services.stylist.catalog import Offer
from app.services.stylist.understand import Group, group_of

REPLACE = re.compile(r"замен|поменя|вместо|дешевле|\bдруг(ой|ую|ие|ое|их|ого)\b", re.IGNORECASE)


class Swap(NamedTuple):
    kept: list[Offer]
    replaced: list[Offer]
    cheaper: bool

    def allows(self, offer: Offer) -> bool:
        if any(offer.product.id == old.product.id for old in (*self.kept, *self.replaced)):
            return False
        return not (self.cheaper and self.replaced) or offer.price < min(
            old.price for old in self.replaced
        )


def requested(payload: OutfitRequest) -> bool:
    answered = any(turn.role == "assistant" for turn in payload.history)
    return answered and REPLACE.search(payload.prompt) is not None


def plan(payload: OutfitRequest, groups: list[Group], offers: list[Offer]) -> Swap:
    """Finds the previous outfit by the product names in the stylist's last answer."""
    answers = [turn.content for turn in payload.history if turn.role == "assistant"]
    previous = [offer for offer in offers if answers and offer.product.name in answers[-1]]
    replaced = [offer for offer in previous if group_of(offer, groups)]
    kept = [offer for offer in previous if offer not in replaced]
    return Swap(kept, replaced, "дешевле" in payload.prompt.casefold())
