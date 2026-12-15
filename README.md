# B3-2: Git 변경 설명 도우미

Python CLI가 Git 변경을 수집하고 파일로 관리하는 프롬프트를 OpenAI Responses API 또는 Anthropic Messages API에 전달해 커밋 메시지 또는 PR 초안을 출력합니다. 형식 실패 시 한 번만 재생성합니다. 실제 commit, push, PR 등록은 하지 않습니다.

## PowerShell 실행 화면과 결과 해설

[평가 18문항 답변과 실험 방법](docs/README.md) · [실행 원문](docs/evidence/runs.txt) · [출력 검사 코드](tools/validate_output.py)

> 아래 화면과 코디세이·Anthropic 사용법은 로컬 확장 버전 기준이다. 이 문서 커밋에는 실행 코드 변경이 포함되지 않았다. `python main.py --help`에 `--provider`가 없다면 해당 버전에서는 아래 코디세이 명령을 사용할 수 없다.

코디세이의 Claude Haiku 4.5(`claude-haiku-4`)로 실습했다. 같은 CLI를 복사한 별도 Git 프로젝트 루트에서 `greet.py` 한 줄만 바꿨다. 이름 앞뒤 공백을 지우고, 남은 글자가 없으면 이름으로 `Guest`를 쓰는 변경이다. 화면의 노란 줄은 실행 명령이고 하늘색 `Exit code`는 PowerShell에서 확인한 종료 코드다.

### 1. 커밋 메시지는 어떻게 나오는가?

![PowerShell에서 커밋 제목과 변경 요약 두 개가 출력된 결과](docs/evidence/message.png)

`python main.py commit --provider codyssey`를 실행하면 `--- Commit Message ---` 아래에 제목과 본문이 나온다. 이 예시는 제목 34자, 변경 요약 2개다. API 요청 1회 후 종료 코드 0으로 끝났고 Git 기록은 바뀌지 않았다.

### 2. PR 초안에서 무엇을 확인해야 하는가?

![PowerShell에서 PR 제목과 Why, What, How to Test가 출력된 결과](docs/evidence/pull-request.png)

`python main.py pr --provider codyssey --max-tokens 512`의 결과다. 제목은 22자이고 Why, What, How to Test에 상위 불릿이 각각 1개, 2개, 2개 있다. 배경을 입력하지 않아 Why에는 확인 요청이 나왔다. 테스트 방법은 제안이므로 통과 기록으로 인용하면 안 된다.

### 3. 형식 검사를 통과하면 그대로 써도 되는가?

![커밋과 PR 형식 검사 통과 및 실제 인사 함수의 반환값](docs/evidence/validation.png)

두 초안 모두 형식 검사를 통과했다. 다만 PR의 What에는 빈 문자열이면 `Guest`를 반환한다고 적혀 있다. 실제로는 이름을 `Guest`로 바꾸고 **`Hello, Guest`를 반환한다.** 검토자는 이 차이를 고친 뒤 초안을 사용해야 한다.

### 4. 키가 없거나 변경이 없으면 어떻게 되는가?

![변경이 있지만 OpenAI 키가 없어 종료 코드 1로 중단된 화면](docs/evidence/missing-key.png)

**키 누락** — OpenAI 키 두 종류를 테스트 프로세스에서만 제외했다. 변경이 있어도 인증 정보가 없으면 오류를 출력하고 종료 코드 1을 반환한다. 저장된 코디세이 키는 건드리지 않았다.

![깨끗한 Git 상태와 변경 사항 없음 안내](docs/evidence/no-changes.png)

**변경 없음** — `git status --short` 결과가 비어 있다. 생성할 내용이 없어 정상 종료한다. 두 경우 모두 API 호출은 0회다.

### 5. 토큰 상한을 낮추면 어떻게 되는가?

![토큰 상한 32로 두 번 실행했을 때 모두 응답 미완료로 종료된 화면](docs/evidence/limit.png)

같은 PR 요청에서 상한 32는 두 번 모두 응답이 끝나지 않아 초안을 출력하지 못했다. 상한 512에서는 두 번 모두 위와 같은 393자 초안을 얻었다. **상한은 답변을 생성할 수 있는 최대 토큰 수**다. 글자 수를 지정하거나 더 긴 답변을 보장하지 않는다.

### 코디세이 수업용 API 사용하기

코디세이 콘솔에서 발급한 Anthropic 호환 키를 사용합니다. 아래 명령은 학교 서버 `https://copa.codyssey.kr/v1/messages`에 기본 모델 `claude-haiku-4`로 요청합니다. `--prompt`는 키를 화면에 표시하거나 저장하지 않습니다. 매번 직접 입력하거나 같은 PowerShell 세션의 `CODYSSEY_API_KEY`를 설정하고 `--prompt`를 생략할 수 있습니다.

```powershell
python tools/check_api.py --provider codyssey --save-key
python main.py commit --provider codyssey --dry-run
python main.py commit --provider codyssey
```

첫 명령은 짧은 연결 검사로 토큰을 사용합니다. 두 번째 명령은 전송할 내용을 로컬에서 보여 줍니다. 마지막 명령은 Git 변경을 학교 서버로 전송합니다. 학교 키는 `--provider codyssey`에서만 입력하세요.

Windows에서 첫 명령은 인증에 성공한 키를 현재 계정의 자격 증명 관리자에 저장합니다. 새 터미널에서도 `--prompt` 없이 사용할 수 있습니다. 키를 교체할 때도 첫 명령을 사용하세요. 직접 입력한 키, `CODYSSEY_API_KEY` 환경변수, 저장된 키 순으로 우선합니다. 공용 계정에서는 저장 대신 `--prompt`를 사용하세요.

저장한 키를 이 PC에서 지우려면 `python tools/check_api.py --provider codyssey --forget-key`를 실행하세요. 환경변수와 코디세이 콘솔에서 발급한 키는 그대로 유지됩니다.

### 공식 Anthropic API 사용하기

PowerShell에서 첫 줄을 실행하고 키를 입력한 뒤 나머지 명령을 같은 창에서 실행합니다. 연결 검사는 짧은 유료 요청 1회를 보내며 Git 변경은 포함하지 않습니다.

```powershell
$secretKey = Read-Host "Anthropic API key" -AsSecureString
$env:ANTHROPIC_API_KEY = [System.Net.NetworkCredential]::new("", $secretKey).Password
python tools/check_api.py --provider anthropic
python main.py commit --provider anthropic --dry-run
```

전송 내용을 검토한 후 `--dry-run`을 빼면 Claude Haiku 4.5로 초안을 생성합니다. `pr`에도 같은 옵션을 사용합니다. 제공자를 생략하면 main.py는 OpenAI를 사용하고 검사 도구는 ANTHROPIC_API_KEY가 있으면 Anthropic을 우선합니다.

**검증 범위** — 코디세이에서 실제 커밋·PR 초안 생성을 확인했습니다. OpenAI와 Anthropic 공식 서버의 성공 응답은 이번 실습에서 검증하지 않았습니다.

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
