"""Git 변경을 근거로 커밋 메시지와 PR 초안을 만든다.

코디세이 claude-haiku-4 실험 기록 (docs/evidence, 같은 greet.py 변경, 조건별 2회)
  commit --max-tokens 512: --temperature 0.1은 131자, 0.9는 fix: 접두사를 포함한 128자.
  pr 기본 temperature: --max-tokens 32는 미완료, 512는 세 섹션을 갖춘 393자.
글자 수는 줄바꿈을 포함한 초안 길이이며 토큰 수와 다르다. 조건별 관측값은
실행할 때마다 달라질 수 있다. python tools/compare_runs.py로 저장된 결과를 확인한다.
"""
import argparse
import getpass
import warnings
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
from tools import codyssey_key

ROOT = Path(__file__).resolve().parent
TEMPLATES = ROOT / 'output/prompt-template-pack'
API_URL = 'https://api.openai.com/v1/responses'
SCOPE_NOTICE = '- 범위 안내: 제공된 일부 diff만 반영한 초안입니다.'


def format_commit(text, partial):
    """Normalize presentation only. Leave ambiguous responses for validation."""
    lines = [line.strip() for line in text.strip().splitlines()]
    if len(lines) >= 2 and lines[-1] == '```' and lines[0] in ('```', '```text', '```markdown', '```md'):
        lines = lines[1:-1]
    lines = [line for line in lines if line]
    header = '--- Commit Message ---'
    if lines and lines[0] == header:
        lines.pop(0)
    elif not lines or not re.match(r'^(feat|fix|docs|refactor|test|chore)(\([^)]+\))?!?:\s+\S', lines[0]):
        return text
    if not lines:
        return text
    title = lines[0]
    body = [re.sub(r'^[*•-]\s+', '- ', line) for line in lines[1:]]
    if partial and body and not any(line.startswith('- 범위 안내:') for line in body):
        body.append(SCOPE_NOTICE)
    return '\n'.join([header, title, '', *body]).strip()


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
    """Git 상태와 범위로 누락된 변경을 구분하고, diff로 What의 근거를 제공한다.

    diff만으로 추측하기 어려운 의도(Why)와 실제 검증 결과(How to Test)는
    별도 입력으로 받는다. 미제공과 미실행을 구별해 테스트 통과를 지어내지 않게 한다.
    """
    instructions = (TEMPLATES / 'instructions/common.md').read_text(encoding='utf-8')
    instructions += '\n\n' + (TEMPLATES / f'prompts/{args.mode}.md').read_text(encoding='utf-8')
    if args.mode == 'commit':
        instructions += ('\n\n커밋 모드에서는 Why와 테스트 정보가 없어도 해당 안내는 쓰지 않는다. '
                         '첫 줄은 정확히 --- Commit Message ---, 둘째 줄은 72자 이내 제목, '
                         '셋째 줄은 빈 줄, 이후 변경 요약은 각 줄을 "- "로 시작해 1~2줄만 쓴다. '
                         '코드 펜스, 하위 불릿, 별도 설명은 쓰지 않는다.')
        if partial:
            instructions += '\n변경 요약 다음에 아래 한 줄을 그대로 추가한다.\n' + SCOPE_NOTICE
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
    payload = make_request_body(args.provider, args.model, data, args.max_tokens)
    payload['instructions' if args.provider == 'openai' else 'system'] = instructions
    if args.temperature is not None:
        # 낮은 temperature는 유력한 토큰에 확률을 집중한다. 높이면 무작위성과
        # 표현의 창의성이 늘 수 있지만 문장 간 결합도와 용어 일관성이 약해질 수 있다.
        # 0도 명시적인 설정이므로 제공자 기본값을 쓰는 None과 구분한다.
        payload['temperature'] = args.temperature
    return payload


PROVIDERS = ('openai', 'anthropic', 'codyssey')


def api_key(provider, prompt=False):
    if prompt:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('error', getpass.GetPassWarning)
                return getpass.getpass(f'{provider} API key: ').strip()
        except (EOFError, KeyboardInterrupt, getpass.GetPassWarning) as exc:
            raise AppError('숨김 입력을 완료하지 못했습니다. 대화형 터미널에서 실행하세요.') from exc
    if provider == 'codyssey':
        try:
            return os.getenv('CODYSSEY_API_KEY') or codyssey_key.load()
        except (OSError, UnicodeError) as exc:
            raise AppError('Windows 자격 증명을 읽지 못했습니다. --prompt로 직접 입력하세요.') from exc
    if provider == 'anthropic':
        return os.getenv('ANTHROPIC_API_KEY') or ''
    return os.getenv('OPENAI_API_KEY') or os.getenv('AI_API_KEY') or ''


def make_request_body(provider, model, text, limit):
    """max_tokens는 출력 토큰 상한이다. 작으면 PR 끝의 테스트 절차가 잘릴 수 있다.

    입력과 출력은 컨텍스트 한도를 공유한다. 긴 diff는 먼저 범위를 줄인다.
    기본 1500은 PR 세 섹션을 위한 여유이며 값을 높여도 긴 답이 보장되지는 않는다.
    """
    if provider in ('anthropic', 'codyssey'):
        default = 'claude-haiku-4' if provider == 'codyssey' else 'claude-haiku-4-5'
        return {'model': model or default, 'max_tokens': limit,
                'messages': [{'role': 'user', 'content': text}]}
    return {'model': model or 'gpt-4.1-mini', 'input': text,
            'max_output_tokens': limit, 'store': False}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise AppError('API 리디렉션을 차단했습니다. 공식 API 주소를 확인하세요.')


def anthropic_bad_request(response, key, diagnostic):
    fallback = 'Anthropic 요청 거부. 모델명, 요청 설정 및 API 크레딧을 확인하세요.'
    try:
        body = json.loads(response.read(16384))
    except (OSError, ValueError):
        return 'JSON 오류 응답을 읽지 못했습니다. 네트워크나 프록시 설정을 확인하세요.'
    error = body.get('error') if isinstance(body, dict) else None
    if not isinstance(error, dict) or not isinstance(error.get('message'), str):
        return 'Anthropic 표준 오류 형식이 아닙니다. 네트워크나 프록시 설정을 확인하세요.'
    message = error['message']
    if 'credit balance is too low' in message.lower():
        return 'Anthropic API 크레딧 잔액이 부족합니다.'
    if any(term in message.lower() for term in ('spend limit', 'usage limit', 'spending limit')):
        return 'Anthropic 조직 또는 워크스페이스의 API 사용 한도에 도달했습니다.'
    # Only the fixed probe may display details. Draft requests can contain private diffs.
    if not diagnostic:
        return fallback
    detail = mask(f"{error.get('type', 'error')} - {message}", key)
    detail = ''.join(c if c.isprintable() else ' ' for c in detail)
    return '서버 진단: ' + re.sub(r'sk-ant-[\w-]*', '[REDACTED]', detail)[:400]


def validate_anthropic_key(key):
    if len(key) < 2:
        reason = '입력된 문자가 2개 미만입니다. 키 전체를 다시 복사하세요.'
    elif '*' in key or '•' in key or '…' in key:
        reason = '가려진 키로 보입니다. 발급 시 저장한 원본 키를 사용하세요.'
    elif '"' in key or "'" in key:
        reason = '따옴표가 포함되어 있습니다. 키만 복사하세요.'
    elif any(c.isspace() for c in key):
        reason = '공백 또는 줄바꿈이 포함되어 있습니다.'
    elif not key.isascii() or not key.isprintable():
        reason = '특수 문자 또는 제어 문자가 포함되어 있습니다. 터미널에서 우클릭으로 붙여넣어 보세요.'
    else:
        return
    raise AppError('API 키 입력 오류. ' + reason)


def call_api(payload, key, timeout, *, diagnostic=False, provider=None):
    anthropic = 'messages' in payload
    if anthropic:
        validate_anthropic_key(key)
    url = 'https://api.anthropic.com/v1/messages' if anthropic else API_URL
    headers = ({'x-api-key': key, 'anthropic-version': '2023-06-01'} if anthropic
               else {'Authorization': 'Bearer ' + key})
    if provider == 'codyssey':
        url = 'https://copa.codyssey.kr/v1/messages'
        headers = {'Authorization': 'Bearer ' + key, 'anthropic-version': '2023-06-01'}
    headers['Content-Type'] = 'application/json'
    request = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'),
                                     headers=headers, method='POST')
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
        if anthropic:
            messages[402] = 'Anthropic API 결제 정보를 확인하세요.'
            messages[429] = 'Anthropic 요청 한도를 초과했습니다. 잠시 후 다시 시도하세요.'
            messages[529] = 'Anthropic 서버가 혼잡합니다. 잠시 후 다시 시도하세요.'
            if exc.code == 400:
                messages[400] = anthropic_bad_request(exc, key, diagnostic)
        if provider == 'codyssey':
            messages[401] = '코디세이 콘솔에서 활성 상태인 Anthropic 호환 키를 확인하세요.'
            messages[402] = '코디세이 콘솔의 잔여 토큰과 사용 한도를 확인하세요.'
            messages[403] = '코디세이 키의 모델 접근 권한을 확인하세요.'
        exc.close()
        raise AppError(f'HTTP {exc.code}: ' + messages.get(exc.code, 'API 서버 오류. 나중에 다시 시도하세요.')) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AppError('네트워크 연결 또는 요청 시간 초과 오류입니다.') from exc
    except (ValueError, UnicodeError) as exc:
        raise AppError('API 응답을 JSON으로 읽을 수 없습니다.') from exc
    if anthropic:
        if isinstance(data, dict) and data.get('stop_reason') == 'max_tokens':
            raise AppError('출력 토큰 상한에서 응답이 잘렸습니다. --max-tokens를 늘려 다시 실행하세요.')
        if (not isinstance(data, dict) or data.get('stop_reason') != 'end_turn'
                or not isinstance(data.get('content'), list)):
            raise AppError('Anthropic 응답이 완료되지 않았습니다. 토큰 한도를 확인하세요.')
        text = '\n'.join(block['text'] for block in data['content']
                         if isinstance(block, dict) and block.get('type') == 'text'
                         and isinstance(block.get('text'), str)).strip()
        if not text:
            raise AppError('Anthropic 응답에 생성된 텍스트가 없습니다.')
        return text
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
    p = argparse.ArgumentParser(
        description='Git 변경으로 커밋/PR 초안을 생성합니다. 원격 저장소를 수정하지 않습니다.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            '같은 diff와 모델에서 옵션 하나만 바꾸면 코드 수정 없이 실험 조건을 재현할 수 있습니다.\n'
            '  python main.py commit --provider codyssey --temperature 0.1 --max-tokens 512\n'
            '  python main.py commit --provider codyssey --temperature 0.9 --max-tokens 512\n'
            '  python main.py pr --provider codyssey --max-tokens 32\n'
            '  python main.py pr --provider codyssey --max-tokens 512\n'
            '저장된 결과 비교 (API 호출 없음)  python tools/compare_runs.py'))
    p.add_argument('mode', choices=['commit', 'pr'])
    p.add_argument('--repo', type=Path, default=Path.cwd())
    p.add_argument('--staged', action='store_true', help='git diff --cached 사용')
    p.add_argument('--provider', choices=PROVIDERS, default='openai')
    p.add_argument('--prompt', action='store_true', help='API 키를 숨김 입력합니다.')
    p.add_argument('--model')
    p.add_argument('--temperature', type=float, default=None,
                   help='낮으면 일관성, 높으면 표현 다양성이 커지는 경향이 있습니다. 생략 시 모델 기본값을 씁니다.')
    p.add_argument('--max-tokens', type=int, default=1500,
                   help='응답의 최대 토큰 수(기본 1500). 너무 작으면 PR 본문이 잘릴 수 있습니다.')
    p.add_argument('--timeout', type=int, default=60)
    p.add_argument('--safe-mode', action=argparse.BooleanOptionalAction, default=True)
    p.add_argument('--max-files', type=int, default=10)
    p.add_argument('--max-lines', type=int, default=200)
    p.add_argument('--why', default='', help='diff만으로 알기 어려운 변경 이유를 Why에 전달합니다.')
    p.add_argument('--test-result', default='', help='How to Test에 넣을 실제 결과 또는 미실행 여부를 전달합니다.')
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
        key = api_key(args.provider, args.prompt and not args.dry_run)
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
            if args.provider == 'codyssey':
                raise AppError('python tools/check_api.py --provider codyssey --save-key 로 키를 등록하거나 --prompt를 사용하세요.')
            name = 'ANTHROPIC_API_KEY' if args.provider == 'anthropic' else 'OPENAI_API_KEY 또는 AI_API_KEY'
            raise AppError(f'{name} 환경변수가 설정되지 않았습니다.')
        field = 'instructions' if args.provider == 'openai' else 'system'
        original = payload[field]
        # 후처리는 공백·불릿처럼 의미를 바꾸지 않는 부분만 제어해 추가 비용을 피한다.
        # 정확도를 위해 긴 제목이나 세 번째 변경을 잘라내지 않고 원본과 오류로 재생성한다.
        # 다시 검증하고 한 번만 재시도해 호출 비용과 대기 시간을 제한한다.
        for attempt in range(2):
            calls += 1
            result = call_api(payload, key, args.timeout, provider=args.provider)
            result = mask(result, key) if args.safe_mode else result.replace(key, '[REDACTED]')
            if args.mode == 'commit':
                result = format_commit(result, partial)
            errors = validate(result, args.mode)
            if partial and SCOPE_NOTICE not in result.splitlines():
                errors.append('일부 diff 범위 안내 누락. 필요한 줄은 ' + SCOPE_NOTICE)
            if not errors:
                print(result)
                return 0
            print(f'[INFO] {attempt + 1}차 검증 오류: ' + ' / '.join(errors), file=sys.stderr)
            if attempt == 0:
                print('[INFO] 출력 형식 검증 실패. 한 번 재생성합니다.', file=sys.stderr)
                payload[field] = original + '\n직전 형식 오류를 피해서 새 초안을 작성하세요: ' + '; '.join(errors)
        raise AppError('두 번 모두 형식 검증에 실패해 초안을 출력하지 않았습니다.')
    except (AppError, OSError, UnicodeError) as exc:
        message = str(exc) if isinstance(exc, AppError) else '파일 읽기 또는 문자 처리 오류. 경로와 UTF-8 인코딩을 확인하세요.'
        print('[ERROR] ' + message, file=sys.stderr)
        return 1
    finally:
        print(f'[INFO] API 호출 횟수: {calls}', file=sys.stderr)


if __name__ == '__main__':
    raise SystemExit(run())
