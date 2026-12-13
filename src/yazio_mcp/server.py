"""FastMCP application and command-line entry point."""

import argparse
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import date
from datetime import time as clock_time
from typing import Annotated, Any

from fastmcp import FastMCP
from pydantic import Field, ValidationError
from starlette.requests import Request
from starlette.responses import JSONResponse

from yazio_mcp.adapters import YazioHttpClient
from yazio_mcp.config import ServerSettings, Settings
from yazio_mcp.errors import YazioConfigurationError
from yazio_mcp.models import ConsumedItemBucket, Daytime, DiaryMutationResult
from yazio_mcp.ports import YazioGateway
from yazio_mcp.services import DiaryService, ProductService
from yazio_mcp.views import (
    ConsumedItemsView,
    DailySummaryView,
    ProductSearchResultView,
    ProductView,
    UserProfileView,
    to_view,
)

MCP_HOST = "127.0.0.1"
MCP_PORT = 8000
MCP_PATH = "/mcp"
WRITE_TAG = "write"

# Rules that span several tools. Anything about one tool belongs in its docstring.
INSTRUCTIONS = """\
Read and log meals in the user's YAZIO food diary.

- Log only what the user says they actually ate or drank.
- Search for the product before logging it. Never invent a product id or
  nutrition values; estimate only if the user agrees.
- If the food, quantity or meal is missing or ambiguous, ask one short question
  before logging.
- Use today unless the user gives another day.
- Say an entry was logged or deleted only after the tool confirms it.
- If a write fails or times out, it may still have been saved: read the diary for
  that day before trying again.
"""

LocalDay = Annotated[
    date | None, Field(description="Local day, YYYY-MM-DD. Defaults to today.")
]
LocalTime = Annotated[
    str | None,
    Field(
        pattern=r"^([01]\d|2[0-3]):[0-5]\d$",
        description="Local time, HH:MM. Defaults to now.",
    ),
]
Grams = Annotated[
    float | None, Field(ge=0, description="Total grams eaten. Omit if unknown.")
]

_gateway: YazioGateway | None = None
_product_service: ProductService | None = None


def get_health() -> dict[str, str]:
    """Return local process health without contacting YAZIO."""
    return {"status": "ok", "service": "yazio-mcp"}


def _load_settings() -> Settings:
    """Load credentials, naming any faulty variable without echoing its value."""
    try:
        # Required fields are supplied by pydantic-settings environment sources.
        return Settings()  # type: ignore[call-arg]
    except ValidationError as error:
        variables = [f"YAZIO_{item['loc'][0]}".upper() for item in error.errors()]
    raise YazioConfigurationError(variables)


def _get_gateway() -> YazioGateway:
    """Create the shared adapter only when a YAZIO tool is first called."""
    global _gateway
    if _gateway is None:
        _gateway = YazioHttpClient(_load_settings())
    return _gateway


def _get_product_service() -> ProductService:
    """Keep one instance, because it caches what search needs from the profile."""
    global _product_service
    if _product_service is None:
        _product_service = ProductService(_get_gateway())
    return _product_service


def _parse_time(value: str | None) -> clock_time | None:
    return None if value is None else clock_time.fromisoformat(value)


@asynccontextmanager
async def _lifespan(_server: FastMCP[Any]) -> AsyncGenerator[dict[str, object], None]:
    """Close a lazily created HTTP pool when FastMCP shuts down."""
    global _gateway, _product_service
    try:
        yield {}
    finally:
        _product_service = None
        if isinstance(_gateway, YazioHttpClient):
            await _gateway.aclose()
            _gateway = None


mcp = FastMCP("YAZIO MCP", instructions=INSTRUCTIONS, lifespan=_lifespan)


@mcp.tool(annotations={"readOnlyHint": True})
async def health_check() -> dict[str, str]:
    """Check that the MCP server is running; this does not contact YAZIO."""
    return get_health()


@mcp.tool(annotations={"readOnlyHint": True})
async def get_user() -> UserProfileView:
    """Get the YAZIO goal, units, diet and language; no identity or body data."""
    return to_view(UserProfileView, await _get_gateway().get_user())


@mcp.tool(annotations={"readOnlyHint": True})
async def get_user_daily_summary(day: date) -> DailySummaryView:
    """Get the observed nutrition summary for one local calendar day."""
    summary = await DiaryService(_get_gateway()).get_daily_summary(day)
    return to_view(DailySummaryView, summary)


@mcp.tool(annotations={"readOnlyHint": True})
async def get_user_consumed_items(day: date) -> ConsumedItemsView:
    """Get products, simple products and recipe portions logged for one day."""
    items = await DiaryService(_get_gateway()).get_consumed_items(day)
    return to_view(ConsumedItemsView, items)


@mcp.tool(annotations={"readOnlyHint": True})
async def search_products(
    query: Annotated[str, Field(min_length=1)],
) -> list[ProductSearchResultView]:
    """Search YAZIO products by name or barcode, in the user's own country.

    Nutrients are per one base unit (gram or millilitre), not per 100.
    """
    results = await _get_product_service().search(query)
    return [to_view(ProductSearchResultView, result) for result in results]


@mcp.tool(annotations={"readOnlyHint": True})
async def get_product(product_id: str) -> ProductView:
    """Get one product's servings and its nutrients per one base unit."""
    return to_view(ProductView, await _get_gateway().get_product(product_id))


@mcp.tool(
    tags={WRITE_TAG},
    annotations={
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
)
async def add_consumed_product(
    product_id: Annotated[str, Field(min_length=1)],
    daytime: Daytime,
    amount: Annotated[
        float | None,
        Field(gt=0, description="Total eaten in the base unit (grams or millilitres)."),
    ] = None,
    serving: Annotated[
        str | None, Field(description="Serving name listed by get_product.")
    ] = None,
    serving_quantity: Annotated[
        float | None, Field(gt=0, description="Number of servings. Defaults to 1.")
    ] = None,
    day: LocalDay = None,
    time: LocalTime = None,
) -> DiaryMutationResult:
    """Log a YAZIO product, giving either `amount` or `serving`, never both."""
    return await DiaryService(_get_gateway()).add_consumed_product(
        product_id=product_id,
        daytime=daytime,
        amount=amount,
        serving=serving,
        serving_quantity=serving_quantity,
        day=day,
        at=_parse_time(time),
    )


@mcp.tool(
    tags={WRITE_TAG},
    annotations={
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
)
async def add_manual_food_entry(
    name: Annotated[str, Field(min_length=1)],
    daytime: Daytime,
    energy_kcal: Annotated[float, Field(ge=0, description="Total kcal eaten.")],
    protein_g: Grams = None,
    carbohydrate_g: Grams = None,
    fat_g: Grams = None,
    day: LocalDay = None,
    time: LocalTime = None,
) -> DiaryMutationResult:
    """Log calories and macros directly, for food with no YAZIO product.

    Values are totals for what was eaten. If you estimated them, tell the user
    before logging.
    """
    return await DiaryService(_get_gateway()).add_manual_food_entry(
        name=name,
        daytime=daytime,
        energy=energy_kcal,
        protein=protein_g,
        carbohydrate=carbohydrate_g,
        fat=fat_g,
        day=day,
        at=_parse_time(time),
    )


@mcp.tool(
    tags={WRITE_TAG},
    annotations={
        "readOnlyHint": False,
        "destructiveHint": True,
        "idempotentHint": False,
        "openWorldHint": True,
    },
)
async def delete_consumed_item(
    day: date,
    bucket: ConsumedItemBucket,
    entry_id: Annotated[str, Field(min_length=1)],
) -> DiaryMutationResult:
    """Delete one known diary entry and verify its absence for the given day."""
    return await DiaryService(_get_gateway()).delete_consumed_item(
        day=day,
        bucket=bucket,
        entry_id=entry_id,
    )


@mcp.custom_route("/health", methods=["GET"])
async def health_route(_request: Request) -> JSONResponse:
    """Expose a conventional HTTP health endpoint for deployment probes."""
    return JSONResponse(get_health())


def main() -> None:
    """Run the MCP server over stdio, or over local Streamable HTTP."""
    parser = argparse.ArgumentParser(description="Run the YAZIO MCP server")
    parser.add_argument("--transport", choices=["stdio", "http"], default="stdio")
    parser.add_argument("--host", default=MCP_HOST, help="HTTP transport only")
    parser.add_argument("--port", default=MCP_PORT, type=int, help="HTTP only")
    parser.add_argument("--path", default=MCP_PATH, help="HTTP transport only")
    args = parser.parse_args()

    if ServerSettings().read_only:
        mcp.disable(tags={WRITE_TAG})

    if args.transport == "http":
        mcp.run(transport="http", host=args.host, port=args.port, path=args.path)
    else:
        # stdout carries the protocol: anything else printed there breaks it.
        mcp.run(transport="stdio", show_banner=False)


if __name__ == "__main__":
    main()
