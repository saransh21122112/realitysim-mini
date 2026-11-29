from pydantic import BaseModel, ConfigDict, Field


class CriteriaIn(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    proportion_half_width: float = Field(0.01, gt=0, le=0.2)
    relative_half_width: float = Field(0.01, gt=0, le=0.2)
    stability: float = Field(0.01, gt=0, le=0.2)


class EventIn(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    t: float = Field(ge=0)
    type: str = Field(max_length=60)
    value: float


class LiveLoad(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario_id: str
    params: dict = Field(default_factory=dict)
    preset: str | None = None
    strategy: str | None = None
    knobs: dict[str, float] | None = None
    seed: int = Field(42, ge=0, le=2**31 - 1)
    run: int = Field(0, ge=0, le=99_999)
    events: list[EventIn] = Field(default_factory=list, max_length=50)


class CommandIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=3, max_length=1000)


class ExperimentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario_id: str
    name: str = Field("", max_length=120)
    params: dict = Field(default_factory=dict)
    strategies: list[str] | None = None
    preset: str | None = None
    seed: int = Field(42, ge=0, le=2**31 - 1)
    max_runs: int = Field(10_000, ge=100, le=100_000)
    tune: bool = False
    tune_trials: int = Field(20, ge=5, le=60)
    criteria: CriteriaIn = Field(default_factory=CriteriaIn)
    events: list[EventIn] = Field(default_factory=list, max_length=50)
    parent_id: str | None = Field(None, max_length=32)  # set for branches
    branch: str = Field("", max_length=60)
