"""Compare saved verdicts and decide whether a critical regression blocks release."""

from collections import Counter
from dataclasses import dataclass, field
from fractions import Fraction
from math import ceil, fsum
from statistics import fmean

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


@dataclass(frozen=True)
class LatencySummary:
    measured: int
    missing: int
    mean_ms: float | None
    p50_ms: float | None
    p90_ms: float | None
    p95_ms: float | None
    p99_ms: float | None
    p99_9_ms: float | None


def latency_summary(run: Run) -> LatencySummary:
    values = sorted(
        result.output.latency_ms
        for result in run.results.values()
        if result.output.latency_ms is not None
    )
    count = len(values)

    def percentile(fraction: float) -> float | None:
        if not values:
            return None

        rank = ceil(fraction * count)
        return values[rank - 1]

    return LatencySummary(
        measured=count,
        missing=len(run.results) - count,
        mean_ms=fmean(values) if values else None,
        p50_ms=percentile(0.50),
        p90_ms=percentile(0.90),
        p95_ms=percentile(0.95),
        p99_ms=percentile(0.99),
        p99_9_ms=percentile(0.999),
    )


def p95_latency_ms(run: Run) -> float | None:
    return latency_summary(run).p95_ms


@dataclass(frozen=True)
class UsageSummary:
    known_cost_usd: float | None
    known_tokens: int | None
    cases_missing_cost: int
    cases_missing_tokens: int


def usage_summary(run: Run) -> UsageSummary:
    """Sum reported usage, including billed failures. Zero is a measurement."""
    costs: list[float] = []
    tokens: list[int] = []

    for result in run.results.values():
        output = result.output
        if output.cost_usd is not None:
            costs.append(output.cost_usd)
        if output.tokens is not None:
            tokens.append(output.tokens)

    total = len(run.results)
    return UsageSummary(
        known_cost_usd=fsum(costs) if costs else None,
        known_tokens=sum(tokens) if tokens else None,
        cases_missing_cost=total - len(costs),
        cases_missing_tokens=total - len(tokens),
    )


def cost_per_successful_task_usd(run: Run) -> float | None:
    cost = _task_cost_ratio(run)
    return float(cost) if cost is not None else None


def _task_cost_ratio(run: Run) -> Fraction | None:
    """Include failed attempts in spend and count only successful tasks."""
    total = Fraction(0)
    successes = 0

    for result in run.results.values():
        task_success = result.task_success
        if task_success is None:
            continue

        cost = result.output.cost_usd
        if cost is None:
            return None

        total += Fraction(str(cost))
        if task_success:
            successes += 1

    return total / successes if successes else None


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


MAX_OVERALL_DROP_POINTS = 2
MAX_TAG_DROP_POINTS = 5
MAX_COST_INCREASE_PERCENT = 15


@dataclass
class GateDecision:
    """Record which release checks failed."""

    critical_regressions: list[str]
    overall_drop_exceeds_limit: bool = False
    tags_exceeding_drop_limit: list[str] = field(default_factory=list)
    cost_increase_exceeds_limit: bool | None = None

    @property
    def blocked(self) -> bool:
        return bool(
            self.critical_regressions
            or self.overall_drop_exceeds_limit
            or self.tags_exceeding_drop_limit
            or self.cost_increase_exceeds_limit
        )


def _tags_exceeding_drop_limit(baseline: Run, diff: RunDiff) -> list[str]:
    """Use baseline tags for both runs and count each case once per tag."""
    by_tag = pass_rates(baseline).by_tag
    net_losses: Counter[str] = Counter()

    for case_id in diff.regressions:
        net_losses.update(set(baseline.results[case_id].tags))
    for case_id in diff.improvements:
        net_losses.subtract(set(baseline.results[case_id].tags))

    return sorted(
        tag
        for tag, rate in by_tag.items()
        if net_losses[tag] * 100 > MAX_TAG_DROP_POINTS * rate.total
    )


def check_gate(
    baseline: Run, candidate: Run, *, check_cost: bool = False
) -> GateDecision:
    """Check critical regressions, pass rates and optionally cost per success."""
    diff = compare_runs(baseline, candidate)
    critical_ids = [
        case_id
        for case_id in diff.regressions
        if "critical" in baseline.results[case_id].tags
    ]
    # Compare counts directly so a drop exactly at the limit still passes.
    net_loss = len(diff.regressions) - len(diff.improvements)
    total = len(baseline.results)

    return GateDecision(
        critical_regressions=critical_ids,
        overall_drop_exceeds_limit=net_loss * 100 > MAX_OVERALL_DROP_POINTS * total,
        tags_exceeding_drop_limit=_tags_exceeding_drop_limit(baseline, diff),
        cost_increase_exceeds_limit=(
            _cost_increase_exceeds_limit(baseline, candidate) if check_cost else None
        ),
    )


def _cost_increase_exceeds_limit(baseline: Run, candidate: Run) -> bool:
    before = _task_cost_ratio(baseline)
    after = _task_cost_ratio(candidate)

    if before is None or after is None:
        raise ValueError("Both runs need complete task costs and a successful task")
    if before == 0:
        raise ValueError("Baseline cost per successful task must be positive")

    return after * 100 > before * (100 + MAX_COST_INCREASE_PERCENT)
