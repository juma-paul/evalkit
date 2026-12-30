from dataclasses import dataclass, field

from evalkit.schema import Run


@dataclass
class RunDiff:
    regressions: list[str] = field(default_factory=list)
    improvements: list[str] = field(default_factory=list)


def compare_runs(baseline: Run, candidate: Run) -> RunDiff:
    if baseline.dataset_fingerprint != candidate.dataset_fingerprint:
        raise ValueError("Dataset fingerprints differ")
    if baseline.policy_version != candidate.policy_version:
        raise ValueError("Grading policies differ")
    if baseline.results.keys() != candidate.results.keys():
        raise ValueError("Case IDs differ")
    if not baseline.results:
        raise ValueError("Cannot compare empty runs")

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
    critical_regressions: list[str]

    @property
    def blocked(self) -> bool:
        return bool(self.critical_regressions)


def check_gate(baseline: Run, candidate: Run) -> GateDecision:
    diff = compare_runs(baseline, candidate)
    critical_ids = [
        case_id
        for case_id in diff.regressions
        if "critical" in baseline.results[case_id].tags
    ]
    return GateDecision(critical_regressions=critical_ids)
