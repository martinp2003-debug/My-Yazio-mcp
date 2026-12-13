from typing import Any
from unittest.mock import AsyncMock

import pytest

from yazio_mcp.errors import YazioIncompleteProfileError
from yazio_mcp.models import UserProfile
from yazio_mcp.services import ProductService


def make_gateway(**profile: Any) -> AsyncMock:
    gateway = AsyncMock()
    gateway.get_user.return_value = UserProfile(**profile)
    gateway.search_products.return_value = []
    return gateway


async def test_search_reads_the_profile_once_and_prefers_the_food_country() -> None:
    gateway = make_gateway(
        sex="female", country="FR", food_database_country="de", language="fr"
    )
    service = ProductService(gateway)

    await service.search("banana")
    await service.search("rice")

    gateway.get_user.assert_awaited_once()
    gateway.search_products.assert_awaited_with(
        "rice", sex="female", countries="DE", locales="fr-DE"
    )


async def test_search_falls_back_when_optional_details_are_missing() -> None:
    gateway = make_gateway(country="FR")

    await ProductService(gateway).search("banana")

    gateway.search_products.assert_awaited_once_with(
        "banana", sex="male", countries="FR", locales=None
    )


async def test_search_needs_a_country() -> None:
    gateway = make_gateway(sex="male")

    with pytest.raises(YazioIncompleteProfileError):
        await ProductService(gateway).search("banana")

    gateway.search_products.assert_not_awaited()
