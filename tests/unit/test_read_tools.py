from datetime import date

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

import yazio_mcp.server as server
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


class FakeYazioGateway:
    def __init__(self) -> None:
        self.items = ConsumedItems(products=[ConsumedProduct(id="entry-id")])

    async def get_user(self) -> UserProfile:
        return UserProfile.model_validate(
            {
                "country": "FR",
                "language": "fr",
                "sex": "female",
                "first_name": "Private",
                "email": "private@example.invalid",
                "date_of_birth": "2000-01-01",
                "private_extension": "hidden",
            }
        )

    async def get_user_daily_summary(self, day: date) -> DailySummary:
        return DailySummary.model_validate(
            {
                "steps": 1234,
                "user": {"current_weight": 68},
                "private_extension": day.isoformat(),
            }
        )

    async def get_user_consumed_items(self, day: date) -> ConsumedItems:
        return ConsumedItems.model_validate(
            {
                **self.items.model_dump(),
                "private_extension": day.isoformat(),
            }
        )

    async def search_products(
        self,
        query: str,
        *,
        sex: str,
        countries: str,
        locales: str | None = None,
    ) -> list[ProductSearchResult]:
        return [
            ProductSearchResult.model_validate(
                {
                    "product_id": "product-id",
                    "name": "|".join([query, sex, countries, locales or ""]),
                    "private_extension": "hidden",
                }
            )
        ]

    async def get_product(self, product_id: str) -> Product:
        return Product.model_validate(
            {"name": product_id, "private_extension": "hidden"}
        )

    async def add_consumed_product(self, item: ConsumedProductWrite) -> None:
        self.items.products.append(ConsumedProduct(id=item.id))

    async def add_simple_product(self, item: SimpleProductWrite) -> None:
        self.items.simple_products.append(SimpleProduct(id=item.id, name=item.name))

    async def delete_consumed_item(
        self,
        bucket: ConsumedItemBucket,
        entry_id: str,
    ) -> None:
        entries = getattr(self.items, bucket)
        entries[:] = [item for item in entries if getattr(item, "id", None) != entry_id]


async def test_read_tools_are_thin_gateway_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gateway = FakeYazioGateway()
    monkeypatch.setattr(server, "_gateway", gateway)
    monkeypatch.setattr(server, "_product_service", None)

    async with Client(server.mcp) as client:
        user = await client.call_tool("get_user")
        summary = await client.call_tool(
            "get_user_daily_summary", {"day": "2026-10-27"}
        )
        items = await client.call_tool("get_user_consumed_items", {"day": "2026-10-27"})
        search = await client.call_tool(
            "search_products",
            {"query": "banana"},
        )
        product = await client.call_tool("get_product", {"product_id": "product-id"})
        added = await client.call_tool(
            "add_consumed_product",
            {
                "product_id": "product-id",
                "amount": 125,
                "daytime": "lunch",
                "day": "2026-10-27",
                "time": "12:30",
            },
        )
        manual = await client.call_tool(
            "add_manual_food_entry",
            {"name": "Restaurant", "daytime": "dinner", "energy_kcal": 850},
        )
        with pytest.raises(ToolError, match="breakfast"):
            await client.call_tool(
                "add_manual_food_entry",
                {"name": "Brunch", "daytime": "brunch", "energy_kcal": 1},
            )
        deleted = await client.call_tool(
            "delete_consumed_item",
            {
                "day": "2026-10-27",
                "bucket": "products",
                "entry_id": added.data.entry_id,
            },
        )

    user_data = user.structured_content
    summary_data = summary.structured_content
    items_data = items.structured_content
    search_data = search.structured_content["result"]
    product_data = product.structured_content
    added_data = added.structured_content
    deleted_data = deleted.structured_content

    assert user_data["language"] == "fr"
    assert summary_data["steps"] == 1234
    assert "user" not in summary_data
    assert items_data["products"][0]["id"] == "entry-id"
    assert search_data[0]["name"] == "banana|female|FR|fr-FR"
    assert product_data["name"] == "product-id"
    assert user_data.keys().isdisjoint(
        {"first_name", "email", "date_of_birth", "sex", "country"}
    )
    for result in (user, summary, items, search, product):
        # The text block duplicates the structured content: check both.
        assert "private" not in str(result.content).lower()
        assert "private" not in str(result.structured_content).lower()
    assert added_data["verified"] is True
    assert added_data["bucket"] == "products"
    assert added_data["day"] == "2026-10-27"
    assert manual.structured_content["bucket"] == "simple_products"
    assert deleted_data == added_data
