import re
import uuid
from decimal import Decimal
from typing import NamedTuple

from app.models.catalog import Category
from app.services.stylist import ollama
from app.services.stylist.catalog import Offer, descendants
from app.services.stylist.prompts import UNDERSTAND_PROMPT, tenge, understand_request
from app.services.stylist.replies import Wanted, parse_wanted, stem

# The model sometimes returns these, or bare adjectives, as if they were garments.
NOT_GARMENTS = (
    "образ",
    "лук",
    "наряд",
    "комплект",
    "стил",
    "вещ",
    "одежд",
    "размер",
    "бюджет",
    "дресс",
    "собеседован",
    "интервью",
    "встреч",
    "свадьб",
    "ужин",
    "свидан",
)
# The model files these under outerwear.
KNITWEAR = ("свитер", "джемпер", "кардиган", "водолазк", "пуловер", "кофт")
ADJECTIVE_ENDINGS = ("ый", "ий", "ой", "ая", "яя", "ое", "ее", "ые", "ие")


class Group(NamedTuple):
    word: str
    root: uuid.UUID
    category_ids: frozenset[uuid.UUID]
    # "Пальто" names particular products, not the whole outerwear category.
    product_ids: frozenset[uuid.UUID] = frozenset()

    def covers(self, offer: Offer) -> bool:
        product = offer.product
        return product.category_id in self.category_ids and (
            not self.product_ids or product.id in self.product_ids
        )


def group_of(offer: Offer, groups: list[Group]) -> Group | None:
    return next((g for g in groups if g.covers(offer)), None)


def names_garment(phrase: str) -> bool:
    words = [word for word in phrase.casefold().split() if len(word) > 2]
    return any(
        not word.startswith(NOT_GARMENTS) and not word.endswith(ADJECTIVE_ENDINGS) for word in words
    )


def resolve(want: Wanted, categories: list[Category], offers: list[Offer]) -> Category | None:

    # The shopper's own word beats the category the model guessed for it.
    needle = stem(want.word)
    named = [c for c in categories if needle in c.name.casefold()]
    sold = [o.product for o in offers if needle in o.product.name.casefold()]
    # "джинсы" means the jeans, although "Джинсовая куртка" shares the stem.
    word = want.word.strip().casefold()
    exact = [p for p in sold if word in p.name.casefold().split()]
    if found := [*named, *(p.category for p in [*exact, *sold])]:
        return found[0]
    guess = "трикотаж" if word.startswith(KNITWEAR) else stem(want.category)
    return next((c for c in categories if guess in c.name.casefold()), None)


def named_products(want: Wanted, category: Category, offers: list[Offer]) -> frozenset[uuid.UUID]:
    if stem(want.word) in category.name.casefold():
        return frozenset()
    word = want.word.strip().casefold()
    return frozenset(o.product.id for o in offers if word in o.product.name.casefold().split())


def named_groups(text: str, categories: list[Category]) -> list[Group]:
    """Categories the shopper names outright, found without the model."""
    groups: list[Group] = []
    for word in re.findall(r"[^\W\d_]{4,}", text.casefold()):
        category = next((c for c in categories if c.name.casefold().startswith(stem(word))), None)
        if category is not None and all(g.root != category.id for g in groups):
            groups.append(Group(word, category.id, descendants(category.id, categories)))
    return groups


async def understand(request: str, categories: list[Category], offers: list[Offer]) -> list[Group]:

    reply = await ollama.chat_json(
        UNDERSTAND_PROMPT,
        [{"role": "user", "content": understand_request([c.name for c in categories], request)}],
    )
    groups: list[Group] = []
    for want in parse_wanted(reply, request):
        if not names_garment(want.word):
            continue
        category = resolve(want, categories, offers)
        if category is not None and all(g.root != category.id for g in groups):
            ids = descendants(category.id, categories)
            groups.append(
                Group(want.word, category.id, ids, named_products(want, category, offers))
            )
    return groups


def budget_notes(groups: list[Group], offers: list[Offer], budget: Decimal) -> list[str]:

    notes = []
    cheapest_total = Decimal(0)
    all_fit = True
    for group in groups:
        label = group.word.capitalize()
        options = [o for o in offers if group.covers(o)]
        if not options:
            notes.append(f"{label}: сейчас нет в наличии.")
            all_fit = False
            continue
        cheapest = min(options, key=lambda offer: offer.price)
        cheapest_total += cheapest.price
        if cheapest.price > budget:
            notes.append(
                f"{label}: самый доступный вариант «{cheapest.product.name}» стоит "
                f"{tenge(cheapest.price)}, это больше бюджета {tenge(budget)}."
            )
            all_fit = False
    if all_fit and len(groups) > 1 and cheapest_total > budget:
        notes.append(
            f"Всё вместе стоит минимум {tenge(cheapest_total)}, поэтому целиком "
            f"в бюджет {tenge(budget)} не помещается."
        )
    return notes
