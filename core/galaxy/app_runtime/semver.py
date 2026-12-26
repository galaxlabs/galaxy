"""Small SemVer and conjunction-only version constraint implementation."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import total_ordering


class VersionError(ValueError):
    """Raised for invalid semantic versions or constraints."""


_SEMVER = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$"
)
_CONSTRAINT = re.compile(r"^(==|>=|>|<=|<)\s*(\S+)$")


@total_ordering
@dataclass(frozen=True)
class SemVer:
    major: int
    minor: int
    patch: int
    prerelease: tuple[str, ...] = ()
    build: tuple[str, ...] = ()

    @classmethod
    def parse(cls, value: str) -> SemVer:
        if not isinstance(value, str) or not (match := _SEMVER.fullmatch(value)):
            raise VersionError(f"invalid semantic version {value!r}")
        prerelease = tuple(match.group(4).split(".")) if match.group(4) else ()
        for identifier in prerelease:
            if identifier.isdigit() and len(identifier) > 1 and identifier.startswith("0"):
                raise VersionError(f"invalid semantic version {value!r}")
        build = tuple(match.group(5).split(".")) if match.group(5) else ()
        return cls(int(match.group(1)), int(match.group(2)), int(match.group(3)), prerelease, build)

    def __str__(self) -> str:
        value = f"{self.major}.{self.minor}.{self.patch}"
        if self.prerelease:
            value += "-" + ".".join(self.prerelease)
        if self.build:
            value += "+" + ".".join(self.build)
        return value

    def _precedence(self) -> tuple[int, int, int, tuple[tuple[int, int | str], ...]]:
        if not self.prerelease:
            pre = ((2, ""),)
        else:
            pre = tuple((0, int(item)) if item.isdigit() else (1, item) for item in self.prerelease)
        return self.major, self.minor, self.patch, pre

    def __eq__(self, other: object) -> bool:
        return isinstance(other, SemVer) and self._precedence() == other._precedence()

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, SemVer):
            return NotImplemented
        return self._precedence() < other._precedence()


@dataclass(frozen=True)
class VersionConstraint:
    clauses: tuple[tuple[str, SemVer], ...]

    @classmethod
    def parse(cls, value: str) -> VersionConstraint:
        if not isinstance(value, str) or not value.strip():
            raise VersionError("version constraint must not be empty")
        clauses = []
        for raw_clause in value.split(","):
            clause = raw_clause.strip()
            match = _CONSTRAINT.fullmatch(clause)
            if not match:
                raise VersionError(f"invalid version constraint clause {clause!r}")
            clauses.append((match.group(1), SemVer.parse(match.group(2))))
        return cls(tuple(clauses))

    def matches(self, version: str | SemVer) -> bool:
        candidate = SemVer.parse(version) if isinstance(version, str) else version
        comparisons = {
            "==": lambda expected: candidate == expected,
            ">=": lambda expected: candidate >= expected,
            ">": lambda expected: candidate > expected,
            "<=": lambda expected: candidate <= expected,
            "<": lambda expected: candidate < expected,
        }
        return all(comparisons[operator](expected) for operator, expected in self.clauses)
