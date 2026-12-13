"""Allow-listed data that MCP tools expose to the language model.

Models in `yazio_mcp.models` accept unknown YAZIO fields. These views do the
opposite: a field is exposed only when it is declared here, so a new private
field returned by YAZIO never reaches the model by default.
"""

from typing import TypeVar

from pydantic import BaseModel, ConfigDict, Field

from yazio_mcp.models.diary import YazioLocalDateTime


class View(BaseModel):
    """Build a view from a response model, dropping undeclared fields."""

    model_config = ConfigDict(
        extra="ignore", from_attributes=True, hide_input_in_errors=True
    )


ViewT = TypeVar("ViewT", bound=View)


def to_view(view: type[ViewT], source: BaseModel) -> ViewT:
    """Copy only the fields declared by `view` from a response model."""
    return view.model_validate(source)


class DietView(View):
    name: str | None = None
    carb_percentage: float | None = None
    fat_percentage: float | None = None
    protein_percentage: float | None = None


class UserProfileView(View):
    """Profile data useful for logging, without identity or body data."""

    sex: str | None = None
    country: str | None = None
    food_database_country: str | None = None
    language: str | None = None
    goal: str | None = None
    unit_energy: str | None = None
    unit_mass: str | None = None
    unit_serving: str | None = None
    diet: DietView | None = None


class NutrientsView(View):
    energy: float | None = None
    carbohydrate: float | None = None
    fat: float | None = None
    protein: float | None = None


class DailyGoalsView(NutrientsView):
    water: float | None = None
    steps: float | None = None


class MealView(View):
    energy_goal: float | None = None
    nutrients: NutrientsView | None = None


class MealsView(View):
    breakfast: MealView | None = None
    lunch: MealView | None = None
    dinner: MealView | None = None
    snack: MealView | None = None


class UnitsView(View):
    unit_mass: str | None = None
    unit_energy: str | None = None
    unit_serving: str | None = None


class DailySummaryView(View):
    """Daily nutrition, without the weight and profile data YAZIO embeds."""

    activity_energy: float | None = None
    steps: float | None = None
    water_intake: float | None = None
    goals: DailyGoalsView | None = None
    units: UnitsView | None = None
    meals: MealsView | None = None


class ConsumedProductView(View):
    id: str | None = None
    product_id: str | None = None
    amount: float | None = None
    serving: str | None = None
    serving_quantity: float | None = None
    daytime: str | None = None
    date: YazioLocalDateTime | None = None


class SimpleProductView(View):
    id: str | None = None
    name: str | None = None
    nutrients: dict[str, float | None] | None = None
    daytime: str | None = None
    date: YazioLocalDateTime | None = None


class RecipePortionView(View):
    id: str | None = None
    recipe_id: str | None = None
    portion_count: float | None = None
    daytime: str | None = None
    date: YazioLocalDateTime | None = None


class ConsumedItemsView(View):
    products: list[ConsumedProductView] = Field(default_factory=list)
    simple_products: list[SimpleProductView] = Field(default_factory=list)
    recipe_portions: list[RecipePortionView] = Field(default_factory=list)


class ServingView(View):
    serving: str | None = None
    amount: float | None = None


class ProductView(View):
    """Product details; nutrient values are per one base unit."""

    name: str | None = None
    producer: str | None = None
    category: str | None = None
    base_unit: str | None = None
    is_verified: bool | None = None
    nutrients: dict[str, float] = Field(default_factory=dict)
    servings: list[ServingView] = Field(default_factory=list)


class ProductSearchResultView(View):
    """Search result; nutrient values are per one base unit."""

    product_id: str | None = None
    name: str | None = None
    producer: str | None = None
    base_unit: str | None = None
    is_verified: bool | None = None
    serving: str | None = None
    serving_quantity: float | None = None
    amount: float | None = None
    nutrients: dict[str, float] = Field(default_factory=dict)
