"""Compare the recorded Codyssey drafts without credentials or API calls."""
from pathlib import Path
import re
import sys

if __package__:
    from .validate_output import validate
else:
    from validate_output import validate


EVIDENCE = Path(__file__).resolve().parents[1] / 'docs' / 'evidence'


def read_runs(path, command):
    records = re.split(r'^> ', path.read_text(encoding='utf-8'), flags=re.MULTILINE)
    results = []
    for record in records:
        if not record.startswith(command + '\n'):
            continue
        lines = record.strip().splitlines()
        if lines[-1] == '[exit 1]' and any('응답이 완료되지 않았습니다' in line for line in lines):
            results.append(None)
            continue
        if lines[-1] != '[exit 0]':
            raise ValueError(f'{path.name}에서 예상하지 못한 종료 상태')
        draft = '\n'.join(line for line in lines[1:-1] if not line.startswith('[INFO]')).strip()
        issues = validate(draft, command.split()[2])
        if issues:
            raise ValueError(', '.join(issues))
        results.append(draft)
    if len(results) != 2:
        raise ValueError(f'{command} 실행 기록이 2개 필요합니다. 현재 {len(results)}개')
    return results


def report(folder=EVIDENCE):
    rows = ['코디세이 저장 로그 비교 (API 호출 0회, 길이는 줄바꿈 포함)']
    for temp in ('0.1', '0.9'):
        command = f'python main.py commit --provider codyssey --temperature {temp} --max-tokens 512'
        drafts = read_runs(folder / 'temperature.txt', command)
        rows.append(f'\n커밋 | temperature {temp} | max_tokens 512')
        for i, draft in enumerate(drafts, 1):
            if draft is None:
                raise ValueError('커밋 비교에 완성된 초안이 필요합니다.')
            rows.append(f'  {i}차  {len(draft)}자  {draft.splitlines()[1]}')
    for limit in (32, 512):
        command = f'python main.py pr --provider codyssey --max-tokens {limit}'
        drafts = read_runs(folder / 'runs.txt', command)
        rows.append(f'\nPR | max_tokens {limit} | temperature 기본값')
        for i, draft in enumerate(drafts, 1):
            result = '미완료 (종료 1)' if draft is None else f'{len(draft)}자  Why / What / How to Test 통과'
            rows.append(f'  {i}차  {result}')
    return '\n'.join(rows)


if __name__ == '__main__':
    try:
        print(report())
    except (ValueError, OSError) as error:
        sys.exit(f'비교 실패: {error}')
