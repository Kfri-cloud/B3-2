"""Check an API key in the current terminal with one small real request."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import codyssey_key
from main import PROVIDERS, AppError, api_key, call_api, make_request_body, validate_anthropic_key


def run(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--provider', choices=PROVIDERS,
                        default='anthropic' if api_key('anthropic') else 'openai')
    parser.add_argument('--model')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--prompt', action='store_true', help='환경변수 대신 키를 숨김 입력합니다.')
    action.add_argument('--save-key', action='store_true', help='코디세이 키를 입력하고 인증 후 Windows에 저장합니다.')
    action.add_argument('--forget-key', action='store_true', help='Windows에 저장된 코디세이 키를 삭제합니다.')
    args = parser.parse_args(argv)
    try:
        if (args.save_key or args.forget_key) and args.provider != 'codyssey':
            parser.error('키 저장 및 삭제는 --provider codyssey 에서만 지원합니다.')
        if args.forget_key:
            try:
                codyssey_key.forget()
            except OSError:
                print('Windows 자격 증명 삭제에 실패했습니다.')
                return 1
            print('Windows에 저장된 코디세이 키가 없습니다. 환경변수는 변경하지 않았습니다.')
            return 0
        key = api_key(args.provider, args.prompt or args.save_key)
    except AppError as exc:
        print(str(exc))
        return 1
    if not key:
        print(f'{args.provider} API 키 미설정: 키를 입력한 동일한 터미널에서 실행하세요.')
        return 1
    payload = make_request_body(args.provider, args.model, 'Reply only with OK.', 32)
    try:
        if args.provider != 'openai':
            validate_anthropic_key(key)
        print(f"{args.provider} / {payload['model']} 연결을 실제 요청 1회로 확인합니다.")
        call_api(payload, key, 30, diagnostic=True, provider=args.provider)
    except AppError as exc:
        print('연결 실패: ' + str(exc))
        return 1
    print('연결 성공: API 인증과 모델 응답을 확인했습니다.')
    if args.save_key:
        try:
            codyssey_key.save(key)
        except OSError:
            print('Windows 자격 증명 저장에 실패했습니다. --prompt로 직접 입력하세요.')
            return 1
        print('Windows 자격 증명 관리자에 저장했습니다. 다음부터 --prompt를 생략하세요.')
    return 0


if __name__ == '__main__':
    raise SystemExit(run())
