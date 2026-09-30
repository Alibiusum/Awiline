"""Shared records and conservative, application-independent outcome rules."""
from dataclasses import dataclass, field, fields, is_dataclass, InitVar
from enum import Enum
import math


class Outcome(str, Enum):
    SAME_FAILURE = 'SAME_FAILURE'
    DIFFERENT_FAILURE = 'DIFFERENT_FAILURE'
    REGRESSED = 'REGRESSED'
    PROGRESSED = 'PROGRESSED'
    VERIFIED_SUCCESS = 'VERIFIED_SUCCESS'
    UNKNOWN = 'UNKNOWN'


SUPPORTED_FAILURES = {'TEXT_FONT', 'MISSING_DEPENDENCY', 'GRAPHICS_OUTPUT', 'GRAPHICS_INIT',
                      'AUDIO_INIT', 'GRAPHICS_SHADER_COMPILE', 'MANAGED_BOOTSTRAP'}


@dataclass
class Incident:
    id: str
    category: str
    source: str
    evidence_ref: str
    order: int
    raw_message: str
    timestamp: object = None
    process_id: object = None
    thread_id: object = None
    parent_id: object = None
    process: object = None
    module: object = None
    address: object = None
    rva: object = None
    symbol: object = None
    confidence: str = 'SUPPORTED'
    causal_role: str = 'UNKNOWN'
    required_capability: object = None
    stage: str = 'unknown'
    terminal: InitVar[bool] = False
    disposition: str = "UNKNOWN"
    details: dict = field(default_factory=dict)
    evidence: dict = field(default_factory=dict)
    capability_inference: object = None
    ownership: str = "UNATTRIBUTED"
    target_scope: str = "UNKNOWN"
    contradictions: list = field(default_factory=list)

    def __post_init__(self, terminal):
        if terminal and self.disposition == 'UNKNOWN':
            self.disposition = 'TERMINAL'
        if self.capability_inference is None:
            self.capability_inference = ('KNOWN_REQUIRED' if self.required_capability and self.category in SUPPORTED_FAILURES and self.terminal else 'UNKNOWN')


# Compatibility accessors: disposition remains the only stored terminal state.
Incident.terminal = property(lambda self: self.disposition == 'TERMINAL',
                            lambda self, value: setattr(self, 'disposition', 'TERMINAL' if value else 'UNKNOWN'))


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
    incidents: list = field(default_factory=list)
    primary_incident: object = None
    effective_capabilities: dict = field(default_factory=dict)
    progress_result: dict = field(default_factory=lambda: {'status': 'NO_COMPARISON'})

    @property
    def diagnosis_status(self):
        return 'DIAGNOSED' if self.primary_incident else 'UNKNOWN'

    @property
    def process_result(self):
        status = ('TIMEOUT' if self.timed_out else 'CRASHED' if self.signal is not None else
                  'EXITED_0' if self.exit_code == 0 else 'EXITED_NONZERO' if self.exit_code is not None else 'UNKNOWN')
        return {'status': status, 'exit_code': self.exit_code, 'signal': self.signal,
                'scope': 'root host process; guest child failures are separate incidents'}

    @property
    def functional_result(self):
        status = self.verification.get('status')
        return {**self.verification, 'status': status if status in ('PASS', 'FAIL') else 'UNKNOWN',
                'oracle_available': bool(self.verification.get('kind'))}

    @property
    def failed(self):
        return (any(i.terminal and i.target_scope != 'CHILD' for i in self.incidents) or self.failure.failure_class != 'UNKNOWN' or bool(self.failure.signatures)
                or self.exit_code not in (0, None) or self.signal is not None)

    @property
    def verified(self):
        observed_gui = (self.verification.get('kind') == 'window_image'
                        and self.verification.get('observation_bound') is True and self.timed_out)
        return (self.verification.get('status') == 'PASS' and not self.failed
                and not any('INCOMPLETE_EVIDENCE' in note for note in self.limitations)
                and ((self.exit_code == 0 and not self.timed_out) or observed_gui))


@dataclass
class Candidate:
    id: str
    kind: str
    reason: str
    changes: dict = field(default_factory=dict)
    payload: dict = field(default_factory=dict)


@dataclass
class ExperimentResult:
    schema_version: int = 2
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
    candidate_decisions: list = field(default_factory=list)
    candidate_status: str = 'NOT_EVALUATED'
    blocker_history: list = field(default_factory=list)


def to_dict(value):
    if is_dataclass(value):
        result = {f.name: to_dict(getattr(value, f.name)) for f in fields(value)}
        if isinstance(value, Incident):
            result["terminal"] = value.terminal
        if isinstance(value, RunRecord):
            result["diagnosis_status"] = value.diagnosis_status
            primary = next((i for i in value.incidents if i.id == value.primary_incident), None)
            result['legacy_repair_class'] = value.failure.failure_class
            result['causal_diagnosis'] = {'incident': primary.id, 'category': primary.category,
                                        'details': to_dict(primary.details)} if primary else None
            result['capability_inference'] = {'status': primary.capability_inference,
                                             'required': primary.required_capability} if primary else {'status':'UNKNOWN','required':None}
            result.update(process_result=value.process_result, functional_result=value.functional_result,
                          secondary_incidents=[i.id for i in value.incidents if i.causal_role == 'SECONDARY'],
                          required_capabilities=sorted({i.required_capability for i in value.incidents if i.required_capability}))
        return result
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
    if a.failure_class == 'GRAPHICS_INIT' and b.failure_class == 'UNKNOWN':
        if (new.graphics.get('d3d11_feature_level') in ('11_0', '11_1')
                and not any(i.terminal and i.target_scope != 'CHILD' for i in new.incidents)
                and not new.failed):
            return Outcome.PROGRESSED
        return Outcome.UNKNOWN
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
