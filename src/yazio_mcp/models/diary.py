"""Food diary and daily summary response models."""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema, field_validator

from yazio_mcp.models.base import YazioResponseModel

YazioLocalDateTime = Annotated[
    datetime,
    WithJsonSchema(
        {
            "type": "string",
            "description": (
                "Local timestamp observed from YAZIO; a timezone offset may be absent."
            ),
        },
        mode="serialization",
    ),
]

ConsumedItemBucket = Literal["products", "simple_products", "recipe_portions"]
Daytime = Literal["breakfast", "lunch", "dinner", "snack"]
LocalTimestamp = Annotated[
    str,
    Field(
        pattern=r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}$",
        description="Local YAZIO time as YYYY-MM-DDTHH:MM:SS; no timezone offset.",
    ),
]


class DiaryEntryWrite(BaseModel):
    """Fields shared by every entry written to the diary."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    id: str = Field(min_length=1)
    daytime: Daytime
    consumed_at: LocalTimestamp

    @field_validator("consumed_at")
    @classmethod
    def normalize_consumed_at(cls, value: str) -> str:
        """Normalize the accepted MCP separator to the observed YAZIO format."""
        normalized = value.replace("T", " ")
        datetime.strptime(normalized, "%Y-%m-%d %H:%M:%S")
        return normalized

    @property
    def day(self) -> date:
        """Return the local calendar day used for write verification."""
        return date.fromisoformat(self.consumed_at[:10])


class ConsumedProductWrite(DiaryEntryWrite):
    """Exact product payload written inside the consumed-items envelope."""

    product_id: str = Field(min_length=1)
    amount: float = Field(gt=0)
    serving: str | None = None
    serving_quantity: float | None = Field(default=None, gt=0)

    def to_yazio_payload(self) -> dict[str, str | float | None]:
        """Serialize only fields observed in YAZIO product diary writes."""
        return {
            "id": self.id,
            "serving": self.serving,
            "amount": self.amount,
            "daytime": self.daytime,
            "date": self.consumed_at,
            "product_id": self.product_id,
            "serving_quantity": self.serving_quantity,
        }


class SimpleProductWrite(DiaryEntryWrite):
    """Quick entry holding the totals eaten, with no product behind it."""

    name: str = Field(min_length=1)
    energy: float = Field(ge=0)
    carbohydrate: float | None = Field(default=None, ge=0)
    fat: float | None = Field(default=None, ge=0)
    protein: float | None = Field(default=None, ge=0)

    def to_yazio_payload(self) -> dict[str, str | dict[str, float]]:
        """Serialize known nutrients only: an unknown macro is not zero."""
        nutrients = {
            "energy.energy": self.energy,
            "nutrient.carb": self.carbohydrate,
            "nutrient.fat": self.fat,
            "nutrient.protein": self.protein,
        }
        return {
            "id": self.id,
            "name": self.name,
            "daytime": self.daytime,
            "date": self.consumed_at,
            "nutrients": {
                key: value for key, value in nutrients.items() if value is not None
            },
        }


class DiaryMutationResult(BaseModel):
    """Result returned only after a diary mutation has been read back."""

    model_config = ConfigDict(extra="forbid")

    entry_id: str
    day: date
    bucket: ConsumedItemBucket
    verified: Literal[True] = True


class ConsumedProduct(YazioResponseModel):
    """A product consumption returned by the diary endpoint."""

    id: str | None = None
    serving: str | None = None
    amount: float | None = None
    daytime: str | None = None
    date: YazioLocalDateTime | None = None
    type: str | None = None
    product_id: str | None = None
    serving_quantity: float | None = None


class SimpleProduct(YazioResponseModel):
    """A quick entry: a name and the nutrient totals actually eaten."""

    id: str | None = None
    name: str | None = None
    date: YazioLocalDateTime | None = None
    daytime: str | None = None
    nutrients: dict[str, float | None] | None = None


class ConsumedRecipePortion(YazioResponseModel):
    """A consumed portion of a recipe."""

    id: str | None = None
    date: YazioLocalDateTime | None = None
    daytime: str | None = None
    type: str | None = None
    recipe_id: str | None = None
    portion_count: float | None = None


class ConsumedItems(YazioResponseModel):
    """The three independently typed diary buckets."""

    products: list[ConsumedProduct] = Field(default_factory=list)
    simple_products: list[SimpleProduct] = Field(default_factory=list)
    recipe_portions: list[ConsumedRecipePortion] = Field(default_factory=list)


class NutrientSummary(YazioResponseModel):
    """Energy and macro values keyed as observed by YAZIO."""

    energy: float | None = Field(default=None, alias="energy.energy")
    carbohydrate: float | None = Field(default=None, alias="nutrient.carb")
    fat: float | None = Field(default=None, alias="nutrient.fat")
    protein: float | None = Field(default=None, alias="nutrient.protein")


class DailyGoals(NutrientSummary):
    """Daily goals embedded in the summary widget."""

    water: float | None = None
    steps: float | None = Field(default=None, alias="activity.step")
    weight: float | None = Field(default=None, alias="bodyvalue.weight")


class MealSummary(YazioResponseModel):
    """Energy goal and consumed nutrients for one meal."""

    energy_goal: float | None = None
    nutrients: NutrientSummary | None = None


class DailySummaryUnits(YazioResponseModel):
    """Units reported by the daily summary."""

    unit_mass: str | None = None
    unit_energy: str | None = None
    unit_serving: str | None = None
    unit_length: str | None = None


class DailySummaryMeals(YazioResponseModel):
    """Known meal slots in a daily summary."""

    breakfast: MealSummary | None = None
    lunch: MealSummary | None = None
    dinner: MealSummary | None = None
    snack: MealSummary | None = None


class DailySummaryUser(YazioResponseModel):
    """User values embedded in a daily summary."""

    start_weight: float | None = Field(default=None, repr=False)
    current_weight: float | None = Field(default=None, repr=False)
    goal: str | None = Field(default=None, repr=False)
    sex: str | None = Field(default=None, repr=False)


class DailySummary(YazioResponseModel):
    """Daily summary widget response."""

    activity_energy: float | None = None
    consume_activity_energy: bool | None = None
    steps: float | None = None
    water_intake: float | None = None
    goals: DailyGoals | None = None
    units: DailySummaryUnits | None = None
    meals: DailySummaryMeals | None = None
    user: DailySummaryUser | None = Field(default=None, repr=False)
    active_fasting_countdown_template_key: dict[str, object] | None = None
