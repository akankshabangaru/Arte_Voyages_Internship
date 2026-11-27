"""The experience catalogue: one checked format, loaded from catalogue.toml.

Every label in the catalogue must be one the UC 2.2 extractor can produce, so a suggestion
can always be traced back to a value found in the enquiry.
"""

from __future__ import annotations

import tomllib
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.uc2_extractor import lexicon as lx

from .places import PARENTS

CATALOGUE_FILE = Path(__file__).with_name("catalogue.toml")
ANY = "any"


class Experience(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[a-z0-9-]+$")
    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    occasions: list[str] = Field(min_length=1)
    places: list[str] = Field(min_length=1)
    interests: list[str] = Field(default_factory=list)
    accommodation: list[str] = Field(default_factory=list)
    adults_only: bool
    on_the_day: bool

    @field_validator("occasions")
    @classmethod
    def _known_occasions(cls, v: list[str]) -> list[str]:
        for o in v:
            if o != ANY and o not in lx.OCCASIONS:
                raise ValueError(f"unknown occasion {o!r}")
        if ANY in v and len(v) > 1:
            raise ValueError("'any' cannot be combined with other occasions")
        return v

    @field_validator("places")
    @classmethod
    def _known_places(cls, v: list[str]) -> list[str]:
        for p in v:
            if p not in lx.DESTINATIONS or p not in PARENTS:
                raise ValueError(f"unknown place {p!r}")
        return v

    @field_validator("interests")
    @classmethod
    def _known_interests(cls, v: list[str]) -> list[str]:
        for i in v:
            if i not in lx.INTERESTS:
                raise ValueError(f"unknown interest {i!r}")
        return v

    @field_validator("accommodation")
    @classmethod
    def _known_accommodation(cls, v: list[str]) -> list[str]:
        for a in v:
            if a not in lx.ACCOMMODATION:
                raise ValueError(f"unknown accommodation {a!r}")
        return v


class Catalogue(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    placeholder: bool
    experience: list[Experience] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_ids(self) -> "Catalogue":
        ids = [e.id for e in self.experience]
        if len(ids) != len(set(ids)):
            raise ValueError("experience ids must be unique")
        return self


def load_catalogue(path: Path = CATALOGUE_FILE) -> Catalogue:
    with open(path, "rb") as f:
        return Catalogue.model_validate(tomllib.load(f))


@lru_cache(maxsize=1)
def default_catalogue() -> Catalogue:
    return load_catalogue()
