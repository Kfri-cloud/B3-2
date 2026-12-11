"""Offline format validation only; does not call or evaluate an LLM."""
import argparse
from pathlib import Path


def validate(text, mode):
    errors = []
    if '{{' in text or '}}' in text:
        errors.append('Unfilled placeholder')
    lines = text.strip().splitlines()
    header = '--- Commit Message ---' if mode == 'commit' else '--- PR Title ---'
    limit = 72 if mode == 'commit' else 80
    if len(lines) < 2 or lines[0] != header:
        return errors + ['Missing output header or title']
    if not lines[1].strip() or len(lines[1]) > limit:
        errors.append(f'Title must be nonempty and at most {limit} characters')
    if lines[1].startswith(('#', '---', '```', '- ')):
        errors.append('Title must be plain text')
    if len(lines) > 2 and lines[2].strip():
        errors.append('Title must occupy exactly one line')
    if mode == 'commit':
        body = [line for line in lines[2:] if line.strip()]
        if body and not all(line.startswith('- ') and line[2:].strip() for line in body):
            errors.append('Commit body must contain nonempty bullets')
        changes = [line for line in body if not line.startswith('- 범위 안내:')]
        if body and not 1 <= len(changes) <= 2:
            errors.append('Commit body must summarize 1 or 2 changes')
    if mode == 'pr':
        if '--- PR Body ---' not in lines:
            errors.append('Missing PR body marker')
        positions = []
        for name in ('Why', 'What', 'How to Test'):
            heading = '## ' + name
            if lines.count(heading) != 1:
                errors.append('Missing or duplicate section: ' + name)
                continue
            start = lines.index(heading)
            positions.append(start)
            end = next((i for i in range(start + 1, len(lines))
                        if lines[i].startswith('## ')), len(lines))
            if not any(line.startswith('- ') and line[2:].strip()
                       for line in lines[start + 1:end]):
                errors.append('Missing bullet: ' + name)
        if positions != sorted(positions):
            errors.append('Incorrect section order')
        if positions and '--- PR Body ---' in lines and lines.index('--- PR Body ---') > min(positions):
            errors.append('PR body marker must precede sections')
    return errors


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['commit', 'pr'])
    parser.add_argument('file', type=Path)
    args = parser.parse_args()
    issues = validate(args.file.read_text(encoding='utf-8'), args.mode)
    print('\n'.join(issues) if issues else 'PASS: output format')
    raise SystemExit(bool(issues))
