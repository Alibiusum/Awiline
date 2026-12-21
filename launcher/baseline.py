"""One diagnostic execution for an unregistered local input; never a repair."""
from launcher.layout import Layout, dev_root, code_root
import fcntl
import os
from pathlib import Path
import shutil
import stat
import subprocess
import time

from doctor import engine
from doctor.models import to_dict

MAX_ENTRIES = 4096
MAX_BYTES = 512 * 1024 * 1024
MAX_EXE_BYTES = 64 * 1024 * 1024
SCAN_SECONDS = 5


def application_folder(executable, output):
    """Bound admission before bootstrap. This is not a malicious-code sandbox."""
    executable = Path(executable)
    if executable.is_symlink():
        raise ValueError('Выберите сам EXE, а не ссылку на него.')
    executable = executable.resolve(strict=True)
    info = executable.stat()
    if (not stat.S_ISREG(info.st_mode) or executable.suffix.lower() != '.exe'
            or info.st_size > MAX_EXE_BYTES):
        raise ValueError('Нужен обычный файл .exe размером не более 64 МиБ.')
    folder = executable.parent
    output = Path(output).resolve()
    if (folder in (Path('/'), Path.home().resolve()) or output.is_relative_to(folder)
            or folder.is_relative_to(output)):
        raise ValueError('Выберите EXE в отдельной папке приложения, вне данных Awiline.')
    deadline = time.monotonic() + SCAN_SECONDS
    pending = [folder]
    entries, size = 0, 0
    while pending:
        directory = pending.pop()
        with os.scandir(directory) as children:
            for item in children:
                entries += 1
                if entries > MAX_ENTRIES or time.monotonic() > deadline:
                    raise ValueError('Папка превышает лимит анализа: 4096 записей или 5 секунд.')
                info = item.stat(follow_symlinks=False)
                if stat.S_ISDIR(info.st_mode):
                    pending.append(Path(item.path))
                elif stat.S_ISREG(info.st_mode):
                    size += info.st_size
                    if size > MAX_BYTES:
                        raise ValueError('Первичная проверка поддерживает папки не более 512 МиБ.')
                else:
                    raise ValueError('Нужна самодостаточная папка без ссылок и специальных файлов.')
    return executable, folder


def launch_baseline(root, bottle_id, executable, output, *, arguments=(), emit=lambda phase: None, cli=None):
    root, output = Path(root).resolve(), Path(output).resolve()
    try:
        executable, folder = application_folder(executable, output)
        if shutil.disk_usage(root).free < 2 * 1024 ** 3:
            raise ValueError('Для временной проверки нужно не менее 2 ГиБ свободного места.')
    except (OSError, ValueError) as error:
        return {'status': 'needs_user', 'outcome': 'UNKNOWN', 'reason': str(error),
                'next_step': 'Выберите самодостаточную локальную папку приложения с её EXE.'}
    output.mkdir(parents=True, exist_ok=False)
    locks = dev_root(root) / 'state/launch-locks'
    locks.mkdir(parents=True, exist_ok=True)
    with (locks / bottle_id).open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        emit('diagnosing')
        from .profiles import load_builtin, resolve
        profile = None
        try:
            profile, receipt = resolve(load_builtin(cli), root, folder, executable, arguments)
        except (OSError, ValueError, TypeError, KeyError, RecursionError, subprocess.SubprocessError) as error:
            receipt = {'status': 'UNAVAILABLE', 'reason': type(error).__name__ + ': ' + str(error)}
        options = {'builtin_profile': profile} if profile is not None else {}
        result = to_dict(engine.run_program(executable, repository_root=root,
            output=output / 'doctor', app_root=folder, arguments=list(arguments),
            timeout=24, baseline_only=True, **options))
    common = {'outcome': result['outcome'], 'doctor_report': str(output / 'doctor/report.json'),
              'application_role': 'unknown', 'execution_mode': 'BASELINE_ONLY', 'profile_resolution': receipt,
              'next_step': 'Откройте отчёт: готовность приложения требует отдельной проверки; автоматические исправления не применялись.'}
    if any(error.startswith('Cancelled') for error in result.get('errors', [])):
        return {**common, 'status': 'cancelled', 'exit_code': 130}
    if not result.get('completed') or result.get('errors'):
        return {**common, 'status': 'internal_failure', 'errors': result.get('errors', [])}
    baseline = result.get('baseline') or {}
    failed = baseline.get('failure', {}).get('failure_class', 'UNKNOWN') != 'UNKNOWN'
    verified = (profile is not None and result['outcome'] == 'VERIFIED_SUCCESS'
                and result.get('registration', {}).get('profile_precheck') == 'MATCHED'
                and result.get('registration', {}).get('profile_postcheck') == 'MATCHED')
    if verified:
        common.update(profile_id=profile['id'], application_role='console_fixture',
                      next_step='Подтверждён только stdout-oracle этого профиля; совместимость игр и графики не проверялась.')
    return {**common, 'status': 'compatibility_problem' if failed else 'verified_launch' if verified else 'launch_unverified',
            'exit_code': baseline.get('exit_code'), 'timed_out': baseline.get('timed_out', False),
            'failure_class': baseline.get('failure', {}).get('failure_class', 'UNKNOWN')}
