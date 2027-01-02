"""Compare saved verdicts and decide whether a critical regression blocks release."""

from dataclasses import dataclass, field

from evalkit.schema import Run


@dataclass
class PassRate:
    passed: int = 0
    total: int = 0

    def record(self, verdict: bool | None) -> None:
        if verdict is None:
            return

        self.total += 1
        if verdict:
            self.passed += 1

    @property
    def rate(self) -> float | None:
        return self.passed / self.total if self.total else None


@dataclass
class RunPassRates:
    task: PassRate = field(default_factory=PassRate)
    operational: PassRate = field(default_factory=PassRate)
    overall: PassRate = field(default_factory=PassRate)
    by_tag: dict[str, PassRate] = field(default_factory=dict)


def pass_rates(run: Run) -> RunPassRates:
    rates = RunPassRates()

    for result in run.results.values():
        overall = result.overall_passed
        if overall is None:
            raise ValueError(f"Missing verdict for {result.case_id}")

        rates.task.record(result.task_success)
        rates.operational.record(result.operational_compliance)
        rates.overall.record(overall)

        for tag in dict.fromkeys(result.tags):
            if tag not in rates.by_tag:
                rates.by_tag[tag] = PassRate()
            rates.by_tag[tag].record(overall)

    return rates


@dataclass
class RunDiff:
    """Case IDs whose overall verdict changed, in baseline order."""

    regressions: list[str] = field(default_factory=list)
    improvements: list[str] = field(default_factory=list)


def _validate_comparison(baseline: Run, candidate: Run) -> None:
    """Require the same evaluation task and rules on both sides."""
    if baseline.dataset_fingerprint != candidate.dataset_fingerprint:
        raise ValueError("Dataset fingerprints differ")
    if baseline.policy_version != candidate.policy_version:
        raise ValueError("Grading policies differ")
    if baseline.results.keys() != candidate.results.keys():
        raise ValueError("Case IDs differ")
    if not baseline.results:
        raise ValueError("Cannot compare empty runs")


def compare_runs(baseline: Run, candidate: Run) -> RunDiff:
    """Compare by ID without calling the system or graders again.

    A regression is a pass followed by a failure. A case failing in both
    versions still needs attention, but it did not regress.
    """
    _validate_comparison(baseline, candidate)
    diff = RunDiff()
    for case_id, result in baseline.results.items():
        before = result.overall_passed
        after = candidate.results[case_id].overall_passed

        if before is None or after is None:
            raise ValueError(f"Missing verdict for {case_id}")
        if before and not after:
            diff.regressions.append(case_id)
        elif not before and after:
            diff.improvements.append(case_id)

    return diff


@dataclass
class GateDecision:
    """Identify the critical cases responsible for blocking a release."""

    critical_regressions: list[str]

    @property
    def blocked(self) -> bool:
        return bool(self.critical_regressions)


def check_gate(baseline: Run, candidate: Run) -> GateDecision:
    """Block new failures on cases tagged critical in the baseline."""
    diff = compare_runs(baseline, candidate)
    critical_ids = [
        case_id
        for case_id in diff.regressions
        if "critical" in baseline.results[case_id].tags
    ]
    return GateDecision(critical_regressions=critical_ids)
