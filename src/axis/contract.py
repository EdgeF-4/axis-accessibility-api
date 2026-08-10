"""Executable conformance check for the bounded local extraction contract."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from importlib.resources import files
from typing import TypedDict, cast

from axis.db.models.enums import ValueType
from axis.extraction.demo import DEMO_ATTRIBUTE_KEYS, DemoExtractor
from axis.extraction.provider import TaxonomyAttributeSpec, TaxonomySnapshot


class _RawCase(TypedDict):
    id: str
    text: str
    expected: list[str]


class _RawContract(TypedDict):
    contract_version: str
    cases: list[_RawCase]


@dataclass(frozen=True, slots=True)
class ContractFailure:
    case_id: str
    expected: tuple[str, ...]
    actual: tuple[str, ...]


def _load_contract() -> _RawContract:
    path = files("axis.seed").joinpath("demo_contract_v1.json")
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not isinstance(raw.get("cases"), list):
        raise ValueError(
            "demo contract is malformed. Next: restore src/axis/seed/demo_contract_v1.json."
        )
    return cast("_RawContract", raw)


def _taxonomy() -> TaxonomySnapshot:
    return TaxonomySnapshot(
        version="demo-contract-v1",
        attributes=tuple(
            TaxonomyAttributeSpec(
                key=key,
                value_type=ValueType.BOOL,
                label=key,
                unit=None,
                category_key="contract",
            )
            for key in DEMO_ATTRIBUTE_KEYS
        ),
    )


async def evaluate_contract() -> tuple[str, int, tuple[ContractFailure, ...]]:
    """Run every published example through the exact default extractor."""
    contract = _load_contract()
    extractor = DemoExtractor()
    taxonomy = _taxonomy()
    failures: list[ContractFailure] = []
    cases = contract["cases"]
    for case in cases:
        result = await extractor.extract(text=case["text"], taxonomy=taxonomy)
        actual = tuple(candidate.attribute_key for candidate in result.candidates)
        expected = tuple(case["expected"])
        if actual != expected:
            failures.append(ContractFailure(case_id=case["id"], expected=expected, actual=actual))
    return contract["contract_version"], len(cases), tuple(failures)


async def _main() -> int:
    version, case_count, failures = await evaluate_contract()
    if failures:
        for failure in failures:
            print(
                f"case={failure.case_id} expected={failure.expected} actual={failure.actual}. "
                "Next: fix the extractor or correct the published contract."
            )
        return 1
    print(
        f"demo_contract=passed version={version} cases={case_count} "
        f"supported_attributes={len(DEMO_ATTRIBUTE_KEYS)}"
    )
    return 0


def main() -> None:
    """CLI entry point."""
    raise SystemExit(asyncio.run(_main()))


if __name__ == "__main__":
    main()
