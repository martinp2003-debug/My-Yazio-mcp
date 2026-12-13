"""Opt-in checks against the real YAZIO API: `uv run pytest -m live`.

Write tests run only when YAZIO_TEST_ACCOUNT repeats YAZIO_USERNAME. Naming the
account, rather than setting a flag, means that switching the credentials back
to a personal account disables them.
"""

from collections.abc import AsyncIterator
from datetime import date
from typing import Any

import pytest
from fastmcp import Client
from pydantic_settings import BaseSettings, SettingsConfigDict

from yazio_mcp.config import Settings
from yazio_mcp.server import mcp

pytestmark = pytest.mark.live


class LiveSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="YAZIO_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    test_account: str = ""


class Yazio:
    """Call the MCP tools and return their structured result."""

    def __init__(self, client: Client[Any]) -> None:
        self._client = client

    async def call(self, tool: str, /, **arguments: Any) -> Any:
        result = await self._client.call_tool(tool, arguments)
        content = result.structured_content
        assert content is not None
        return content["result"] if set(content) == {"result"} else content

    async def find_product(self, query: str, base_unit: str) -> dict[str, Any]:
        """Return a product in this unit that has at least one named serving."""
        for hit in await self.call("search_products", query=query):
            if hit["base_unit"] == base_unit:
                product = await self.call("get_product", product_id=hit["product_id"])
                if product["servings"]:
                    return {**product, "product_id": hit["product_id"]}
        pytest.fail(f"no product in {base_unit} with a serving for {query!r}")


@pytest.fixture
async def yazio() -> AsyncIterator[Yazio]:
    async with Client(mcp) as client:
        yield Yazio(client)


@pytest.fixture
def declared_test_account() -> None:
    username = Settings().username.get_secret_value()  # type: ignore[call-arg]
    if LiveSettings().test_account != username:
        pytest.fail("refusing to write: YAZIO_TEST_ACCOUNT must equal YAZIO_USERNAME")


async def add_read_and_delete(
    yazio: Yazio, tool: str, **arguments: Any
) -> dict[str, Any]:
    """Return the entry as YAZIO stored it, after deleting it."""
    added = await yazio.call(tool, **arguments)
    bucket, entry_id = added["bucket"], added["entry_id"]
    try:
        diary = await yazio.call("get_user_consumed_items", day=added["day"])
        stored: dict[str, Any] = next(
            entry for entry in diary[bucket] if entry["id"] == entry_id
        )
    finally:
        await yazio.call(
            "delete_consumed_item", day=added["day"], bucket=bucket, entry_id=entry_id
        )
    return stored


async def test_reads(yazio: Yazio) -> None:
    today = date.today().isoformat()

    profile = await yazio.call("get_user")
    summary = await yazio.call("get_user_daily_summary", day=today)
    diary = await yazio.call("get_user_consumed_items", day=today)
    product = await yazio.find_product("banane", "g")

    assert profile["unit_energy"]
    assert summary["goals"]["energy"] > 0
    assert diary.keys() == {"products", "simple_products", "recipe_portions"}
    assert product["nutrients"]["energy.energy"] > 0


@pytest.mark.usefixtures("declared_test_account")
@pytest.mark.parametrize(
    ("query", "base_unit", "amount", "serving"),
    [("banane", "g", 100, "gram"), ("jus d'orange", "ml", 250, "milliliter")],
)
async def test_log_an_amount(
    yazio: Yazio, query: str, base_unit: str, amount: float, serving: str
) -> None:
    product = await yazio.find_product(query, base_unit)

    stored = await add_read_and_delete(
        yazio,
        "add_consumed_product",
        product_id=product["product_id"],
        daytime="snack",
        amount=amount,
    )

    assert stored["amount"] == amount
    assert stored["serving"] == serving
    assert stored["serving_quantity"] == amount


@pytest.mark.usefixtures("declared_test_account")
async def test_log_servings(yazio: Yazio) -> None:
    product = await yazio.find_product("banane", "g")
    serving = product["servings"][0]

    stored = await add_read_and_delete(
        yazio,
        "add_consumed_product",
        product_id=product["product_id"],
        daytime="breakfast",
        serving=serving["serving"],
        serving_quantity=2,
    )

    assert stored["amount"] == pytest.approx(2 * serving["amount"])
    assert stored["serving"] == serving["serving"]
    assert stored["serving_quantity"] == 2


@pytest.mark.usefixtures("declared_test_account")
async def test_log_a_manual_entry(yazio: Yazio) -> None:
    stored = await add_read_and_delete(
        yazio,
        "add_manual_food_entry",
        name="Live test",
        daytime="dinner",
        energy_kcal=500,
        protein_g=30,
        time="20:15",
    )

    assert stored["name"] == "Live test"
    assert stored["daytime"] == "dinner"
    assert stored["date"].endswith("T20:15:00")
    assert stored["nutrients"]["energy.energy"] == 500
    assert stored["nutrients"]["nutrient.protein"] == 30
