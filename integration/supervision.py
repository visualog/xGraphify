"""Read-only projection of one explicitly linked Codex supervision automation."""
from datetime import datetime, timezone
import json
import os
import re
import stat
import tomllib

MAX_BYTES = 64 * 1024
DECISIONS = {
    'proceed': '진행할 단계 확인',
    'overlap': '대상 프로젝트에서 같은 작업을 진행 중이라 건너뜀',
    'no_change': '확인함 · 작업 변화 없음',
    'blocked': '차단됨 · 필요한 조건 확인',
    'complete': '승인된 작업 범위 완료',
}
WORK_STATES = {'pass': '검증 통과', 'fail': '검증 실패', 'partial': '일부 검증'}


def _read(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_BYTES:
            raise ValueError('Invalid supervision input')
        raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError('Oversized supervision input')
        return raw


def _id(value):
    return isinstance(value, str) and re.fullmatch(r'[a-zA-Z0-9_-]{1,100}', value) is not None


def _instant(value, now):
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None or parsed > now:
        raise ValueError('Invalid supervision time')
    return parsed.astimezone(timezone.utc)


def _minutes(rule):
    if not isinstance(rule, str):
        return None
    match = re.fullmatch(r'FREQ=(MINUTELY|HOURLY);INTERVAL=([1-9][0-9]{0,3})', rule)
    if match:
        return int(match[2]) * (60 if match[1] == 'HOURLY' else 1)
    return None


def projection(project_id, config_path, receipt_path=None, *, label=None, now=None):
    """Only the configured input files are read. No prompt or chat body is exposed."""
    now = now or datetime.now(timezone.utc)
    row = {'configuration': 'unknown', 'schedule_minutes': None, 'supervisor_thread_id': None,
           'configuration_checked_at': None, 'supervisor_label': label, 'last_run': None, 'last_work': None,
           'receipt_state': 'unavailable'}
    try:
        config = tomllib.loads(_read(config_path).decode())
        aid, tid = config['id'], config['target_thread_id']
        if not _id(aid) or not _id(tid) or config.get('kind') != 'heartbeat':
            raise ValueError('Not a linked heartbeat')
        status = config['status']
        if status not in ('ACTIVE', 'PAUSED'):
            raise ValueError('Unknown automation status')
        row.update(configuration=status.lower(), schedule_minutes=_minutes(config.get('rrule')),
                   supervisor_thread_id=tid, configuration_checked_at=now.isoformat())
    except (OSError, TypeError, ValueError, KeyError):
        return row

    if receipt_path is None:
        return row
    try:
        receipt = json.loads(_read(receipt_path))
        if (receipt['schema_version'] != 1 or receipt['project_id'] != project_id
                or receipt['automation_id'] != aid or receipt['supervisor_thread_id'] != tid):
            raise ValueError('Receipt is for another supervision link')
        started = _instant(receipt['started_at'], now)
        observed = _instant(receipt['observed_at'], now)
        if started > observed or not _id(receipt['run_id']):
            raise ValueError('Invalid supervision run')
        decision = receipt['decision']
        last_run = {'run_id': receipt['run_id'], 'started_at': started.isoformat(),
                    'observed_at': observed.isoformat(), 'decision': decision,
                    'reason': DECISIONS[decision]}
        work = receipt.get('last_work')
        last_work = None
        if work is not None:
            at = _instant(work['verified_at'], observed)
            sha, step, result = work['commit_sha'], work['step_id'], work['result']
            if not _id(step) or not isinstance(sha, str) or not re.fullmatch(r'[a-f0-9]{40}', sha):
                raise ValueError('Invalid work evidence')
            last_work = {'verified_at': at.isoformat(), 'commit_sha': sha,
                         'step_id': step, 'result': WORK_STATES[result]}
        row.update(last_run=last_run, last_work=last_work, receipt_state='observed')
    except FileNotFoundError:
        row['receipt_state'] = 'missing'
    except (OSError, ValueError, TypeError, KeyError):
        row['receipt_state'] = 'invalid'
    return row
