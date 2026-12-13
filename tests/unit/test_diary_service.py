from datetime import date, datetime, time
from uuid import UUID

import pytest

from yazio_mcp.errors import (
    YazioInvalidQuantityError,
    YazioItemNotFoundError,
    YazioMutationVerificationError,
)
from yazio_mcp.models import (
    ConsumedItemBucket,
    ConsumedItems,
    ConsumedProduct,
    ConsumedProductWrite,
    DailySummary,
    Product,
    ProductSearchResult,
    SimpleProduct,
    SimpleProductWrite,
    UserProfile,
)
from yazio_mcp.models.products import ProductServing
from yazio_mcp.services import DiaryService

ENTRY_UUID = UUID("00000000-0000-0000-0000-000000000010")


class FakeYazioGateway:
    def __init__(self) -> None:
        self.requested_summary_day: date | None = None
        self.requested_items_day: date | None = None
        self.items = ConsumedItems()
        self.added_item: ConsumedProductWrite | None = None
        self.added_simple_item: SimpleProductWrite | None = None
        self.product = Product(
            base_unit="g", servings=[ProductServing(serving="slice", amount=30)]
        )
        self.deleted_item: tuple[ConsumedItemBucket, str] | None = None
        self.keep_deleted_item = False

    async def get_user(self) -> UserProfile:
        raise NotImplementedError

    async def get_user_daily_summary(self, day: date) -> DailySummary:
        self.requested_summary_day = day
        return DailySummary(steps=1234)

    async def get_user_consumed_items(self, day: date) -> ConsumedItems:
        self.requested_items_day = day
        return self.items

    async def search_products(
        self,
        query: str,
        *,
        sex: str,
        countries: str,
        locales: str | None = None,
    ) -> list[ProductSearchResult]:
        raise NotImplementedError

    async def get_product(self, product_id: str) -> Product:
        return self.product

    async def add_consumed_product(self, item: ConsumedProductWrite) -> None:
        self.added_item = item
        self.items.products.append(ConsumedProduct(id=item.id))

    async def add_simple_product(self, item: SimpleProductWrite) -> None:
        self.added_simple_item = item
        self.items.simple_products.append(SimpleProduct(id=item.id))

    async def delete_consumed_item(
        self,
        bucket: ConsumedItemBucket,
        entry_id: str,
    ) -> None:
        self.deleted_item = (bucket, entry_id)
        if not self.keep_deleted_item:
            entries = getattr(self.items, bucket)
            entries[:] = [
                item for item in entries if getattr(item, "id", None) != entry_id
            ]


class DiscardingWriteGateway(FakeYazioGateway):
    async def add_consumed_product(self, item: ConsumedProductWrite) -> None:
        self.added_item = item

    async def add_simple_product(self, item: SimpleProductWrite) -> None:
        self.added_simple_item = item


async def test_diary_service_uses_fake_gateway_without_http() -> None:
    gateway = FakeYazioGateway()
    service = DiaryService(gateway)
    requested_day = date(2026, 10, 27)

    summary = await service.get_daily_summary(requested_day)
    items = await service.get_consumed_items(requested_day)

    assert summary.steps == 1234
    assert items == ConsumedItems()
    assert gateway.requested_summary_day == requested_day
    assert gateway.requested_items_day == requested_day


def make_service(gateway: FakeYazioGateway) -> DiaryService:
    return DiaryService(
        gateway,
        id_factory=lambda: ENTRY_UUID,
        clock=lambda: datetime(2026, 11, 2, 9, 15, 30),
    )


async def test_add_product_by_weight_defaults_to_now_and_verifies() -> None:
    gateway = FakeYazioGateway()

    result = await make_service(gateway).add_consumed_product(
        product_id="product-id", daytime="lunch", amount=125
    )

    assert gateway.added_item is not None
    assert gateway.added_item.to_yazio_payload() == {
        "id": str(ENTRY_UUID),
        "product_id": "product-id",
        "daytime": "lunch",
        "date": "2026-11-02 09:15:30",
        "amount": 125,
        "serving": "gram",
        "serving_quantity": 125,
    }
    assert gateway.requested_items_day == date(2026, 11, 2)
    assert result.model_dump() == {
        "entry_id": str(ENTRY_UUID),
        "day": date(2026, 11, 2),
        "bucket": "products",
        "verified": True,
    }


@pytest.mark.parametrize(
    ("day", "at", "expected"),
    [
        (date(2026, 10, 31), None, "2026-10-31 09:15:30"),
        (None, time(12, 30), "2026-11-02 12:30:00"),
        (date(2026, 10, 31), time(0, 0), "2026-10-31 00:00:00"),
    ],
)
async def test_missing_day_or_time_comes_from_the_clock(
    day: date | None, at: time | None, expected: str
) -> None:
    gateway = FakeYazioGateway()

    await make_service(gateway).add_consumed_product(
        product_id="product-id", daytime="lunch", amount=1, day=day, at=at
    )

    assert gateway.added_item is not None
    assert gateway.added_item.consumed_at == expected


@pytest.mark.parametrize(
    ("serving_quantity", "expected_amount", "expected_quantity"),
    [(2.5, 75, 2.5), (None, 30, 1)],
)
async def test_servings_are_converted_to_base_units(
    serving_quantity: float | None, expected_amount: float, expected_quantity: float
) -> None:
    gateway = FakeYazioGateway()

    await make_service(gateway).add_consumed_product(
        product_id="product-id",
        daytime="snack",
        serving="SLICE",
        serving_quantity=serving_quantity,
    )

    assert gateway.added_item is not None
    assert gateway.added_item.amount == expected_amount
    assert gateway.added_item.serving == "slice"
    assert gateway.added_item.serving_quantity == expected_quantity


@pytest.mark.parametrize(
    ("base_unit", "serving", "serving_quantity"),
    [("ml", "milliliter", 250), ("oz", None, None), (None, None, None)],
)
async def test_raw_amount_uses_only_observed_serving_names(
    base_unit: str | None, serving: str | None, serving_quantity: float | None
) -> None:
    gateway = FakeYazioGateway()
    gateway.product = Product(base_unit=base_unit)

    await make_service(gateway).add_consumed_product(
        product_id="product-id", daytime="snack", amount=250
    )

    assert gateway.added_item is not None
    assert gateway.added_item.amount == 250
    assert gateway.added_item.serving == serving
    assert gateway.added_item.serving_quantity == serving_quantity


@pytest.mark.parametrize(
    ("amount", "serving", "serving_quantity", "message"),
    [
        (None, None, None, "either an amount or a serving"),
        (100, "slice", 1, "either an amount or a serving"),
        (100, None, 2, "requires a serving"),
        (None, "bowl", 1, "amount in g, or one of: slice"),
    ],
)
async def test_ambiguous_or_unknown_quantity_writes_nothing(
    amount: float | None,
    serving: str | None,
    serving_quantity: float | None,
    message: str,
) -> None:
    gateway = FakeYazioGateway()

    with pytest.raises(YazioInvalidQuantityError, match=message):
        await make_service(gateway).add_consumed_product(
            product_id="product-id",
            daytime="snack",
            amount=amount,
            serving=serving,
            serving_quantity=serving_quantity,
        )

    assert gateway.added_item is None


async def test_manual_entry_omits_unknown_macros_and_keeps_zero() -> None:
    gateway = FakeYazioGateway()

    result = await make_service(gateway).add_manual_food_entry(
        name="Restaurant", daytime="dinner", energy=850, fat=0
    )

    assert gateway.added_simple_item is not None
    assert gateway.added_simple_item.to_yazio_payload() == {
        "id": str(ENTRY_UUID),
        "name": "Restaurant",
        "daytime": "dinner",
        "date": "2026-11-02 09:15:30",
        "nutrients": {"energy.energy": 850, "nutrient.fat": 0},
    }
    assert result.bucket == "simple_products"


async def test_add_fails_when_read_back_does_not_contain_id() -> None:
    service = DiaryService(DiscardingWriteGateway())

    with pytest.raises(YazioMutationVerificationError):
        await service.add_consumed_product(
            product_id="product-id", daytime="snack", amount=1
        )
    with pytest.raises(YazioMutationVerificationError):
        await service.add_manual_food_entry(
            name="Restaurant", daytime="snack", energy=1
        )


async def test_delete_requires_existing_item_and_verifies_absence() -> None:
    gateway = FakeYazioGateway()
    gateway.items.products.append(ConsumedProduct(id="entry-id"))
    service = DiaryService(gateway)

    result = await service.delete_consumed_item(
        day=date(2026, 10, 31),
        bucket="products",
        entry_id="entry-id",
    )

    assert gateway.deleted_item == ("products", "entry-id")
    assert result.verified is True

    with pytest.raises(YazioItemNotFoundError):
        await service.delete_consumed_item(
            day=date(2026, 10, 31),
            bucket="products",
            entry_id="missing-id",
        )


async def test_delete_fails_when_item_remains_after_acknowledgement() -> None:
    gateway = FakeYazioGateway()
    gateway.items.products.append(ConsumedProduct(id="entry-id"))
    gateway.keep_deleted_item = True

    with pytest.raises(YazioMutationVerificationError):
        await DiaryService(gateway).delete_consumed_item(
            day=date(2026, 10, 31),
            bucket="products",
            entry_id="entry-id",
        )
