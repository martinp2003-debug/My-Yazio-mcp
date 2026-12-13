"""Diary use cases independent from HTTP and FastMCP."""

from collections.abc import Callable
from datetime import date, datetime, time
from typing import NamedTuple
from uuid import UUID, uuid4

from yazio_mcp.errors import (
    YazioInvalidQuantityError,
    YazioItemNotFoundError,
    YazioMutationVerificationError,
)
from yazio_mcp.models import (
    ConsumedItemBucket,
    ConsumedItems,
    ConsumedProductWrite,
    DailySummary,
    Daytime,
    DiaryMutationResult,
    Product,
    SimpleProductWrite,
)
from yazio_mcp.ports import YazioGateway

# Serving names YAZIO uses for a raw amount: "gram" was seen in an app capture,
# "milliliter" in search results.
_UNIT_SERVINGS = {"g": "gram", "ml": "milliliter"}


class _Quantity(NamedTuple):
    """Total in base units, plus how the YAZIO app should display it."""

    amount: float
    serving: str | None
    serving_quantity: float | None


class DiaryService:
    """Coordinate diary reads and verified writes through the gateway port."""

    def __init__(
        self,
        gateway: YazioGateway,
        *,
        id_factory: Callable[[], UUID] = uuid4,
        clock: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._gateway = gateway
        self._clock = clock
        self._id_factory = id_factory

    async def get_daily_summary(self, day: date) -> DailySummary:
        """Return the summary for the requested local calendar day."""
        return await self._gateway.get_user_daily_summary(day)

    async def get_consumed_items(self, day: date) -> ConsumedItems:
        """Return all consumed-item buckets for the requested day."""
        return await self._gateway.get_user_consumed_items(day)

    async def add_consumed_product(
        self,
        *,
        product_id: str,
        daytime: Daytime,
        amount: float | None = None,
        serving: str | None = None,
        serving_quantity: float | None = None,
        day: date | None = None,
        at: time | None = None,
    ) -> DiaryMutationResult:
        """Add a product given in base units, or as a number of servings."""
        product = await self._gateway.get_product(product_id)
        quantity = self._resolve_quantity(product, amount, serving, serving_quantity)
        item = ConsumedProductWrite(
            id=str(self._id_factory()),
            product_id=product_id,
            daytime=daytime,
            consumed_at=self._timestamp(day, at),
            amount=quantity.amount,
            serving=quantity.serving,
            serving_quantity=quantity.serving_quantity,
        )
        await self._gateway.add_consumed_product(item)
        return await self._verify_added("products", item.id, item.day)

    async def add_manual_food_entry(
        self,
        *,
        name: str,
        daytime: Daytime,
        energy: float,
        carbohydrate: float | None = None,
        fat: float | None = None,
        protein: float | None = None,
        day: date | None = None,
        at: time | None = None,
    ) -> DiaryMutationResult:
        """Add the totals eaten under a name, without a YAZIO product."""
        item = SimpleProductWrite(
            id=str(self._id_factory()),
            name=name,
            daytime=daytime,
            consumed_at=self._timestamp(day, at),
            energy=energy,
            carbohydrate=carbohydrate,
            fat=fat,
            protein=protein,
        )
        await self._gateway.add_simple_product(item)
        return await self._verify_added("simple_products", item.id, item.day)

    async def delete_consumed_item(
        self,
        *,
        day: date,
        bucket: ConsumedItemBucket,
        entry_id: str,
    ) -> DiaryMutationResult:
        """Delete an existing item and confirm that its id disappeared."""
        before = await self._gateway.get_user_consumed_items(day)
        if not self._contains(before, bucket, entry_id):
            raise YazioItemNotFoundError()

        await self._gateway.delete_consumed_item(bucket, entry_id)
        after = await self._gateway.get_user_consumed_items(day)
        if self._contains(after, bucket, entry_id):
            raise YazioMutationVerificationError()
        return DiaryMutationResult(entry_id=entry_id, day=day, bucket=bucket)

    async def _verify_added(
        self,
        bucket: ConsumedItemBucket,
        entry_id: str,
        day: date,
    ) -> DiaryMutationResult:
        items = await self._gateway.get_user_consumed_items(day)
        if not self._contains(items, bucket, entry_id):
            raise YazioMutationVerificationError()
        return DiaryMutationResult(entry_id=entry_id, day=day, bucket=bucket)

    def _timestamp(self, day: date | None, at: time | None) -> str:
        """Fill a missing day or time from the local clock."""
        now = self._clock()
        moment = datetime.combine(day or now.date(), at or now.time())
        return moment.strftime("%Y-%m-%d %H:%M:%S")

    @staticmethod
    def _resolve_quantity(
        product: Product,
        amount: float | None,
        serving: str | None,
        serving_quantity: float | None,
    ) -> _Quantity:
        if (amount is None) == (serving is None):
            raise YazioInvalidQuantityError("Give either an amount or a serving")

        if amount is not None:
            if serving_quantity is not None:
                raise YazioInvalidQuantityError("serving_quantity requires a serving")
            unit_serving = _UNIT_SERVINGS.get(product.base_unit or "")
            return _Quantity(amount, unit_serving, amount if unit_serving else None)

        assert serving is not None
        servings = {
            known.serving: known.amount
            for known in product.servings
            if known.serving and known.amount
        }
        for name, unit_amount in servings.items():
            if name.casefold() == serving.casefold():
                count = 1 if serving_quantity is None else serving_quantity
                return _Quantity(unit_amount * count, name, count)
        raise YazioInvalidQuantityError(
            f"Unknown serving. Use an amount in {product.base_unit or 'base units'}, "
            f"or one of: {', '.join(servings) or 'none available'}"
        )

    @staticmethod
    def _contains(
        items: ConsumedItems,
        bucket: ConsumedItemBucket,
        entry_id: str,
    ) -> bool:
        return any(
            getattr(item, "id", None) == entry_id for item in getattr(items, bucket)
        )
