"""Skill protocol + registry.

A skill is a versioned, named, profile-tagged callable that consumes a
`SkillContext` and returns a `SkillResult`. The orchestrator pipes
`result.outputs` of stage N into `context.inputs` of stage N+1. Skills do not
import each other; they only see the context. That is what makes them
swappable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Optional, Protocol, runtime_checkable


@dataclass
class SkillContext:
    """Everything a skill needs at runtime.

    `inputs`  — output of the prior skill (or the initial payload)
    `state`   — long-lived bag the orchestrator keeps across stages (e.g. the DB session)
    `meta`    — provenance carried through the pipeline (space id, source hash, etc.)
    """

    inputs: dict[str, Any] = field(default_factory=dict)
    state: dict[str, Any] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class SkillResult:
    ok: bool
    outputs: dict[str, Any] = field(default_factory=dict)
    receipts: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


@runtime_checkable
class Skill(Protocol):
    name: str
    version: str
    profile_tags: tuple[str, ...]  # e.g. ("edge",) or ("main",) or ("edge", "main")

    def run(self, ctx: SkillContext) -> SkillResult: ...


class SkillRegistry:
    def __init__(self) -> None:
        self._skills: dict[str, Skill] = {}

    def register(self, skill: Skill) -> Skill:
        if skill.name in self._skills:
            raise ValueError(f"skill already registered: {skill.name}")
        self._skills[skill.name] = skill
        return skill

    def get(self, name: str) -> Skill:
        if name not in self._skills:
            raise KeyError(f"unknown skill: {name}")
        return self._skills[name]

    def for_profile(self, profile: str) -> list[Skill]:
        return [s for s in self._skills.values() if profile in s.profile_tags]

    def list(self) -> list[dict[str, Any]]:
        return [
            {"name": s.name, "version": s.version, "profile_tags": list(s.profile_tags)}
            for s in self._skills.values()
        ]


registry = SkillRegistry()


def register(cls: type) -> type:
    """Class decorator: instantiate + register, return the class."""
    inst = cls()
    registry.register(inst)
    return cls


def call(name: str, ctx: SkillContext) -> SkillResult:
    return registry.get(name).run(ctx)


__all__ = [
    "Skill",
    "SkillContext",
    "SkillResult",
    "SkillRegistry",
    "registry",
    "register",
    "call",
]
