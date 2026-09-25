"""Shared records and conservative, application-independent outcome rules."""
from dataclasses import asdict, dataclass, field, is_dataclass
from enum import Enum
import math


class Outcome(str, Enum):
    SAME_FAILURE = 'SAME_FAILURE'
    DIFFERENT_FAILURE = 'DIFFERENT_FAILURE'
    REGRESSED = 'REGRESSED'
    PROGRESSED = 'PROGRESSED'
    VERIFIED_SUCCESS = 'VERIFIED_SUCCESS'
    UNKNOWN = 'UNKNOWN'


SUPPORTED_FAILURES = {'TEXT_FONT', 'MISSING_DEPENDENCY', 'GRAPHICS_OUTPUT'}


@dataclass
class FailureEvidence:
    failure_class: str = 'UNKNOWN'
    observations: list = field(default_factory=list)
    missing_components: list = field(default_factory=list)
    signatures: list = field(default_factory=list)

    def __post_init__(self):
        if self.failure_class not in SUPPORTED_FAILURES | {'UNKNOWN'}:
            self.observations.append({'unhandled_class': self.failure_class})
            self.failure_class = 'UNKNOWN'


@dataclass
class EnvironmentFingerprint:
    sha256: str
    inventory_path: str
    scope: str = 'prefix contents, registry, symlinks and runtime identity'


@dataclass
class RunRecord:
    id: str
    executable: dict
    runtime: dict
    environment_before: EnvironmentFingerprint
    failure: FailureEvidence = field(default_factory=FailureEvidence)
    environment_after: object = None
    exit_code: object = None
    signal: object = None
    timed_out: bool = False
    duration_seconds: float = 0
    graphics: dict = field(default_factory=dict)
    verification: dict = field(default_factory=lambda: {'status': 'UNAVAILABLE'})
    artifacts: dict = field(default_factory=dict)
    limitations: list = field(default_factory=list)

    @property
    def failed(self):
        return (self.failure.failure_class != 'UNKNOWN' or bool(self.failure.signatures)
                or self.exit_code not in (0, None) or self.signal is not None)

    @property
    def verified(self):
        return (self.verification.get('status') == 'PASS' and self.exit_code == 0
                and not self.timed_out and not self.failed)


@dataclass
class Candidate:
    id: str
    kind: str
    reason: str
    changes: dict = field(default_factory=dict)
    payload: dict = field(default_factory=dict)


@dataclass
class ExperimentResult:
    schema_version: int = 1
    baseline: object = None
    candidates: list = field(default_factory=list)
    retries: list = field(default_factory=list)
    comparisons: list = field(default_factory=list)
    outcome: Outcome = Outcome.UNKNOWN
    selected: object = None
    source_before: object = None
    source_after: object = None
    source_unchanged: object = None
    registration: dict = field(default_factory=dict)
    limitations: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    completed: bool = False


def to_dict(value):
    if is_dataclass(value):
        return to_dict(asdict(value))
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {k: to_dict(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_dict(v) for v in value]
    return value


def compare(old, new, minimum_progress_seconds=5, graphics_progress_delta=.02):
    if new.verified:
        return Outcome.VERIFIED_SUCCESS
    if old.verified:
        return Outcome.REGRESSED if new.failed or new.timed_out or new.verification.get('status') == 'FAIL' else Outcome.UNKNOWN
    a, b = old.failure, new.failure
    if a.failure_class == 'GRAPHICS_OUTPUT':
        scores = [old.graphics.get('score'), new.graphics.get('score')]
        if all(isinstance(s, (int, float)) and math.isfinite(s) for s in scores) and b.failure_class == 'GRAPHICS_OUTPUT':
            delta = scores[1] - scores[0]
            if delta >= graphics_progress_delta:
                return Outcome.PROGRESSED
            if delta < -graphics_progress_delta:
                return Outcome.REGRESSED
            return Outcome.SAME_FAILURE
        if b.failure_class == 'UNKNOWN':
            return Outcome.DIFFERENT_FAILURE if new.failed else Outcome.UNKNOWN
    if a.failure_class != 'UNKNOWN' and b.failure_class != 'UNKNOWN':
        if a.failure_class != b.failure_class:
            return Outcome.DIFFERENT_FAILURE
        if a.failure_class == 'MISSING_DEPENDENCY':
            before, after = set(a.missing_components), set(b.missing_components)
            if after < before:
                return Outcome.PROGRESSED
            if before != after:
                return Outcome.DIFFERENT_FAILURE
        elif a.signatures and b.signatures and not set(a.signatures) & set(b.signatures):
            return Outcome.DIFFERENT_FAILURE
        return Outcome.SAME_FAILURE
    if not old.failed and (new.failed or (old.exit_code == 0 and not old.timed_out and new.timed_out)):
        return Outcome.REGRESSED
    if old.failed and new.failed:
        return Outcome.DIFFERENT_FAILURE if a.signatures != b.signatures else Outcome.UNKNOWN
    if a.failure_class != 'UNKNOWN' and not new.failed:
        if new.exit_code == 0 and not new.timed_out:
            return Outcome.PROGRESSED
        if new.timed_out and new.duration_seconds >= old.duration_seconds + minimum_progress_seconds:
            return Outcome.PROGRESSED
    return Outcome.UNKNOWN
