"""Configuration validation: model identities and prices are data, not code."""
from decimal import Decimal
from pathlib import Path
from typing import Literal
import os

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

Operation = Literal["extraction", "planning"]
ProviderKind = Literal["local", "hosted"]


class ConfigModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ProviderConfig(ConfigModel):
    kind: ProviderKind
    approved_for_real_data: bool = False
    base_url_env: str | None = None
    key_env: str | None = None


class ModelCandidate(ConfigModel):
    id: str = Field(min_length=1, max_length=160)
    provider: str = Field(min_length=1, max_length=80)
    inr_in: Decimal = Field(ge=0, le=1_000_000, decimal_places=6)
    inr_out: Decimal = Field(ge=0, le=1_000_000, decimal_places=6)
    escalation_only: bool = False

    @property
    def paid(self) -> bool:
        return bool(self.inr_in or self.inr_out)


class ModelRoute(ConfigModel):
    primary: str | None = None
    fallbacks: list[str] = Field(default_factory=list, max_length=2)


class LLMConfig(ConfigModel):
    candidates: list[ModelCandidate] = Field(max_length=32)
    extraction: ModelRoute
    planning: ModelRoute


class Limits(ConfigModel):
    monthly_inr: Decimal = Field(default=Decimal(0), ge=0, le=100_000, decimal_places=6)
    max_retries: int = Field(default=1, ge=0, le=1)
    timeout_seconds: float = Field(default=60, gt=0, le=120)


class ModelConfig(ConfigModel):
    providers: dict[str, ProviderConfig]
    llm: LLMConfig
    limits: Limits
    # Speech config remains untouched and is not used by the text gateway.
    stt: dict | None = None
    prices_checked: str | None = None

    @model_validator(mode="after")
    def validate_routes(self):
        candidates = {c.id: c for c in self.llm.candidates}
        if len(candidates) != len(self.llm.candidates):
            raise ValueError("Duplicate model ID")
        for candidate in candidates.values():
            if candidate.provider not in self.providers:
                raise ValueError("Unknown provider")
        for route in (self.llm.extraction, self.llm.planning):
            if route.primary is None and route.fallbacks:
                raise ValueError("Fallbacks require a primary model")
            ids = ([route.primary] if route.primary else []) + route.fallbacks
            if len(set(ids)) != len(ids) or any(i not in candidates for i in ids):
                raise ValueError("Invalid model route")
            if route.primary and candidates[route.primary].escalation_only:
                raise ValueError("Escalation-only model cannot be primary")
        return self

    def route(self, operation: Operation) -> list[ModelCandidate]:
        route = getattr(self.llm, operation)
        candidates = {c.id: c for c in self.llm.candidates}
        return [candidates[i] for i in ([route.primary] + route.fallbacks if route.primary else [])]


def load_model_config(path: str | Path | None = None) -> ModelConfig:
    if not path:
        path = os.environ.get("PB_MODELS_CONFIG", "").strip() or None
    if not path:
        root = next((parent / "config" for parent in Path(__file__).resolve().parents
                     if (parent / "config" / "models.local.yaml").is_file()
                     or (parent / "config" / "models.yaml").is_file()), Path("/config"))
        selected = root / "models.yaml"
        path = selected if selected.exists() else root / "models.local.yaml"
    with Path(path).open(encoding="utf-8") as file:
        return ModelConfig.model_validate(yaml.safe_load(file))
