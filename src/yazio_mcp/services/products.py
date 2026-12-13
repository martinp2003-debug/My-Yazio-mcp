"""Product use cases independent from HTTP and FastMCP."""

from typing import NamedTuple

from yazio_mcp.errors import YazioIncompleteProfileError
from yazio_mcp.models import ProductSearchResult
from yazio_mcp.ports import YazioGateway


class _SearchContext(NamedTuple):
    sex: str
    country: str
    locale: str | None


class ProductService:
    """Search products with the account details YAZIO requires.

    The details are cached, so keep one instance per account. They are sent to
    YAZIO but never returned.
    """

    def __init__(self, gateway: YazioGateway) -> None:
        self._gateway = gateway
        self._context: _SearchContext | None = None

    async def search(self, query: str) -> list[ProductSearchResult]:
        """Search the food database of the user's own country."""
        context = await self._get_context()
        return await self._gateway.search_products(
            query,
            sex=context.sex,
            countries=context.country,
            locales=context.locale,
        )

    async def _get_context(self) -> _SearchContext:
        if self._context is None:
            profile = await self._gateway.get_user()
            country = profile.food_database_country or profile.country
            if not country:
                raise YazioIncompleteProfileError()
            country = country.upper()
            self._context = _SearchContext(
                # Search rejects a blank value; these are the two observed ones.
                sex="female" if profile.sex == "female" else "male",
                country=country,
                locale=f"{profile.language}-{country}" if profile.language else None,
            )
        return self._context
