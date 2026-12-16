# B3-2: Git 변경 설명 도우미

이 Python 도구는 Git 변경을 읽고 AI에 요청해 커밋 메시지와 PR 초안을 터미널에 출력합니다. 형식 검사를 통과하지 못하면 한 번 더 요청합니다. 작성자가 결과를 검토한 뒤 Git으로 커밋과 푸시를 진행하고 GitHub에서 PR을 엽니다.

## 평가용 키로 실시간 시연하기

프로젝트 루트에서 다음 명령을 실행하고 안내가 나오면 코디세이 평가용 키를 한 번 입력합니다.

```powershell
python output/evaluation/demo.py
```

임시 Git 저장소에서 인사 함수의 동작을 확인한 뒤 실제 코디세이 API로 커밋 메시지와 PR 초안을 차례로 생성합니다. 입력한 키는 저장하지 않습니다. 보통 2회, 형식 재시도를 포함하면 최대 4회 호출합니다. 토큰 없이 연습하려면 명령 끝에 `offline`을 붙입니다.

[발표 PDF](output/evaluation/B3-2.pdf) · [발표 메모](output/evaluation/발표메모.md) · [시연 코드](output/evaluation/demo.py)

## 실행 옵션을 바꾸면 초안이 어떻게 달라질까?

**같은 변경으로 코디세이 Claude Haiku 4.5에 조건별로 두 번씩 요청했다.** 입력은 `greet.py`에 `name = name.strip() or "Guest"`를 추가한 한 줄이다. 아래 명령은 저장한 실행 로그 8건의 초안 길이를 다시 계산하고 완성된 초안의 형식을 검사한다. API 키와 네트워크 없이 실행할 수 있다.

```powershell
python tools/compare_runs.py
```

| 실험 | 변경 전 | 변경 후 | 실제 출력에서 확인한 차이 |
|---|---|---|---|
| 커밋 · 출력 상한 512 고정 | `--temperature 0.1` → 131자, 131자 | `--temperature 0.9` → 128자, 128자 | 제목에 `fix:`가 추가됐고 본문의 “greet 함수 로직 개선”이 “반환값 로직 개선”으로 바뀌었다. |
| PR · temperature 생략 | `--max-tokens 32` → 두 번 모두 미완료 | `--max-tokens 512` → 393자, 393자 | 32에서는 초안을 출력하지 않고 종료했다. 512에서는 Why, What, How to Test와 테스트 제안까지 나왔다. |

[커밋 비교 원문](docs/evidence/temperature.txt) · [PR 비교 원문](docs/evidence/runs.txt) · [같은 입력을 만드는 실습](docs/README.md) · [비교 코드](tools/compare_runs.py)

![PowerShell에서 저장된 8건을 비교한 결과. 커밋은 131자와 128자, PR은 미완료와 393자](docs/evidence/comparison.png)

### 설계에서 가장 중요했던 다섯 가지 판단

1. **CLI 옵션과 재현성** — 모델과 diff를 고정하고 한 번에 한 옵션만 바꾸기 위해 값을 명령행으로 받는다. 코드 수정 없이 커밋 표현과 PR 완성 여부를 따로 실험하고 팀원이 같은 명령으로 조건을 재현할 수 있다.
2. **temperature와 표현의 결합도** — 값을 낮추면 유력한 다음 토큰에 선택이 집중돼 용어를 일관되게 쓰기 쉽다. 높이면 무작위성이 커져 창의적인 표현이 나올 수 있지만 제목과 본문이 서로 다른 관점으로 변경을 설명할 수 있다. 이번 0.9 결과에서 제목은 입력 처리, 마지막 불릿은 반환값을 강조했다. 높은 값이 항상 더 다양한 결과를 만든다고 단정할 수는 없다.
3. **max_tokens와 출력 잘림** — 입력과 출력이 모델의 컨텍스트 한도를 공유한다. 긴 diff가 입력 공간을 많이 쓰면 출력 상한을 늘려도 PR 끝부분이 잘리거나 요청이 거절될 수 있다. 먼저 관련 변경만 선택하고, 입력이 짧은데도 응답이 중단되면 출력 상한을 높인다.
4. **프롬프트에 넣는 근거** — Git 상태와 범위는 빠진 파일을 식별하고 diff는 What의 실제 동작을 설명하는 데 쓴다. 변경 이유는 `--why`, 실행한 검증은 `--test-result`로 받는다. 코드만 보고 의도나 테스트 통과 여부를 추측하지 않도록 분리했다.
5. **후처리와 재생성** — 불릿 기호는 로컬에서 정확히 제어할 수 있어 추가 호출 없이 고친다. 반면 73자 제목을 강제로 자르면 “제외” 같은 핵심 조건이 사라질 수 있다. 의미의 정확도를 지키기 위해 원본 diff와 오류를 보내 다시 요약하고 형식을 재검사한다. 비용과 대기 시간을 고려해 재생성은 한 번으로 제한한다.

## PowerShell 실행 화면과 결과 해설

[평가 18문항 답변과 실험 방법](docs/README.md) · [실행 원문](docs/evidence/runs.txt) · [출력 검사 코드](tools/validate_output.py)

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

## 파라미터 비교 실험과 설계 근거

### 두 옵션의 비교 실험을 어떻게 반복하는가?

커밋은 출력 상한을 512로 고정했고 PR은 temperature를 생략했다. 아래 네 명령은 [같은 한 줄 변경](docs/README.md)을 코디세이 `claude-haiku-4`에 실제로 전송한다. 각 명령을 두 번 실행해 비교한다. 키를 저장하지 않았다면 각 명령 끝에 `--prompt`를 붙인다.

```powershell
python main.py commit --provider codyssey --temperature 0.1 --max-tokens 512
python main.py commit --provider codyssey --temperature 0.9 --max-tokens 512
python main.py pr --provider codyssey --max-tokens 32
python main.py pr --provider codyssey --max-tokens 512
```

| temperature | 1차 초안 | 2차 초안 | 실제 제목 | 두 번째 불릿 |
|---|---:|---:|---|---|
| 0.1 | 131자 | 131자 | greet 함수에서 입력값 공백 제거 및 기본값 처리 | greet.py의 greet 함수 로직 개선 |
| 0.9 | 128자 | 128자 | fix: greet 함수에서 입력값 공백 제거 및 기본값 처리 | greet.py의 반환값 로직 개선 |

초안 길이는 헤더부터 마지막 불릿까지 내부 줄바꿈을 LF 한 글자로 계산했다. 명령, 로그, 마지막 줄바꿈은 제외했다. 네 번 모두 요청 1회로 형식 검사를 통과했다. 0.9의 제목은 접두사로 5자 길어졌지만 본문이 짧아져 전체는 3자 줄었다. 각 조건 안에서는 두 결과가 같았다. 이 표본만으로 높은 값이 항상 더 다양하거나 짧다고 결론 내릴 수 없다.

![PowerShell에서 temperature 0.1을 두 번 실행한 결과](docs/evidence/temperature-0.1.png)

![PowerShell에서 temperature 0.9를 두 번 실행한 결과](docs/evidence/temperature-0.9.png)

**주의점** — 모델마다 지원하는 temperature 범위가 다르다. 옵션을 생략하면 요청에도 이 필드를 넣지 않는다. 0으로 지정해도 동일한 문구가 보장되지는 않는다. 결과의 사실 정확도는 원본 diff와 대조한다.

### max_tokens와 컨텍스트 한도는 어떻게 다른가?

`--max-tokens`는 한 요청의 **출력 예산**이다. 모델의 컨텍스트 한도에는 시스템 지침, Git 상태, diff, 배경과 테스트 정보 등 입력과 생성 출력이 함께 들어간다. 예를 들어 한도가 8,000토큰이고 입력이 7,000토큰이면 단순 계산으로 출력에 남는 공간은 1,000토큰이다. 이때 1,500을 요청하면 제공자에 따라 요청이 거절되거나 출력이 중간에 끝날 수 있다. 예시 숫자는 실습 모델의 사양이 아니다.

기본값 1,500은 PR의 세 섹션과 테스트 설명에 여유를 둔 시작값이다. 32에서 멈추고 512에서 완성된 이번 PR처럼 입력이 짧으면 상한을 늘려 본다. diff가 길면 먼저 `--staged`로 관련 변경만 고르고 `--max-lines`로 입력을 줄인다. 입력이 잘리면 변경 근거가 빠지고, 출력이 잘리면 How to Test 같은 마지막 섹션이 빠질 수 있다. [Anthropic의 컨텍스트 설명](https://platform.claude.com/docs/en/build-with-claude/context-windows)

### 언제 후처리하고 언제 재생성하는가?

| 상황 | 처리 | 선택 이유 |
|---|---|---|
| 커밋의 코드 펜스, 불릿 기호, 빈 줄 | `format_commit()`에서 정리 | 의미를 유지하며 결과를 일정하게 제어할 수 있다. 추가 호출 비용과 대기 시간이 없다. |
| 커밋 제목 73자, 변경 요약 3개, PR 섹션 순서 오류 | `validate()`의 오류를 지침에 추가해 한 번 재생성 | 제목 끝을 자르거나 세 번째 변경을 버리면 중요한 조건이 사라진다. 원래 diff를 바탕으로 다시 요약하게 하고 같은 검사기를 통과해야 출력한다. |
| 재생성도 실패 | 오류와 호출 횟수를 남기고 종료 | 비용과 지연을 최대 2회 요청으로 제한한다. 사실 정확성은 사람이 확인한다. |
| 인증 실패, 네트워크 오류, 미완료 응답 | 재생성 없이 종료 | 형식 지침을 바꿔도 해결되지 않으므로 키, 연결 또는 토큰 예산을 먼저 확인한다. |

**코드의 책임 분리** — `collect()`는 Git 범위를 읽고 `call_api()`는 인증과 HTTP 응답을 처리한다. 제공자 주소가 바뀌어도 Git 수집을 고칠 필요가 없고, 모의 응답으로 재시도 동작을 테스트할 수 있다. `build_payload()`는 프롬프트에 생성 규칙과 근거를 넣는다. 출력 표기를 정리한 뒤 [검사기](tools/validate_output.py)가 실제 길이와 구조를 독립적으로 판정한다.

## 코디세이 수업용 API 사용하기

코디세이 콘솔에서 발급한 Anthropic 호환 키를 사용합니다. 아래 명령은 학교 서버 `https://copa.codyssey.kr/v1/messages`에 기본 모델 `claude-haiku-4`로 요청합니다. `--prompt`는 키를 화면에 표시하거나 저장하지 않습니다. 매번 직접 입력하거나 같은 PowerShell 세션의 `CODYSSEY_API_KEY`를 설정하고 `--prompt`를 생략할 수 있습니다.

```powershell
python tools/check_api.py --provider codyssey --save-key
python main.py commit --provider codyssey --dry-run
python main.py commit --provider codyssey
```

첫 명령은 짧은 연결 검사로 토큰을 사용합니다. 두 번째 명령은 전송할 내용을 로컬에서 보여 줍니다. 마지막 명령은 Git 변경을 학교 서버로 전송합니다. 학교 키는 `--provider codyssey`에서만 입력하세요.

Windows에서 첫 명령은 인증에 성공한 키를 현재 계정의 자격 증명 관리자에 저장합니다. 새 터미널에서도 `--prompt` 없이 사용할 수 있습니다. 키를 교체할 때도 첫 명령을 사용하세요. 직접 입력한 키, `CODYSSEY_API_KEY` 환경변수, 저장된 키 순으로 우선합니다. 공용 계정에서는 저장 대신 `--prompt`를 사용하세요.

저장한 키를 이 PC에서 지우려면 `python tools/check_api.py --provider codyssey --forget-key`를 실행하세요. 환경변수와 코디세이 콘솔에서 발급한 키는 그대로 유지됩니다.

저장하지 않고 현재 PowerShell 세션에서만 사용하려면 다음과 같이 설정한다.

```powershell
$key = Read-Host "Codyssey API key" -AsSecureString
$env:CODYSSEY_API_KEY = [System.Net.NetworkCredential]::new("", $key).Password
Remove-Variable key
python main.py commit --provider codyssey
$LASTEXITCODE
```

변경이 없으면 `변경 사항이 없습니다. 초안을 생성하지 않습니다.`와 함께 0이 출력된다. 변경이 있고 키를 찾지 못하면 1이다.

## 공식 Anthropic API 사용하기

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
| `--provider` | 기본 `openai`, 선택 `anthropic` 또는 `codyssey` |
| `--model` | OpenAI `gpt-4.1-mini`, Anthropic `claude-haiku-4-5`, 코디세이 `claude-haiku-4` |
| `--temperature` | 기본 생략. 지원 모델에서만 0~2 값 지정 |
| `--max-tokens` | 기본 1500. OpenAI에는 `max_output_tokens`, Anthropic과 코디세이에는 `max_tokens`로 전달 |
| `--timeout` | 요청당 60초 |
| `--safe-mode` / `--no-safe-mode` | 안전 모드 기본 ON |
| `--max-files` / `--max-lines` | 안전 모드에서 최대 10개 파일 / 200줄 |
| `--why` | 변경 배경; 없으면 미제공 |
| `--test-result` | 실제 테스트 결과; 없으면 미제공 |
| `--dry-run` | 키 없이 요청 JSON 확인; API 호출 0회 |

`git add` 후에는 `--staged`를 붙이세요. unstaged와 staged를 합치거나 이전 커밋 전체를 PR 범위로 수집하지 않습니다. 미추적 파일 내용도 자동으로 읽지 않습니다. PR 초안은 선택한 diff 범위만 설명합니다.

## 실제 커밋·PR 출력과 형식 검사

[PowerShell 실행 원문](docs/evidence/runs.txt)에서 초안 부분을 발췌했다. 진단 로그는 stderr, 초안은 stdout에 출력된다.

```text
--- Commit Message ---
fix: greet 함수에서 입력값 공백 제거 및 기본값 처리

- name 입력값의 앞뒤 공백을 제거하고 빈 문자열일 경우 "Guest"로 대체
- greet.py에 유효성 검사 로직 추가
```

```text
--- PR Title ---
greet 함수에 입력값 정제 로직 추가

--- PR Body ---
## Why
- 확인 필요: 변경 배경이 제공되지 않았습니다.

## What
- `greet()` 함수의 name 매개변수에 `.strip()` 처리 추가
- 빈 문자열 입력 시 기본값 "Guest" 반환하도록 변경

## How to Test
- 미실행: 테스트 결과가 제공되지 않았습니다.
- 제안(미실행): 다음 케이스로 검증 필요
  - `greet("  Alice  ")` → "Hello, Alice" 확인
  - `greet("")` 또는 `greet("   ")` → "Hello, Guest" 확인
  - `greet("Bob")` → "Hello, Bob" 확인 (기존 동작 유지)
```

**경계값 예시** — 공백과 접두사를 포함해 커밋 제목은 72자까지 통과하고 73자부터 실패한다. PR 제목은 80자까지 통과하고 81자부터 실패한다. 커밋 본문이 있으면 변경 요약 불릿 1~2개를 허용한다. 범위 안내는 별도로 센다. PR에 각 불릿이 있어도 `What → Why → How to Test` 순서는 `Incorrect section order`로 실패한다. 올바른 순서는 `Why → What → How to Test`다. [경계값과 순서 테스트](tests/test_templates.py)

**제출 전 확인** — diff가 뒷받침하는 동작인지, 변경 이유가 작성자의 의도와 맞는지, 테스트 제안을 통과 기록처럼 쓰지 않았는지 살핀다. 예를 들어 위 초안의 “미실행”은 “실행 여부 미확인”으로 고치는 게 정확하다. 입력하지 않은 배경이나 특정 팀원의 책임을 추측한 문장도 뺀다.

## 안전·비용 정책

- 키는 환경변수, 숨김 입력, 코디세이용 Windows 자격 증명 관리자에서 읽습니다. 프롬프트는 근거를 diff·배경·테스트 정보로 제한합니다. 전송 전 마스킹은 CLI가 담당하고 사용자는 `--dry-run`으로 삭제 줄과 파일명에 키나 개인정보가 남지 않았는지 확인합니다.
- 안전 모드는 .env, 개인 키 파일 등 일부 파일의 diff를 제외합니다. 파일명은 status에 남을 수 있습니다.
- 알려진 토큰 패턴, 이메일, password/token/secret 등의 할당값을 마스킹합니다. 모든 비밀정보를 탐지하지는 못하므로 dry-run도 검토하세요.
- 최대 10개 파일·200줄·40,000자 diff로 제한합니다. 제한되면 일부 범위임을 프롬프트와 결과에 표시합니다. 아주 큰 Git diff 자체의 수집량까지 제한하는 스트리밍 구현은 아닙니다.
- 기본 1회 요청, 형식 오류일 때만 추가 1회입니다. 네트워크·인증·응답 완료 실패는 자동 재시도하지 않습니다. 호출 횟수를 로그에 출력합니다.
- OpenAI Responses 요청에만 `store: false`를 전송합니다. 데이터 처리는 제공자별 정책을 확인하세요.
- temperature 미지원 모델에서는 해당 옵션을 빼세요. 토큰 수는 글자 수와 다릅니다.
- 형식 검사는 자동화했지만 사실 정확성과 모든 보안 규칙은 사람이 확인해야 합니다.

## 오류 안내

| 상황 | 확인할 것 |
|---|---|
| 변경 없음 | 작은 변경 후 다시 실행 |
| 선택 범위에 diff 없음 | staged는 --staged; 새 파일은 검토 후 해당 파일만 git add |
| 키 누락 | 선택한 제공자의 키 설정 또는 `--prompt` 사용. 호출 0회 |
| HTTP 400 | 요청 형식과 지원 파라미터 확인. temperature 생략 후 비교 |
| HTTP 401 | 키가 만료·폐기됐는지, 제공자가 맞는지 확인 |
| HTTP 402 / 403 | 각각 결제·잔여량과 모델 접근 권한 확인 |
| HTTP 404 | 모델 ID와 요청 주소 확인 |
| HTTP 429 | 호출 한도 확인 후 잠시 기다렸다가 실행 |
| 네트워크·시간 초과 | 연결과 프록시를 확인하고 지연이 길면 `--timeout` 조정 |
| JSON 해석 실패 | 예상한 API 응답인지 확인하고 키나 원문을 공개하지 않기 |
| 불완전한 응답 | 토큰 한도 또는 제공자 상태 |
| 두 번 모두 형식 실패 | 템플릿·입력·토큰 한도 |

## 학습 자료

- [최종 확인 및 직접 할 두 가지](docs/final-handoff.md)
- [테스트 결과](docs/test-report.md)
- [프롬프트 파일 사용법](output/prompt-template-pack/README.md)
- [스토리 양식](docs/next-steps-and-story.md)
- 발표·평가 자료: output/study/

API 구현 근거: [공식 시작 가이드](https://developers.openai.com/api/docs/quickstart), [Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create), [GPT-4.1 mini](https://developers.openai.com/api/docs/models/gpt-4.1-mini). 모델 지원과 계정 권한은 실제 실행 시 확인합니다.
