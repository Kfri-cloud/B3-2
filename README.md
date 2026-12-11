# B3-2: Git 변경 설명 도우미

Python CLI가 Git 변경을 수집하고 파일로 관리하는 프롬프트를 OpenAI Responses API에 전달해 커밋 메시지 또는 PR 초안을 출력합니다. 형식 실패 시 한 번만 재생성합니다. 실제 commit, push, PR 등록은 하지 않습니다.

**검증 상태:** 로컬·모의 API 테스트 완료. 실제 API 키를 사용한 라이브 호출은 미검증입니다. 모델 접근 권한과 사용 가능 잔액은 본인 계정에서 확인해야 합니다.

## 설치와 빠른 확인

Python 3.10 이상과 Git이 필요합니다. 표준 라이브러리만 사용하므로 pip 설치는 없습니다.

```powershell
cd D:\github\B3-2
python -m unittest discover -s tests -v
python main.py --help
```

다른 경로에 clone했다면 해당 폴더로 이동하세요. Git 루트에서 실행하거나 `--repo`로 프로젝트 루트를 지정합니다.

## 처음 사용할 순서

1. 기존 파일을 작게 수정합니다. 새 파일만 있다면 검토 후 해당 파일을 git add하고 `--staged`를 사용합니다.
2. 키 없이 전송 내용을 미리 봅니다.

```powershell
python main.py pr --dry-run --why "변경 이유" --test-result "미실행"
```

3. PowerShell에서 키를 화면과 명령 기록에 직접 남기지 않고 환경변수로 설정합니다.

```powershell
$secretKey = Read-Host "OpenAI API key" -AsSecureString
$env:OPENAI_API_KEY = [System.Net.NetworkCredential]::new("", $secretKey).Password
Remove-Variable secretKey
```

4. 초안을 생성합니다. 실제 API 호출은 과금될 수 있습니다.

```powershell
python main.py commit --why "변경 이유" --test-result "미실행"
python main.py pr --why "변경 이유" --test-result "실행한 명령과 실제 결과"
```

테스트하지 않았다면 `미실행`이라고 쓰세요. 설명 문구를 테스트 사실처럼 그대로 넣지 마세요. 키는 현재 터미널 세션에 적용됩니다. `AI_API_KEY`도 대체 변수로 지원하며 둘 다 있으면 `OPENAI_API_KEY`를 우선합니다. `.env` 파일을 자동으로 읽지는 않습니다.

## 옵션

| 옵션 | 기본값 / 역할 |
|---|---|
| `commit` / `pr` | 생성할 초안 종류 |
| `--repo` | 현재 폴더; Git 루트 경로 |
| `--staged` | 미지정 시 unstaged diff, 지정 시 staged diff |
| `--model` | `gpt-4.1-mini` |
| `--temperature` | 기본 생략. 지원 모델에서만 0~2 값 지정 |
| `--max-tokens` | 1500; API의 max_output_tokens로 전달 |
| `--timeout` | 요청당 60초 |
| `--safe-mode` / `--no-safe-mode` | 안전 모드 기본 ON |
| `--max-files` / `--max-lines` | 안전 모드에서 최대 10개 파일 / 200줄 |
| `--why` | 변경 배경; 없으면 미제공 |
| `--test-result` | 실제 테스트 결과; 없으면 미제공 |
| `--dry-run` | 키 없이 요청 JSON 확인; API 호출 0회 |

`git add` 후에는 `--staged`를 붙이세요. unstaged와 staged를 합치거나 이전 커밋 전체를 PR 범위로 수집하지 않습니다. 미추적 파일 내용도 자동으로 읽지 않습니다. PR 초안은 선택한 diff 범위만 설명합니다.

## 출력 예시

가상의 변경에 대한 예시이며 라이브 API 실행 결과가 아닙니다.

```text
--- Commit Message ---
fix: 빈 이름에 기본 인사말 적용

- greeting.py에서 이름 앞뒤의 공백을 제거
- 이름이 비어 있으면 방문자 호칭의 인사말 반환
```

PR 출력은 [예시 파일](output/prompt-template-pack/examples/pr-example.md)을 참고하세요. 로그는 stderr, 초안은 stdout으로 분리됩니다. 사용 전 원본 diff와 대조하세요.

## 안전·비용 정책

- 키는 환경변수로만 받으며 인증 헤더 외 입력에서 실제 키 값은 항상 제거합니다.
- 안전 모드는 .env, 개인 키 파일 등 일부 파일의 diff를 제외합니다. 파일명은 status에 남을 수 있습니다.
- 알려진 토큰 패턴, 이메일, password/token/secret 등의 할당값을 마스킹합니다. 모든 비밀정보를 탐지하지는 못하므로 dry-run도 검토하세요.
- 최대 10개 파일·200줄·40,000자 diff로 제한합니다. 제한되면 일부 범위임을 프롬프트와 결과에 표시합니다. 아주 큰 Git diff 자체의 수집량까지 제한하는 스트리밍 구현은 아닙니다.
- 기본 1회 요청, 형식 오류일 때만 추가 1회입니다. 네트워크·인증·응답 완료 실패는 자동 재시도하지 않습니다. 호출 횟수를 로그에 출력합니다.
- `store: false`를 전송합니다. 이것이 제공자의 모든 데이터 처리 정책을 없애는 뜻은 아닙니다.
- temperature 미지원 모델에서는 해당 옵션을 빼세요. 토큰 수는 글자 수와 다릅니다.
- 형식 검사는 자동화했지만 사실 정확성과 모든 보안 규칙은 사람이 확인해야 합니다.

## 오류 안내

| 상황 | 확인할 것 |
|---|---|
| 변경 없음 | 작은 변경 후 다시 실행 |
| 선택 범위에 diff 없음 | staged는 --staged; 새 파일은 검토 후 해당 파일만 git add |
| 환경변수 없음 / HTTP 401 | 현재 터미널의 키 설정 |
| HTTP 400 / 404 | 모델 이름과 지원 옵션 |
| HTTP 403 / 429 | 접근 권한·사용 한도·잔액 |
| 네트워크·시간 초과 | 연결·프록시·timeout |
| 불완전한 응답 | 토큰 한도 또는 제공자 상태 |
| 두 번 모두 형식 실패 | 템플릿·입력·토큰 한도 |

## 학습 자료

- [최종 확인 및 직접 할 두 가지](docs/final-handoff.md)
- [테스트 결과](docs/test-report.md)
- [프롬프트 파일 사용법](output/prompt-template-pack/README.md)
- [스토리 양식](docs/next-steps-and-story.md)
- 발표·평가 자료: output/study/

API 구현 근거: [공식 시작 가이드](https://developers.openai.com/api/docs/quickstart), [Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create), [GPT-4.1 mini](https://developers.openai.com/api/docs/models/gpt-4.1-mini). 모델 지원과 계정 권한은 실제 실행 시 확인합니다.
