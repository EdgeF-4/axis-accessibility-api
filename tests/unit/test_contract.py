"""Published extractor conformance contract."""

from __future__ import annotations

import pytest

from axis.contract import _main, evaluate_contract


@pytest.mark.asyncio
async def test_published_demo_contract_passes() -> None:
    version, case_count, failures = await evaluate_contract()
    assert version == "1.0.0"
    assert case_count == 12
    assert failures == ()


@pytest.mark.asyncio
async def test_contract_cli_reports_measurable_result(capsys: pytest.CaptureFixture[str]) -> None:
    assert await _main() == 0
    output = capsys.readouterr().out
    assert "demo_contract=passed" in output
    assert "cases=12" in output
    assert "supported_attributes=8" in output
