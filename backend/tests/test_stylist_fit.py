import os
import unittest
import uuid
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://invalid:invalid@127.0.0.1/datam_test")
os.environ.setdefault("SECRET_KEY", "unit-test-secret-key-0123456789abcdef")

from app.models.catalog import Category, Product, ProductVariant
from app.models.wardrobe import WardrobeItem
from app.schemas.stylist import OutfitRequest
from app.services.stylist import dress_code, service, sizes, swap
from app.services.stylist.catalog import Offer, in_size
from app.services.stylist.completion import Piece, complete, offer_slot
from app.services.stylist.replies import Wanted, parse_wanted
from app.services.stylist.understand import (
    named_groups,
    names_garment,
    resolve,
    understand,
)
from utils.enums import Audience, Formality

NAMES = {
    "shirts": "Рубашки",
    "trousers": "Брюки",
    "dresses": "Платья",
    "boots": "Ботинки",
    "sneakers": "Кроссовки",
    "bags": "Сумки",
    "blazers": "Пиджаки",
    "knitwear": "Трикотаж",
    "outerwear": "Верхняя одежда",
}
CATEGORIES = {s: Category(id=uuid.uuid4(), slug=s, name=n) for s, n in NAMES.items()}


def offer(slug, price, formality=Formality.FORMAL, stock=None, audience=Audience.UNISEX, name=None):
    variants = [
        ProductVariant(
            id=uuid.uuid4(), name=size, options={"size": size}, stock=left, is_active=True
        )
        for size, left in (stock or {}).items()
    ]
    category = CATEGORIES[slug]
    product = Product(
        id=uuid.uuid4(),
        name=name or slug,
        price=Decimal(price),
        category=category,
        category_id=category.id,
        formality=formality,
        audience=audience,
        variants=variants,
    )
    return Offer(product, variants[0] if variants else None, product.price)


def slots(pieces):
    return sorted(offer_slot(piece.offer) for piece in pieces)


class RequestedSize(unittest.TestCase):
    def test_reads_form_then_text(self):
        def ask(text, **fields):
            return sizes.requested(OutfitRequest(prompt=text, budget=1000, **fields))

        self.assertEqual(ask("Свадьба, размер M"), ("M", None))
        self.assertEqual(ask("Свадьба, размер М"), ("M", None))
        self.assertEqual(ask("Кроссовки, размер 42"), (None, "42"))
        self.assertEqual(ask("Свадьба, размер M", size="L", shoe_size=40), ("L", "40"))
        self.assertEqual(ask("Свадьба", history=[]), (None, None))

    def test_only_the_requested_size_in_stock_is_offered(self):
        shirt = offer("shirts", 100, stock={"S": 3, "M": 2})
        sold_out = offer("shirts", 90, stock={"S": 5, "M": 0})
        suit = offer("blazers", 300, stock={"48": 1})
        boots = offer("boots", 200, stock={"41": 1, "42": 1})
        shoes = frozenset({CATEGORIES["boots"].id})
        kept = in_size([shirt, sold_out, suit, boots], sizes.Sizes("M", "42"), shoes)
        self.assertEqual([o.product.id for o in kept], [o.product.id for o in (shirt, suit, boots)])
        self.assertEqual(sizes.size_of(kept[0].variant), "M")
        self.assertEqual([o.size_matched for o in kept], [True, False, True])
        self.assertEqual(sizes.size_of(kept[2].variant), "42")


class Complete(unittest.TestCase):
    def setUp(self):
        self.shirt = offer("shirts", 30)
        self.trousers = offer("trousers", 50)
        self.dress = offer("dresses", 60)
        self.boots = offer("boots", 80)
        self.bag = offer("bags", 100)
        self.jeans = offer("trousers", 20, Formality.CASUAL)

    def run_for(self, picks, offers, budget, owned=frozenset(), formal=True):
        return complete(
            [Piece(o, "why") for o in picks], offers, set(owned), Decimal(budget), formal
        )

    def test_a_lone_bag_becomes_an_outfit(self):
        pieces, notes = self.run_for([self.bag], [self.dress, self.boots, self.bag], 200)
        self.assertEqual(slots(pieces), ["dress", "shoes"])
        self.assertEqual(notes, [])

    def test_extras_stay_when_the_budget_allows(self):
        pieces, _ = self.run_for([self.bag], [self.dress, self.boots, self.bag], 240)
        self.assertEqual(slots(pieces), ["bag", "dress", "shoes"])

    def test_matches_formality_before_price(self):
        pieces, _ = self.run_for(
            [self.shirt], [self.shirt, self.jeans, self.trousers, self.boots], 200
        )
        self.assertIn(self.trousers, [piece.offer for piece in pieces])

    def test_owned_piece_is_not_bought_again(self):
        pieces, _ = self.run_for(
            [self.shirt], [self.shirt, self.boots], 200, owned={"bottom", "dress"}
        )
        self.assertEqual(slots(pieces), ["shoes", "top"])

    def test_top_without_any_bottom_becomes_a_dress(self):
        pieces, _ = self.run_for([self.shirt], [self.shirt, self.dress, self.boots], 200)
        self.assertEqual(slots(pieces), ["dress", "shoes"])

    def test_trades_down_to_make_room_for_shoes(self):
        pricey = offer("trousers", 90)
        offers = [self.shirt, pricey, self.trousers, self.boots]
        pieces, notes = self.run_for([self.shirt, pricey], offers, 160)
        self.assertEqual(slots(pieces), ["bottom", "shoes", "top"])
        self.assertEqual(sum(piece.offer.price for piece in pieces), 160)
        self.assertEqual(notes, [])

    def test_a_second_top_gives_way_to_shoes(self):
        sweater = offer("knitwear", 60)
        offers = [self.shirt, sweater, self.trousers, self.boots]
        pieces, notes = self.run_for([self.trousers, sweater, self.shirt], offers, 170)
        self.assertEqual(slots(pieces), ["bottom", "shoes", "top"])
        self.assertEqual(notes, [])

    def test_a_layer_over_a_dress_stays_when_affordable(self):
        sweater = offer("knitwear", 40)
        offers = [self.dress, sweater, self.boots]
        pieces, _ = self.run_for([self.dress, sweater], offers, 200)
        self.assertEqual(slots(pieces), ["dress", "shoes", "top"])

    def test_a_dress_is_not_worn_with_trousers(self):
        offers = [self.dress, self.jeans, self.boots]
        pieces, _ = self.run_for([self.dress, self.jeans], offers, 300)
        self.assertEqual(slots(pieces), ["dress", "shoes"])

    def test_keeps_the_picks_when_trading_down_does_not_help(self):
        pricey = offer("trousers", 90)
        offers = [self.shirt, pricey, self.trousers, self.boots]
        pieces, notes = self.run_for([self.shirt, pricey], offers, 130)
        self.assertEqual([piece.offer for piece in pieces], [self.shirt, pricey])
        self.assertEqual(len(notes), 1)

    def test_never_exceeds_budget_and_says_what_is_missing(self):
        pieces, notes = self.run_for([self.dress], [self.dress, self.boots], 100)
        self.assertLessEqual(sum(piece.offer.price for piece in pieces), 100)
        self.assertEqual(slots(pieces), ["dress"])
        self.assertIn("Обувь", notes[0])


class Understanding(unittest.TestCase):
    def test_shopper_word_beats_the_guessed_category(self):
        found = resolve(Wanted("рубашка", "Верхняя одежда"), list(CATEGORIES.values()), [])
        self.assertEqual(found.slug, "shirts")

    def test_guess_is_used_when_the_word_is_unknown(self):
        found = resolve(Wanted("туфли", "Ботинки"), list(CATEGORIES.values()), [])
        self.assertEqual(found.slug, "boots")

    def test_jeans_are_not_a_denim_jacket(self):
        sold = [
            offer("outerwear", 45900, name="Джинсовая куртка"),
            offer("trousers", 36900, name="Прямые джинсы"),
        ]
        found = resolve(Wanted("джинсы", "Верхняя одежда"), list(CATEGORIES.values()), sold)
        self.assertEqual(found.slug, "trousers")

    def test_a_sweater_is_knitwear(self):
        found = resolve(Wanted("свитер", "Верхняя одежда"), list(CATEGORIES.values()), [])
        self.assertEqual(found.slug, "knitwear")

    def test_a_misspelled_word_is_still_the_shoppers_word(self):
        reply = (
            '{"wanted": [{"word": "труфли", "category": "Обувь"},'
            ' {"word": "пальто", "category": "Верхняя одежда"}]}'
        )
        self.assertEqual(parse_wanted(reply, "Нужны туфли"), [Wanted("туфли", "Обувь")])

    def test_only_garments_count_as_wanted(self):
        for phrase in ("образ", "строгий", "строгий образ", "тёплая одежда", "образ на свидание"):
            self.assertFalse(names_garment(phrase), phrase)
        for phrase in ("туфли", "каблуки", "чёрные туфли", "платье на свидание", "пальто"):
            self.assertTrue(names_garment(phrase), phrase)

    def test_the_dress_code_field_overrides_the_text(self):
        def ask(text, code):
            return OutfitRequest(prompt=text, budget=1000, dress_code=code)

        self.assertTrue(service.formal_request(ask("Встреча", "formal")))
        self.assertFalse(service.formal_request(ask("Собеседование", "casual")))
        self.assertTrue(service.formal_request(ask("Собеседование", None)))
        self.assertIn("строгий", service.conversation(ask("Встреча", "formal")))

    def test_named_categories_need_no_model(self):
        groups = named_groups("Замени ботинки и рубашку на что-то", list(CATEGORIES.values()))
        self.assertEqual([group.word for group in groups], ["ботинки", "рубашку"])

    def test_formal_synonyms(self):
        for text in ("Интервью на работу", "Бизнес-встреча", "Переговоры", "Банкет"):
            self.assertTrue(dress_code.is_formal(text), text)
        self.assertFalse(dress_code.is_formal("Бизнес-кэжуал"))


class NotGarments(unittest.IsolatedAsyncioTestCase):
    async def test_an_outfit_word_is_not_a_garment(self):
        reply = (
            '{"wanted": [{"word": "образ", "category": "Сумки"},'
            ' {"word": "рубашка", "category": "Рубашки"},'
            ' {"word": "каблуки", "category": "Ботинки"}]}'
        )
        request = "Строгий образ, рубашка и каблуки"
        with patch("app.services.stylist.ollama.chat_json", AsyncMock(return_value=reply)):
            groups = await understand(request, list(CATEGORIES.values()), [])
        self.assertEqual([group.word for group in groups], ["рубашка", "каблуки"])


class Conversation(unittest.IsolatedAsyncioTestCase):
    async def ask(self, offers, replies, owned=(), **fields):
        model = AsyncMock(side_effect=replies)
        categories = list(CATEGORIES.values())
        with (
            patch.object(service, "sellable", AsyncMock(return_value=offers)),
            patch.object(service, "active_categories", AsyncMock(return_value=categories)),
            patch("app.services.stylist.ollama.chat_json", model),
            patch.object(service, "ProductRead", **{"model_validate.side_effect": lambda p: p}),
            patch.object(service, "OutfitItem", side_effect=lambda **f: SimpleNamespace(**f)),
            patch.object(service, "OutfitRead", side_effect=lambda **f: SimpleNamespace(**f)),
        ):
            payload = OutfitRequest(budget=1000, **fields)
            return await service.suggest(AsyncMock(), payload, list(owned)), model

    def trousers_i_own(self, formality=Formality.CASUAL):
        return WardrobeItem(
            id=uuid.uuid4(),
            name="Мои брюки",
            category_id=CATEGORIES["trousers"].id,
            formality=formality,
        )

    async def test_outfit_is_built_around_the_wardrobe(self):
        offers = [offer("shirts", 30), offer("trousers", 50), offer("boots", 80)]
        replies = ['{"wanted": []}', '{"title": "Образ", "items": ["P1"]}']
        result, model = await self.ask(
            offers, replies, [self.trousers_i_own()], prompt="Собеседование"
        )
        self.assertEqual([piece.name for piece in result.owned], ["Мои брюки"])
        self.assertEqual([item.product.name for item in result.items], ["shirts", "boots"])
        self.assertIn("Мои брюки", model.call_args_list[1].args[1][0]["content"])
        self.assertTrue(any("повседневная вещь" in note for note in result.notes))

    async def test_owned_kind_is_never_sold_again(self):
        offers = [offer("shirts", 30), offer("trousers", 50), offer("boots", 80)]
        replies = [
            '{"wanted": [{"word": "брюк", "category": "Брюки"}]}',
            '{"title": "Образ", "items": ["P1"]}',
        ]
        result, _ = await self.ask(
            offers, replies, [self.trousers_i_own()], prompt="Образ вокруг моих брюк"
        )
        self.assertEqual([item.product.name for item in result.items], ["shirts", "boots"])

    async def test_a_named_garment_the_model_skipped_is_added(self):
        offers = [offer("knitwear", 700), offer("knitwear", 500), offer("trousers", 400)]
        replies = [
            '{"wanted": [{"word": "свитер", "category": "Верхняя одежда"},'
            ' {"word": "брюки", "category": "Брюки"}]}',
            '{"title": "Образ", "items": ["P1"]}',
        ]
        result, _ = await self.ask(offers, replies, prompt="Свитер и брюки")
        self.assertEqual([item.product.name for item in result.items], ["knitwear", "trousers"])
        self.assertEqual(result.total, Decimal(900))

    async def test_a_coat_is_not_replaced_by_a_jacket(self):
        offers = [
            offer("outerwear", 100, name="Джинсовая куртка"),
            offer("outerwear", 400, name="Пальто из шерсти"),
        ]
        replies = [
            '{"wanted": [{"word": "пальто", "category": "Верхняя одежда"}]}',
            '{"title": "Образ", "items": ["P1"]}',
        ]
        result, _ = await self.ask(offers, replies, prompt="Нужно пальто")
        self.assertEqual([item.product.name for item in result.items], ["Пальто из шерсти"])

    async def swap(self, offers, prompt):
        history = [
            {"role": "user", "content": "Образ на свадьбу"},
            {"role": "assistant", "content": "Образ. Синяя рубашка. Дорогие ботинки"},
        ]
        replies = ['{"title": "Образ", "items": ["P1"]}']
        result, _ = await self.ask(offers, replies, prompt=prompt, history=history)
        return result

    async def test_replacing_one_piece_keeps_the_rest(self):
        shirt = offer("shirts", 30, name="Синяя рубашка")
        old = offer("boots", 90, name="Дорогие ботинки")
        dearer = offer("boots", 95, name="Ещё дороже")
        cheaper = offer("boots", 60, name="Дешёвые ботинки")
        result = await self.swap([shirt, old, dearer, cheaper], "Замени ботинки на дешевле")
        names = [item.product.name for item in result.items]
        self.assertEqual(names, ["Синяя рубашка", "Дешёвые ботинки"])
        self.assertEqual(result.total, Decimal(90))

    def test_a_friend_is_not_a_replacement(self):
        history = [{"role": "assistant", "content": "Образ"}]
        for text, expected in (("На свадьбу друга", False), ("Покажи другую обувь", True)):
            payload = OutfitRequest(prompt=text, budget=1000, history=history)
            self.assertEqual(swap.requested(payload), expected, text)

    async def test_keeps_the_outfit_when_there_is_no_replacement(self):
        shirt = offer("shirts", 30, name="Синяя рубашка")
        old = offer("boots", 90, name="Дорогие ботинки")
        result = await self.swap([shirt, old], "Замени ботинки")
        self.assertEqual(result.total, Decimal(120))
        self.assertIn("другой подходящей модели нет", result.notes[0])


if __name__ == "__main__":
    unittest.main()
