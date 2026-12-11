"""Git diff -> prompt files -> OpenAI Responses API -> validated draft."""
import argparse
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.error
import urllib.request

from tools.validate_output import validate

ROOT = Path(__file__).resolve().parent
TEMPLATES = ROOT / 'output/prompt-template-pack'
API_URL = 'https://api.openai.com/v1/responses'


class AppError(Exception):
    pass


def git(repo, *args):
    try:
        result = subprocess.run(
            ['git', '-c', 'core.quotepath=false', *args], cwd=repo,
            capture_output=True, encoding='utf-8', errors='replace', timeout=30)
    except FileNotFoundError as exc:
        raise AppError('Git이 설치되어 있는지 확인하세요.') from exc
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AppError('Git 실행에 실패했습니다. 경로와 실행 시간을 확인하세요.') from exc
    if result.returncode:
        raise AppError('Git 명령에 실패했습니다. 저장소 루트와 충돌 상태를 확인하세요.')
    return result.stdout


def mask(text, key=''):
    if key:
        text = text.replace(key, '[REDACTED]')
    text = re.sub(r'-----BEGIN [^-\n]*PRIVATE KEY-----[\s\S]*?-----END [^-\n]*PRIVATE KEY-----',
                  '[REDACTED PRIVATE KEY]', text)
    text = re.sub(r'\b(?:sk-[A-Za-z0-9_-]{8,}|gh[pousr]_[A-Za-z0-9_]{8,}|github_pat_[A-Za-z0-9_]+)\b',
                  '[REDACTED TOKEN]', text)
    text = re.sub(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}', '[REDACTED EMAIL]', text)
    text = re.sub(r'''(?im)((?:[\w.-]*(?:api[_-]?key|password|passwd|secret|token)[\w.-]*)["']?\s*[:=]\s*)([^\r\n]+)''',
                  r'\1[REDACTED]', text)
    return text


def collect(repo, staged):
    top = Path(git(repo, 'rev-parse', '--show-toplevel').strip()).resolve()
    if top != repo.resolve():
        raise AppError('Git 프로젝트 루트에서 실행하거나 --repo에 루트를 지정하세요.')
    status = git(repo, 'status', '--porcelain')
    args = ['diff', '--no-ext-diff', '--no-textconv', '--no-color']
    if staged:
        args.append('--cached')
    return status, git(repo, *args)


def prepare_diff(diff, safe, max_files, max_lines):
    if not safe:
        return diff, False
    blocks = re.split(r'(?m)(?=^diff --git )', diff)
    kept = []
    partial = False
    for block in blocks:
        if not block.strip():
            continue
        header = block.splitlines()[0]
        # Exclude likely secret files before sending; quoted paths are handled conservatively.
        if re.search(r'(?i)(?:[/\\]|\s)(?:\.env(?:[.\s"/]|$)|[^\s/]*\.(?:pem|key|p12)\b|credentials\b|id_rsa\b)', header):
            partial = True
            continue
        if len(kept) >= max_files:
            partial = True
            continue
        kept.append(block)
    clean = mask(''.join(kept))
    lines = clean.splitlines()
    if len(lines) > max_lines:
        clean = '\n'.join(lines[:max_lines])
        partial = True
    if len(clean) > 40000:
        clean = clean[:40000]
        partial = True
    return clean, partial


def build_payload(args, status, diff, partial, key):
    instructions = (TEMPLATES / 'instructions/common.md').read_text(encoding='utf-8')
    instructions += '\n\n' + (TEMPLATES / f'prompts/{args.mode}.md').read_text(encoding='utf-8')
    source = {
        '생성 모드': args.mode,
        '변경 상태': '있음',
        'Git 상태': status,
        'Diff': diff,
        'Diff 범위': ('일부 diff' if partial else '전체 diff') + (' (staged)' if args.staged else ' (unstaged)'),
        '변경 배경': args.why or '미제공',
        '실제 테스트 결과': args.test_result or '미제공',
        '팀 컨벤션': '기본값 사용',
        '커밋 본문': '포함',
    }
    if args.safe_mode:
        source = {name: mask(value, key) for name, value in source.items()}
    data = json.dumps(source, ensure_ascii=False)
    # Always remove the exact authentication key, even when safe mode is disabled.
    if key:
        data = data.replace(key, '[REDACTED]')
        instructions = instructions.replace(key, '[REDACTED]')
    if len(data) > 120000:
        raise AppError('입력이 너무 큽니다. 변경을 나누거나 안전 모드를 사용하세요.')
    payload = {'model': args.model, 'instructions': instructions, 'input': data,
               'max_output_tokens': args.max_tokens, 'store': False}
    if args.temperature is not None:
        payload['temperature'] = args.temperature
    return payload


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise AppError('API 리디렉션을 차단했습니다. 공식 API 주소를 확인하세요.')


def call_api(payload, key, timeout):
    request = urllib.request.Request(API_URL, data=json.dumps(payload).encode('utf-8'),
                                     headers={'Authorization': 'Bearer ' + key,
                                              'Content-Type': 'application/json'}, method='POST')
    try:
        opener = urllib.request.build_opener(NoRedirect())
        with opener.open(request, timeout=timeout) as response:
            raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            raise AppError('API 응답이 너무 큽니다.')
        data = json.loads(raw)
    except urllib.error.HTTPError as exc:
        messages = {400: '요청 또는 모델 파라미터가 지원되지 않습니다. --temperature 생략도 확인하세요.',
                    401: 'API 키 인증 실패. 환경변수의 키를 확인하세요.',
                    403: '모델 또는 프로젝트 접근 권한이 없습니다.',
                    404: '모델을 찾을 수 없습니다. --model을 확인하세요.',
                    429: '요청 한도 또는 API 사용 잔액을 확인하세요.'}
        exc.close()
        raise AppError(f'HTTP {exc.code}: ' + messages.get(exc.code, 'API 서버 오류. 나중에 다시 시도하세요.')) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AppError('네트워크 연결 또는 요청 시간 초과 오류입니다.') from exc
    except (ValueError, UnicodeError) as exc:
        raise AppError('API 응답을 JSON으로 읽을 수 없습니다.') from exc
    if not isinstance(data, dict) or data.get('status') != 'completed':
        raise AppError('API 응답이 완료되지 않았습니다. 토큰 한도 또는 제공자 상태를 확인하세요.')
    chunks = []
    if not isinstance(data.get('output'), list):
        raise AppError('API 응답의 output 구조가 올바르지 않습니다.')
    for item in data['output']:
        if isinstance(item, dict) and item.get('type') == 'message':
            if not isinstance(item.get('content'), list):
                raise AppError('API 메시지 구조가 올바르지 않습니다.')
            for content in item['content']:
                if isinstance(content, dict) and content.get('type') == 'output_text' and isinstance(content.get('text'), str):
                    chunks.append(content['text'])
    if not chunks:
        raise AppError('API 응답에 생성된 텍스트가 없습니다.')
    return '\n'.join(chunks).strip()


def parser():
    p = argparse.ArgumentParser(description='Git 변경으로 커밋/PR 초안을 생성합니다. 원격 저장소를 수정하지 않습니다.')
    p.add_argument('mode', choices=['commit', 'pr'])
    p.add_argument('--repo', type=Path, default=Path.cwd())
    p.add_argument('--staged', action='store_true', help='git diff --cached 사용')
    p.add_argument('--model', default='gpt-4.1-mini')
    p.add_argument('--temperature', type=float, default=None, help='생략 시 API 기본값 사용; 모델 지원 여부 확인')
    p.add_argument('--max-tokens', type=int, default=1500)
    p.add_argument('--timeout', type=int, default=60)
    p.add_argument('--safe-mode', action=argparse.BooleanOptionalAction, default=True)
    p.add_argument('--max-files', type=int, default=10)
    p.add_argument('--max-lines', type=int, default=200)
    p.add_argument('--why', default='')
    p.add_argument('--test-result', default='')
    p.add_argument('--dry-run', action='store_true', help='API 호출 없이 전송할 JSON 확인')
    return p


def run(argv=None):
    args = parser().parse_args(argv)
    calls = 0
    try:
        if min(args.max_tokens, args.timeout, args.max_files, args.max_lines) <= 0:
            raise AppError('토큰·시간·파일·줄 제한은 양수여야 합니다.')
        if args.temperature is not None and (not math.isfinite(args.temperature) or not 0 <= args.temperature <= 2):
            raise AppError('temperature는 0~2 사이의 유한한 값이어야 합니다.')
        status, diff = collect(args.repo, args.staged)
        if not status.strip():
            print('변경 사항이 없습니다. 초안을 생성하지 않습니다.')
            return 0
        if not diff.strip():
            raise AppError('선택한 범위에 diff가 없습니다. staged는 --staged를 사용하세요. 새 파일은 검토 후 git add가 필요합니다.')
        if any(line.startswith('??') for line in status.splitlines()):
            print('[INFO] 미추적 파일의 내용은 포함하지 않습니다.', file=sys.stderr)
        key = os.getenv('OPENAI_API_KEY') or os.getenv('AI_API_KEY') or ''
        clean, partial = prepare_diff(diff, args.safe_mode, args.max_files, args.max_lines)
        if not clean.strip():
            raise AppError('안전 처리 후 전송할 diff가 없습니다.')
        # Mask and bound metadata; excluded file names may remain but not their contents.
        status = mask(status, key) if args.safe_mode else status
        if len(status) > 8000:
            status = status[:8000]
            partial = True
        payload = build_payload(args, status, clean, partial, key)
        if args.dry_run:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 0
        if not key:
            raise AppError('OPENAI_API_KEY 또는 AI_API_KEY 환경변수가 설정되지 않았습니다.')
        original = payload['instructions']
        for attempt in range(2):
            calls += 1
            result = call_api(payload, key, args.timeout)
            result = mask(result, key) if args.safe_mode else result.replace(key, '[REDACTED]')
            errors = validate(result, args.mode)
            if partial and '범위 안내: 제공된 일부 diff만 반영한 초안입니다.' not in result:
                errors.append('Include the required partial-diff scope notice')
            if not errors:
                print(result)
                return 0
            if attempt == 0:
                print('[INFO] 출력 형식 검증 실패. 한 번 재생성합니다.', file=sys.stderr)
                payload['instructions'] = original + '\n직전 형식 오류를 피해서 새 초안을 작성하세요: ' + '; '.join(errors)
        raise AppError('두 번의 생성 결과가 출력 규칙을 충족하지 못했습니다. 프롬프트와 토큰 한도를 확인하세요.')
    except (AppError, OSError, UnicodeError) as exc:
        message = str(exc) if isinstance(exc, AppError) else '파일 읽기 또는 문자 처리 오류. 경로와 UTF-8 인코딩을 확인하세요.'
        print('[ERROR] ' + message, file=sys.stderr)
        return 1
    finally:
        print(f'[INFO] API 호출 횟수: {calls}', file=sys.stderr)


if __name__ == '__main__':
    raise SystemExit(run())
