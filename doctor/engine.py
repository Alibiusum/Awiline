"""One orchestration path around v0 capabilities, v1 execution and v2 capture."""
from launcher.layout import Layout, dev_root, code_root
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import subprocess
from .isolation import contains, fingerprint, make_seed, stage_source
from .legacy import engine as legacy
from .manifests import load_catalog, load_oracle, runtime_manifests, runtime_record
from .models import Candidate, EnvironmentFingerprint, ExperimentResult, FailureEvidence, Outcome, RunRecord, compare, to_dict
from .models import Incident, SUPPORTED_FAILURES
from .capabilities import clr_metadata, effective_capabilities
from .incidents import collect_sources, normalize_sources, primary_failure, process_incidents, symbol_tools
from .processes import reap_detached
from . import graphics_provider as graphics_provider_module


def write_report(output, result):
    temporary = output / 'report.json.tmp'
    temporary.write_text(json.dumps(to_dict(result), indent=2, sort_keys=True) + '\n')
    temporary.replace(output / 'report.json')


def infer_source(executable, source, bottle, root):
    if source and bottle:
        raise ValueError('source-prefix and bottle are mutually exclusive')
    if bottle:
        if Path(bottle).name != bottle or bottle in ('.', '..'):
            raise ValueError('invalid bottle id')
        source = dev_root(root) / 'state/bottles' / bottle / 'prefix'
    if source:
        source = Path(source).resolve(strict=True)
    else:
        source = next((p for p in executable.parents if (p / 'drive_c').is_dir() and (p / 'dosdevices').is_dir()), None)
    if source and not contains(source / 'drive_c', executable):
        raise ValueError('executable must be inside source drive_c; host drive mappings are unsupported')
    runtime_id = None
    if source and (source.parent / 'metadata.conf').is_file():
        for line in (source.parent / 'metadata.conf').read_text().splitlines():
            if line.startswith('runtime_id='):
                runtime_id = line.partition('=')[2]
    return source, runtime_id


def normalized(raw, output, oracle=None, graphics=False, verification=None, executable=None):
    if graphics:
        failure = raw['loader_failure'] if raw['classification'] == 'MISSING_DEPENDENCY' else {
            'failure_class': raw['classification'], 'evidence': [{'graphics_classification': raw['classification']}], 'missing_components': []}
        if raw['classification'] == 'NO_GRAPHICS_FAILURE':
            failure['failure_class'] = 'UNKNOWN'
        crashes = []
        pe, runtime = raw['executable'], raw['runtime']
    else:
        failure, crashes = raw['failure'], raw['crash_artifacts']
        pe, runtime = raw['executable_fingerprint'], raw['runtime_capabilities']
    evidence = FailureEvidence(failure.get('failure_class', 'UNKNOWN'), failure.get('evidence', []),
                               failure.get('missing_components', []), [c['signature'] for c in crashes])
    record = RunRecord(id=output.name, executable=pe, runtime=runtime,
                       environment_before=EnvironmentFingerprint(raw['environment_before'], str(output / 'environment-before.json')),
                       failure=evidence, exit_code=raw['exit_code'], signal=raw.get('signal'), timed_out=raw['timed_out'],
                       duration_seconds=raw['duration_seconds'],
                       artifacts={'raw_record': str(output / 'run.json'), 'stdout': raw['stdout'], 'wine_log': raw['wine_log']})
    if graphics:
        record.graphics = {k: raw[k] for k in ('score', 'classification', 'graphics', 'captures', 'within_run_scores', 'within_run_spread')}
        record.environment_after = fingerprint(output / 'prefix', output / 'environment-after.json')
        status = 'PASS' if raw['classification'] == 'NO_GRAPHICS_FAILURE' else ('FAIL' if raw['classification'] == 'GRAPHICS_OUTPUT' else 'UNAVAILABLE')
        record.verification = {'status': status, 'kind': 'graphics', 'oracle_sha256': oracle['sha256'],
                               'scope': 'registered fixed scene, frame telemetry and three captures in one run; not general gameplay'}
    else:
        record.environment_after = EnvironmentFingerprint(raw['environment_after'], str(output / 'environment-after.json'))
        if oracle and oracle['kind'] == 'stdout_bytes':
            expected = base64.b64decode(oracle['expected_base64'], validate=True)
            with Path(raw['stdout']).open('rb') as stream:
                actual = stream.read(len(expected)+1)
            record.verification = {'status': 'PASS' if actual == expected else 'FAIL', 'kind': 'stdout_bytes',
                                   'oracle_sha256': oracle['sha256'], 'actual_sha256': legacy(1).sha256_file(raw['stdout']),
                                   'scope': 'exact bytes from the registered invocation'}
    if not oracle:
        record.limitations.append('No functional oracle; process exit and blocker removal cannot verify success.')
    if verification:
        record.verification = verification
    if executable and pe.get('clr_header'):
        record.executable = {**pe, 'clr_metadata': clr_metadata(executable)}
    sources, notes = collect_sources(raw)
    if not graphics:
        record.graphics.update(graphics_provider_module.observe_capability(sources))
    record.limitations.extend(raw.get('diagnostic_notes', []))
    record.limitations.extend(notes)
    record.artifacts['ingested_sources'] = [{k:v for k,v in s.items() if k != 'text'} for s in sources]
    record.artifacts['cleanup'] = str(output/'cleanup.json')
    record.artifacts['fresh_files'] = raw.get('new_artifacts', [])
    target_pid = raw.get('target_guest_pid')
    if executable and not target_pid:
        import re
        target_name = Path(executable).name.casefold()
        owners = set()
        for source in sources:
            if source.get('origin') != 'wine_log':
                continue
            for line in source['text'].splitlines():
                loaded = re.search(r'Loaded L?"([^"]+)" at', line)
                from .incidents import ownership
                pid, _ = ownership(line)
                if loaded and pid and loaded[1].replace('\\','/').rsplit('/',1)[-1].casefold() == target_name:
                    owners.add(pid)
        if len(owners) == 1:
            target_pid = next(iter(owners))
    record.incidents = normalize_sources(sources, pe=record.executable, runtime=runtime,
                                        oracle_passed=record.verification.get('status') == 'PASS',
                                        failed=record.exit_code not in (0, None) or record.timed_out or bool(record.signal),
                                        target_process_id=target_pid)
    from .evidence import open_regular
    for item in record.incidents:
        identity = item.details.get('requested_identity')
        if identity and identity.lower().startswith('c:\\') and raw.get('prefix'):
            relative = identity[3:].replace('\\', '/')
            if not Path(relative).is_absolute() and '..' not in Path(relative).parts:
                try:
                    with open_regular(Path(raw['prefix'])/'drive_c'/relative) as stream:
                        item.details['physical_file'] = 'PRESENT'
                except OSError:
                    pass
    primary = primary_failure(record.incidents)
    # Preserve the existing v0/v1/v2 evidence adapters where no stronger incident exists.
    if primary is None and not any(i.terminal for i in record.incidents) and evidence.failure_class != 'UNKNOWN':
        capability = {'TEXT_FONT':'TEXT_RASTERIZER','MISSING_DEPENDENCY':'DLL_PROVIDER','GRAPHICS_OUTPUT':'GRAPHICS_RENDERER'}.get(evidence.failure_class)
        primary = Incident('legacy', evidence.failure_class, 'legacy_adapter', str(output/'run.json'), 0,
                           json.dumps(evidence.observations)[:4096], terminal=True, causal_role='PRIMARY',
                           required_capability=capability)
        record.incidents.append(primary)
    if primary:
        record.primary_incident = primary.id
        if primary.category in SUPPORTED_FAILURES:
            record.failure.failure_class = primary.category
        record.failure.observations.append({'primary_incident': primary.id, 'evidence_ref': primary.evidence_ref})
        # Stable across ASLR and variants of a caught/uncaught representation.
        record.failure.signatures = ['%s:%s:%s!%s'%(primary.category,primary.required_capability,primary.module or '',primary.symbol or primary.rva or primary.details.get('exception_type') or primary.details.get('mechanism') or primary.stage)]
        if record.failure.failure_class != 'MISSING_DEPENDENCY':
            record.failure.missing_components = []
    elif any(i.terminal and i.target_scope != 'CHILD' and i.stage != 'diagnostic-cascade' for i in record.incidents):
        record.failure.signatures = ['unresolved-terminal-incident']
        record.limitations.append('Terminal evidence exists but causal attribution is unresolved.')
    elif record.failure.failure_class == 'UNKNOWN' and any(i.target_scope == 'CHILD' for i in record.incidents):
        record.failure.signatures = []
    if len(record.incidents) >= 512:
        record.limitations.append('INCOMPLETE_EVIDENCE: incident count limit reached.')
    record.incidents += process_incidents(raw, len(record.incidents))
    overrides = raw.get('effective_environment', runtime.get('graphics_backend',{}).get('environment',legacy(1).OVERRIDES)).get('WINEDLLOVERRIDES','')
    record.effective_capabilities = effective_capabilities(runtime, output/'prefix', record.executable, overrides, record.incidents)
    legacy(1).write_json(output / 'record.json', to_dict(record))
    return record


def _eligible_candidates(baseline, source, relative, catalog, manifests, providers, backends, backend,
                         graphics_provider_record=None, user_report=None):
    """Observed evidence or an explicit user report enters this decision."""
    v1 = legacy(1)
    if baseline.failure.failure_class == 'MANAGED_BOOTSTRAP':
        from .managed import candidate_for
        return candidate_for(baseline, source, catalog.get('managed_provider'))
    if (baseline.failure.failure_class == 'GRAPHICS_INIT'
            or (baseline.failure.failure_class == 'UNKNOWN' and graphics_provider_module.user_attributed(user_report))):
        candidate = graphics_provider_module.candidate_for(baseline, graphics_provider_record,
                                                             [runtime_record(m) for m in manifests], user_report)
        return ([candidate], []) if candidate else ([], [])
    if baseline.failure.failure_class == 'MISSING_DEPENDENCY':
        raw = json.loads(Path(baseline.artifacts['raw_record']).read_text())
        failure = raw.get('failure', raw.get('loader_failure'))
        eligibility = v1.provider_target_eligibility(failure, source, source / relative)
        if not eligibility['supported']:
            return [], [eligibility]
        plans = v1.rank_provider_plans(failure, baseline.executable['architecture'], providers)
        return [Candidate('provider:' + '+'.join(p['provider_ids']), 'provider', 'Observed missing DLLs with a complete compatible provider closure',
                          changes={'DLL_PROVIDER':{'before':'MISSING','planned':'AVAILABLE','components':p['components']}}, payload=p) for p in plans[:1]], []
    if baseline.failure.failure_class == 'TEXT_FONT':
        active = next(m for m in manifests if str(m.wine_path) == baseline.runtime['wine_path'])
        architecture = baseline.executable['architecture']
        compatible = [m for m in manifests if m.features.get(architecture) is True]
        ranked = v1.v0.rank_candidates(active, compatible, 'TEXT_FONT')
        return [Candidate(p['runtime_id'], 'runtime', p['reason'], p['difference'], p) for p in ranked], []
    if baseline.failure.failure_class == 'GRAPHICS_OUTPUT' and backend:
        api = baseline.graphics.get('graphics', {}).get('api_detected')
        if api:
            ranked = legacy(2).graphics.rank_graphics_candidates(backend, backends, api, baseline.executable['architecture'], platform.machine())
            return [Candidate(b['id'], 'graphics', 'Observed graphics output failure; compatible API, guest architecture and host', {key:[backend.get('changes', {}).get(key), value] for key,value in b.get('changes', {}).items() if backend.get('changes', {}).get(key) != value}, b) for b in ranked], []
    return [], []


REPAIR_CAPABILITIES = {'TEXT_FONT': 'TEXT_RASTERIZER', 'MISSING_DEPENDENCY': 'DLL_PROVIDER',
                       'GRAPHICS_OUTPUT': 'GRAPHICS_RENDERER', 'GRAPHICS_INIT': 'D3D11_FEATURE_LEVEL_11_0',
                       'MANAGED_BOOTSTRAP': 'CLR_BOOTSTRAP'}


def candidate_gate(baseline, candidate=None, *, user_report=None):
    primary = next((i for i in baseline.incidents if i.id == baseline.primary_incident), None)
    if any('INCOMPLETE_EVIDENCE' in note for note in baseline.limitations):
        return False
    if (graphics_provider_module.user_attributed(user_report)
            and baseline.failure.failure_class == 'UNKNOWN' and baseline.primary_incident is None
            and not baseline.verified
            and not any(i.terminal and i.target_scope != 'CHILD' for i in baseline.incidents)):
        if candidate is None:
            return True
        change = candidate.changes.get('D3D11_FEATURE_LEVEL_11_0', {})
        return (candidate.kind == 'graphics_provider' and candidate.payload.get('validated') is True
                and candidate.payload.get('provider_id') == graphics_provider_module.PROVIDER_ID
                and change == {'before': 'UNKNOWN', 'planned': 'AVAILABLE'})
    if not (primary and primary.causal_role == 'PRIMARY' and primary.terminal
            and primary.category == baseline.failure.failure_class
            and REPAIR_CAPABILITIES.get(primary.category) == primary.required_capability
            and primary.required_capability and primary.capability_inference == 'KNOWN_REQUIRED'
            and primary.evidence_ref and not primary.contradictions):
        return False
    if candidate is None:
        return True
    if candidate.payload.get('validated') is not True:
        return False
    delta = candidate.changes
    if primary.category == 'TEXT_FONT':
        return candidate.kind == 'runtime' and delta.get('freetype') == [False, True]
    if primary.category == 'MISSING_DEPENDENCY':
        change = delta.get('DLL_PROVIDER', {})
        return candidate.kind == 'provider' and change.get('before') == 'MISSING' and change.get('planned') == 'AVAILABLE' and bool(change.get('components'))
    if primary.category == 'MANAGED_BOOTSTRAP':
        change = delta.get('CLR_BOOTSTRAP', {})
        return (candidate.kind == 'managed_provider' and candidate.payload.get('kind') == 'wine_mono'
                and change.get('before') == 'DISABLED' and change.get('planned') == 'AVAILABLE'
                and delta.get('MANAGED_RUNTIME') == {'before': 'MISSING', 'planned': 'AVAILABLE'}
                and candidate.payload.get('enable_builtin_clr') is True)
    if primary.category == 'GRAPHICS_INIT':
        change = delta.get('D3D11_FEATURE_LEVEL_11_0', {})
        return (candidate.kind == 'graphics_provider' and change.get('before') == 'UNAVAILABLE'
                and change.get('planned') == 'AVAILABLE'
                and candidate.payload.get('provider_id') == graphics_provider_module.PROVIDER_ID)
    renderer = delta.get('renderer')
    return candidate.kind == 'graphics' and isinstance(renderer, list) and len(renderer) == 2 and renderer[0] != renderer[1]


def needs_graphics_provider(baseline, user_report):
    return (not baseline.verified and candidate_gate(baseline, user_report=user_report)
            and (baseline.failure.failure_class == 'GRAPHICS_INIT'
                 or (baseline.failure.failure_class == 'UNKNOWN'
                     and graphics_provider_module.user_attributed(user_report))))


def load_eligible_graphics_provider(catalog, baseline, user_report):
    if not catalog.get('graphics_provider') or not needs_graphics_provider(baseline, user_report):
        return None, None
    try:
        return graphics_provider_module.load(catalog['graphics_provider']), None
    except (OSError, ValueError, TypeError, KeyError) as error:
        return None, type(error).__name__ + ': ' + str(error)


def candidate_status(baseline, choices, user_report=None):
    if not baseline.primary_incident and not graphics_provider_module.user_attributed(user_report):
        return 'NOT_EVALUATED'
    if choices:
        return 'CANDIDATE_AVAILABLE'
    if not baseline.primary_incident:
        return 'NO_VALIDATED_CANDIDATE'
    primary = next(i for i in baseline.incidents if i.id == baseline.primary_incident)
    return 'DIAGNOSED_NO_ACTIONABLE_CAPABILITY' if primary.capability_inference != 'KNOWN_REQUIRED' else 'DIAGNOSED_NO_CANDIDATE'


def candidates_for(baseline, source, relative, catalog, manifests, providers, backends, backend,
                   graphics_provider_record=None, user_report=None):
    if candidate_gate(baseline, user_report=user_report):
        choices, notes = _eligible_candidates(baseline, source, relative, catalog, manifests, providers,
                                              backends, backend, graphics_provider_record, user_report)
        for choice in choices:
            # Only the existing manifest validators/rankers may stamp this token.
            choice.payload = {**choice.payload, 'validated': True}
        choices = [choice for choice in choices if candidate_gate(baseline, choice, user_report=user_report)]
    else:
        choices, notes = [], []
    required = next((i.required_capability for i in baseline.incidents if i.id == baseline.primary_incident), None)
    required = required or {'TEXT_FONT':'TEXT_RASTERIZER', 'MISSING_DEPENDENCY':'DLL_PROVIDER',
                           'GRAPHICS_OUTPUT':'GRAPHICS_RENDERER', 'GRAPHICS_INIT':'D3D11_FEATURE_LEVEL_11_0', 'AUDIO_INIT':'AUDIO_ENDPOINTS',
                           'GRAPHICS_SHADER_COMPILE':'SHADER_COMPILER', 'MANAGED_BOOTSTRAP':'CLR_BOOTSTRAP'}.get(baseline.failure.failure_class)
    state = baseline.effective_capabilities.get(required,{}).get('state','UNKNOWN')
    if required == 'TEXT_RASTERIZER' and state in ('AVAILABLE','DISABLED'):
        choices = []  # A different FreeType build cannot fix an already available/disabled capability by inference.
    selected = {c.id:c for c in choices}
    entries = [(m.runtime_id,'runtime',m.features) for m in manifests]
    entries += [('provider:'+p['id'],'provider',{'provides':p.get('provides',[])}) for p in providers]
    entries += [(b['id'],'graphics',b.get('changes',{})) for b in backends]
    if graphics_provider_record:
        entries.append((graphics_provider_module.PROVIDER_ID, 'graphics_provider', graphics_provider_record))
    # Provider closures carry the full install delta rather than pretending each DLL is independent.
    for choice in choices:
        if choice.id not in {e[0] for e in entries}:
            entries.append((choice.id,choice.kind,choice.changes or choice.payload))
    for identifier, kind, capabilities in entries:
        choice = selected.get(identifier)
        delta = choice.changes if choice else {}
        notes.append({'id': identifier, 'kind': kind, 'status':'ELIGIBLE' if choice else 'REJECTED',
                      'required_capability':required, 'effective_state':state,
                      'reason':choice.reason if choice else 'No validated compatible change for the primary capability (or baseline/already satisfied).',
                      'capability_delta':delta, 'declared_capabilities':capabilities})
    if not choices:
        notes.append({'status': 'UNKNOWN_NO_ACTION' if baseline.failure.failure_class == 'UNKNOWN' else 'NO_VALIDATED_CANDIDATE',
                      'required_capability':required,'effective_state':state,
                      'reason':'No validated repair matching primary evidence; no speculative retry.'})
    return choices, notes


def prefer_retry(outcome, current_outcome, retry, previous, kind):
    order = {Outcome.UNKNOWN: 0, Outcome.REGRESSED: 1, Outcome.DIFFERENT_FAILURE: 2,
             Outcome.SAME_FAILURE: 3, Outcome.PROGRESSED: 4, Outcome.VERIFIED_SUCCESS: 5}
    if order[outcome] != order[current_outcome]:
        return order[outcome] > order[current_outcome]
    return (kind == 'graphics' and outcome in (Outcome.PROGRESSED, Outcome.VERIFIED_SUCCESS)
            and previous is not None and retry.graphics['score'] > previous.graphics['score'])


def run_program(executable, *, repository_root, output, source_prefix=None, bottle=None, catalog_path=None,
                baseline_id=None, oracle_path=None, app_root=None, arguments=(), timeout=None, user_report=None,
                baseline_only=False, builtin_profile=None):
    if builtin_profile is not None and (not baseline_only or app_root is None or source_prefix is not None
                                        or bottle is not None or oracle_path is not None):
        raise ValueError('built-in profiles require a fresh standalone baseline without an external oracle')
    if baseline_only and user_report is not None:
        raise ValueError('baseline-only diagnosis cannot apply a user-requested repair')
    if user_report is not None and not graphics_provider_module.user_attributed(user_report):
        raise ValueError('unsupported user-attributed report')
    root = Path(repository_root).resolve(strict=True)
    output = Path(output).resolve()
    # Refuse overwrite even on errors: evidence from an earlier run is immutable.
    if output.exists():
        raise ValueError('output already exists: ' + str(output))
    executable = Path(executable).resolve(strict=True)
    # An explicitly scoped standalone baseline must not silently import an
    # enclosing Wine prefix (including unrelated state, credentials or runtime).
    if baseline_only and app_root is not None and source_prefix is None and bottle is None:
        source, bottle_runtime = None, None
    else:
        source, bottle_runtime = infer_source(executable, source_prefix, bottle, root)
    for input_root in (source, Path(app_root).resolve() if app_root else None):
        if input_root and (contains(input_root, output) or contains(output, input_root)):
            raise ValueError('output must be separate from input folders')
    output.mkdir(parents=True)
    result = ExperimentResult()
    write_report(output, result)
    try:
        catalog = load_catalog(catalog_path or code_root(root) / 'doctor/catalog.json')
        policy = catalog['policy']
        timeout = policy['timeout_seconds'] if timeout is None else timeout
        if not isinstance(timeout, (int, float)) or not 0 < timeout <= 120:
            raise ValueError('timeout must be within 0..120 seconds')
        oracle = load_oracle(oracle_path, policy)
        if baseline_only and oracle and oracle['kind'] != 'stdout_bytes':
            raise ValueError('baseline-only mode supports only the stdout_bytes oracle')
        if oracle and oracle['kind'] == 'window_image':
            if not catalog.get('capture_tool') or not Path(catalog['capture_tool']).is_file():
                raise ValueError('window oracle requires a local capture tool')
            if oracle['capture_seconds'][-1] >= timeout:
                raise ValueError('all window captures must precede the process bound')
        manifest_catalog = catalog
        if baseline_only:
            selected_id = baseline_id or bottle_runtime or catalog['default_runtime']
            manifest_catalog = {**catalog, 'runtimes': [r for r in catalog['runtimes'] if r['id'] == selected_id]}
        manifests = runtime_manifests(manifest_catalog, output / 'version-probe-prefix')
        providers = (legacy(1).load_providers(Path(catalog['providers_root']))
                     if not baseline_only and catalog.get('providers_root') else [])
        backends = (legacy(2).load_catalog(catalog['graphics_catalog'])
                    if not baseline_only and catalog.get('graphics_catalog') else [])
        graphics_provider_record = None
        graphics_provider_error = None
        backend = None
        if oracle and oracle['kind'] == 'graphics':
            if not backends or not catalog.get('capture_tool') or not Path(catalog['capture_tool']).is_file():
                raise ValueError('graphics oracle requires a graphics catalog and capture tool')
            if not baseline_id:
                raise ValueError('graphics run requires an explicit baseline backend')
            backend = next((b for b in backends if b['id'] == baseline_id), None)
            if backend is None:
                raise ValueError('unknown graphics baseline')
            manifest = next((m for m in manifests if m.wine_path.parent == Path(backend['build']).resolve()), None)
            if manifest is None:
                raise ValueError('graphics baseline build must be in runtime catalog')
            if timeout != policy['timeout_seconds']:
                raise ValueError('graphics adapter uses its fixed 60 second bound; timeout override unsupported')
        else:
            selected_id = baseline_id or bottle_runtime or catalog['default_runtime']
            manifest = next((m for m in manifests if m.runtime_id == selected_id), None)
            if manifest is None:
                raise ValueError('baseline runtime is absent from catalog: ' + selected_id)
        pe = legacy(1).analyze_pe(executable)
        if pe['architecture'] not in ('x86', 'x64') or manifest.features.get(pe['architecture']) is not True:
            raise ValueError('baseline runtime does not declare support for the executable architecture')
        runtime = runtime_record(manifest)
        result.registration = {'created_at': datetime.now(timezone.utc).isoformat(), 'executable': legacy(1).analyze_pe(executable),
                               'arguments': list(arguments), 'catalog': catalog, 'runtimes': [runtime_record(m) for m in manifests],
                               'providers': providers, 'graphics_candidates': backends, 'oracle': oracle, 'timeout_seconds': timeout,
                               'graphics_provider': None,
                               'host': {'architecture': platform.machine(), 'macos': platform.mac_ver()[0]},
                               'code_sha256': code_identity(root),
                               'symbol_tools':{k:{'path':p,'sha256':legacy(1).sha256_file(p)} if p else None for k,p in symbol_tools().items()},
                               'selection_inputs': 'observed failure, explicit user report when supplied, PE architecture, runtime/provider/backend capabilities',
                               'user_report': user_report, 'source_bottle_id': bottle}
        if baseline_only:
            result.registration['execution_mode'] = 'BASELINE_ONLY'
            result.limitations.append('One baseline only; repair discovery, downloads, retries and promotion are disabled.')
        if source:
            result.source_before = fingerprint(source, output / 'source-before.json')
            seed, excluded = stage_source(source, output)
            relative = executable.relative_to(source)
        else:
            seed, target, excluded = make_seed(executable, app_root, runtime, output)
            relative = target.relative_to(seed)
            result.limitations.append('Standalone input copied into a temporary bottle; companion files require --app-root.')
        result.limitations.extend(excluded)
        write_report(output, result)

        def execute(identifier, selected_runtime=runtime, selected_backend=backend, plan=None, managed_plan=None,
                    graphics_plan=None):
            nonlocal oracle, timeout
            run_output = output / identifier
            observer = None
            profile_active = False
            try:
                if selected_backend:
                    if plan:
                        raise ValueError('provider mutation combined with graphics backend is not supported')
                    raw = legacy(2).run_graphics(selected_backend, seed, seed / relative, oracle, run_output, Path(catalog['capture_tool']), arguments)
                else:
                    prefix = legacy(1).clone_prefix(seed, run_output)
                    if plan:
                        legacy(1).apply_plan(prefix, prefix / relative, plan, providers)
                    if managed_plan:
                        from .managed import install
                        install(managed_plan, selected_runtime, prefix, run_output)
                    graphics_environment = None
                    if graphics_plan:
                        graphics_environment, _ = graphics_provider_module.install(
                            graphics_plan, prefix, prefix / relative, run_output,
                            baseline_wine_path=runtime['wine_path'])
                    if oracle and oracle['kind'] == 'window_image':
                        from .verification import WindowObserver
                        observer = WindowObserver(oracle, Path(catalog['capture_tool']), run_output)
                    if builtin_profile is not None and identifier == 'baseline':
                        from launcher.profiles import matches_run
                        try:
                            profile_active = matches_run(builtin_profile, root, prefix / 'drive_c/doctor-input',
                                                         prefix / relative, arguments, selected_runtime)
                        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
                            result.registration['profile_guard_error'] = type(error).__name__ + ': ' + str(error)
                        result.registration['profile_precheck'] = 'MATCHED' if profile_active else 'MISMATCH'
                        if profile_active:
                            oracle_file = output / 'builtin-oracle.json'
                            oracle_file.write_text(json.dumps(builtin_profile['oracle'], sort_keys=True) + '\n')
                            oracle = load_oracle(oracle_file, policy)
                            timeout = builtin_profile['timeout_seconds']
                            result.registration.update(builtin_profile=builtin_profile, oracle=oracle, timeout_seconds=timeout)
                    options = {'enable_builtin_clr': True} if managed_plan else {}
                    if graphics_environment:
                        options['environment_overrides'] = graphics_environment
                    raw = legacy(1).execute(selected_runtime, prefix, prefix / relative, run_output, list(arguments), timeout,
                                            observer=observer, diagnostics=True, **options)
            finally:
                if (run_output/'prefix').is_dir():
                    cleanup = reap_detached(run_output/'prefix')
                    legacy(1).write_json(run_output/'cleanup.json',cleanup)
            if profile_active:
                try:
                    valid = matches_run(builtin_profile, root, run_output / 'prefix/drive_c/doctor-input',
                                        run_output / 'prefix' / relative, arguments, selected_runtime)
                except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
                    valid = False
                    result.registration['profile_guard_error'] = type(error).__name__ + ': ' + str(error)
                result.registration['profile_postcheck'] = 'MATCHED' if valid else 'MISMATCH'
                if not valid:
                    oracle = None
                    result.limitations.append('Built-in profile applicability changed during execution; oracle result withheld.')
            return normalized(raw, run_output, oracle, bool(selected_backend), observer.result() if observer else None,
                              run_output/'prefix'/relative)

        result.baseline = execute('baseline')
        result.blocker_history.append({'run_id':'baseline','primary_incident':result.baseline.primary_incident,
                                      'failure_class':result.baseline.failure.failure_class,'signatures':result.baseline.failure.signatures})
        if not baseline_only:
            graphics_provider_record, graphics_provider_error = load_eligible_graphics_provider(
                catalog, result.baseline, user_report)
        if graphics_provider_record:
            result.registration['graphics_provider'] = {key: graphics_provider_record[key] for key in
                ('provider_id', 'moltenvk_version', 'moltenvk_sha256', 'dxvk_version',
                 'dxvk_source', 'dxvk_license', 'dxvk_license_source',
                 'moltenvk_source', 'moltenvk_license', 'moltenvk_license_source')}
        if result.baseline.verified:
            result.outcome = Outcome.VERIFIED_SUCCESS
            if baseline_only:
                result.candidate_status = 'BASELINE_ONLY'
        elif baseline_only:
            result.candidate_status = 'BASELINE_ONLY'
            result.candidate_decisions = [{'status': 'BASELINE_ONLY',
                'reason': 'Diagnosis requested without repair discovery or additional program invocations.'}]
        else:
            choices, notes = candidates_for(result.baseline, output / 'baseline/prefix', relative, catalog, manifests,
                                            providers, backends, backend, graphics_provider_record, user_report)
            if graphics_provider_error and (result.baseline.failure.failure_class == 'GRAPHICS_INIT'
                                            or graphics_provider_module.user_attributed(user_report)):
                notes.append({'status': 'PROVIDER_REJECTED', 'reason': graphics_provider_error})
            if backend:
                choices = [c for c in choices if c.kind == 'graphics']
            result.candidates = choices[:policy['max_candidates']]
            result.candidate_decisions = notes
            result.candidate_status = candidate_status(result.baseline, choices, user_report)
            for note in result.candidate_decisions:
                if note.get('status') == 'ELIGIBLE' and note['id'] not in {c.id for c in result.candidates}:
                    note.update(status='BUDGET_EXCLUDED',reason='Relevant candidate exceeds the registered experiment budget.')
            for index, candidate in enumerate(result.candidates):
                if not candidate_gate(result.baseline, candidate, user_report=user_report):
                    raise ValueError("Candidate gate refused retry")
                if candidate.kind == 'provider':
                    retry = execute('retry-%d' % index, plan=candidate.payload)
                elif candidate.kind == 'managed_provider':
                    retry = execute('retry-%d' % index, managed_plan=candidate.payload)
                elif candidate.kind == 'runtime':
                    new_runtime = runtime_record(next(m for m in manifests if m.runtime_id == candidate.id))
                    retry = execute('retry-%d' % index, selected_runtime=new_runtime, selected_backend=None)
                elif candidate.kind == 'graphics_provider':
                    retry = execute('retry-%d' % index, selected_runtime=candidate.payload['runtime'],
                                    selected_backend=None, graphics_plan=candidate.payload)
                else:
                    retry = execute('retry-%d' % index, selected_backend=candidate.payload)
                result.retries.append(retry)
                outcome = (graphics_provider_module.user_report_progress(result.baseline, retry,
                           policy['minimum_progress_seconds'])
                           if candidate.kind == 'graphics_provider' and graphics_provider_module.user_attributed(user_report)
                           and result.baseline.failure.failure_class == 'UNKNOWN'
                           else compare(result.baseline, retry, policy['minimum_progress_seconds'], policy['graphics_progress_delta']))
                retry.progress_result = {'status': outcome.value, 'baseline':result.baseline.id,
                                         'previous_blocker':result.baseline.failure.signatures,'current_blocker':retry.failure.signatures}
                legacy(1).write_json(output/retry.id/'record.json',to_dict(retry))
                result.blocker_history.append({'run_id':retry.id,'parent_run':'baseline','primary_incident':retry.primary_incident,
                                              'failure_class':retry.failure.failure_class,'signatures':retry.failure.signatures,
                                              'transition':outcome.value})
                result.comparisons.append({'candidate': candidate.id, 'run_id': retry.id, 'outcome': outcome})
                # Keep the best evidence; measured graphics ties use stable manifest id ordering.
                previous = next((r for c, r in zip(result.comparisons[:-1], result.retries[:-1]) if c['candidate'] == result.selected), None)
                if index == 0 or prefer_retry(outcome, result.outcome, retry, previous, candidate.kind):
                    result.outcome = outcome
                    result.selected = candidate.id if outcome in (Outcome.PROGRESSED, Outcome.VERIFIED_SUCCESS) else None
                write_report(output, result)
        result.completed = True
    except KeyboardInterrupt:
        result.errors.append('Cancelled; prefix-scoped legacy cleanup was requested.')
        result.outcome = Outcome.UNKNOWN
        result.selected = None
    except Exception as error:
        result.errors.append(type(error).__name__ + ': ' + str(error))
        result.outcome = Outcome.UNKNOWN
        result.selected = None
    finally:
        if source and result.source_before:
            try:
                result.source_after = fingerprint(source, output / 'source-after.json')
                result.source_unchanged = result.source_before.sha256 == result.source_after.sha256
                if not result.source_unchanged:
                    result.errors.append('Source changed during experiment; result invalid.')
                    result.completed = False
                    result.outcome = Outcome.UNKNOWN
                    result.selected = None
            except Exception as error:
                result.errors.append('Cannot verify source: ' + str(error))
                result.completed = False
                result.outcome = Outcome.UNKNOWN
                result.selected = None
        write_report(output, result)
    return result


def code_identity(root):
    packaged = Layout(root).packaged
    root = code_root(root)
    files = list((root / 'doctor').glob('*.py')) + [root / 'scripts' / name for name in (
        'awiline-doctor.py', 'awiline-doctor-v0.py', 'awiline-doctor-v1.py', 'awiline-doctor-v2.py',
        'awiline_doctor_graphics.py')]
    if not packaged: files.append(root/'scripts/doctor-capture-window.swift')
    files += [p for p in (root / 'launcher/profiles.py', root / 'launcher/builtin-profiles.json') if p.is_file()]
    return {str(p.relative_to(root)): legacy(1).sha256_file(p) for p in files}
