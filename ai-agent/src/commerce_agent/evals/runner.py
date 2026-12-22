"""离线评测运行器与 CLI。"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from commerce_agent.evals.scenarios import EvalScenario, builtin_scenarios


@dataclass(frozen=True, slots=True)
class EvalResult:
    name: str
    category: str
    passed: bool
    detail: str


def run_evals(scenarios: Iterable[EvalScenario] | None = None) -> list[EvalResult]:
    selected = list(scenarios) if scenarios is not None else list(builtin_scenarios())
    results: list[EvalResult] = []
    for scenario in selected:
        try:
            scenario.run()
        except Exception as exc:  # noqa: BLE001 - 评测必须汇总所有失败场景
            results.append(
                EvalResult(
                    name=scenario.name,
                    category=scenario.category,
                    passed=False,
                    detail=f"{type(exc).__name__}: {exc}",
                )
            )
        else:
            results.append(
                EvalResult(
                    name=scenario.name,
                    category=scenario.category,
                    passed=True,
                    detail="",
                )
            )
    return results


def main() -> int:
    results = run_evals()
    for result in results:
        status = "PASS" if result.passed else "FAIL"
        suffix = f" - {result.detail}" if result.detail else ""
        print(f"{status} {result.name} [{result.category}]{suffix}")
    failed = [result for result in results if not result.passed]
    print(f"{len(results) - len(failed)}/{len(results)} scenarios passed")
    return 1 if failed else 0
