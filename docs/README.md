# B3-2 동료평가 · Git 변경으로 커밋과 PR 초안 만들기

[실행 화면 전체 보기](../README.md) · [실험 원문](evidence/runs.txt) · [형식 검사기](../tools/validate_output.py)

**실습 조건** — Windows PowerShell에서 CLI와 템플릿을 별도 Git 저장소에 복사했다. 프로젝트 루트에서 아래 변경 한 줄로 실험했다. 코디세이 모델 ID는 `claude-haiku-4`이고 temperature는 비교 실험에서만 지정했다. `Exit code`는 PowerShell에서 확인한 프로세스 종료 코드다.

```diff
 def greet(name):
+    name = name.strip() or "Guest"
     return "Hello, " + name
```

## 항목 1 · 실행 결과 확인

| 질문 | 관찰한 결과 | 근거 |
|---|---|---|
| 1. 루트에서 커밋 메시지가 출력되는가? | 예. `commit` 실행 후 제목과 변경 요약 2개가 나왔다. 호출 1회, 종료 0이다. | [커밋 화면](evidence/message.png) |
| 2. PR 제목과 본문이 출력되는가? | 예. `pr` 실행 후 PR Title과 PR Body가 구분되어 나왔다. 원격 PR을 생성하지 않는다. | [PR 화면](evidence/pull-request.png) |
| 3. 키가 없으면 오류로 종료하는가? | 예. 변경을 남겨 둔 채 자식 프로세스에서만 `OPENAI_API_KEY`와 `AI_API_KEY`를 제외하고 OpenAI를 선택했다. 키 누락 오류, 호출 0회, 종료 1을 확인했다. | [오류 화면](evidence/missing-key.png) |
| 4. Git 변경이 없으면 안내하는가? | 예. 추적·미추적 변경이 모두 없으면 “변경 사항이 없습니다. 초안을 생성하지 않습니다.”가 나온다. 호출 0회, 종료 0이다. | [정상 종료 화면](evidence/no-changes.png) |
| 5. PR의 세 섹션에 불릿이 있는가? | 예. Why 1개, What 2개, How to Test 2개다. 들여쓴 테스트 예시 3개는 상위 불릿 수에서 제외했다. | [본문 확인](evidence/pull-request.png) |
| 6. 옵션 변경에 따른 차이가 반복되는가? | 커밋은 temperature 0.1에서 131자, 0.9에서 128자로 각각 두 번 재현했다. PR은 상한 32에서 두 번 모두 미완료, 512에서 두 번 모두 완료했다. | [temperature 로그](evidence/temperature.txt) · [32 실험](evidence/limit.png) · [512 실험](evidence/pull-request.png) |
| 7. 길이와 형식 규칙에 맞는가? | 예. 커밋 제목 34자(최대 72자), PR 제목 22자(최대 80자)다. 제목이 한 줄이고 본문 앞에 빈 줄이 있다. 커밋 요약은 1~2개, PR 섹션은 지정된 순서로 각 1개 이상이라는 조건을 충족했다. | [검사 결과](evidence/validation.png) |

### 6번 실험을 다시 해 보기

**저장된 결과만 확인할 때**는 프로젝트 루트에서 `python tools/compare_runs.py`를 실행한다. [비교 화면](evidence/comparison.png)에는 옵션별 두 번의 결과가 함께 표시된다. 코드가 실행 원문을 읽고 형식과 글자 수를 확인하므로 API 키가 필요 없다.

**새 결과를 생성할 때**는 아래 절차를 따른다.

프로젝트 루트에서 실행한다. 임시 폴더에 별도 Git 저장소를 만들고 인사 함수의 원본을 그곳에만 커밋한다. 코디세이 키를 저장하지 않았다면 각 생성 명령에 `--prompt`를 추가한다. 호출할 때마다 수업용 토큰을 사용한다.

```powershell
$demo = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
git init -q $demo
$file = Join-Path $demo greet.py
@('def greet(name):', '    return "Hello, " + name') | Set-Content $file -Encoding ascii
git -C $demo add greet.py
git -C $demo -c user.name=Demo -c user.email=demo@example.invalid commit -qm baseline
@('def greet(name):', '    name = name.strip() or "Guest"', '    return "Hello, " + name') | Set-Content $file -Encoding ascii
git -C $demo diff
foreach ($t in '0.1','0.9') {
    1..2 | ForEach-Object {
        python main.py commit --repo $demo --provider codyssey --temperature $t --max-tokens 512
    }
}
```

`--repo $demo`는 Git 변경을 읽을 위치를 방금 만든 연습 저장소로 지정한다. 캡처처럼 변경을 만들어 둔 저장소의 루트에서 직접 실행한다면 이 옵션은 생략한다.

**커밋 실험** — [0.1 화면](evidence/temperature-0.1.png)과 [0.9 화면](evidence/temperature-0.9.png)에서 제목 앞 `fix:` 유무와 마지막 불릿 표현이 달라졌다. 두 설정 모두 변경의 핵심인 공백 제거와 기본값을 유지했다. 각 설정에서 두 회의 초안이 일치했으나, 표본이 작아 다양성의 평균 차이를 추정하지 않았다. 최초 캡처는 저장 경로 오류로 기록이 불완전해 제외했고, [원문](evidence/temperature.txt)은 재실험 네 번의 전체 결과다.

저장된 키가 없다면 두 명령 끝에 각각 `--prompt`를 붙인다. 실험에서는 변경 내용과 모델을 고정하고 아래 순서로 두 차례 반복했다. 각 요청은 코디세이 토큰을 사용한다.

```powershell
python main.py pr --repo $demo --provider codyssey --max-tokens 32
python main.py pr --repo $demo --provider codyssey --max-tokens 512
```

| 상한 | 1차 | 2차 | 해석 |
|---|---|---|---|
| 32 | 종료 1 | 종료 1 | 완료되지 않은 응답을 거부했다. 일부 텍스트를 성공한 초안으로 표시하지 않았다. |
| 512 | 종료 0 · 393자 | 종료 0 · 393자 | 제목과 세 섹션, 테스트 제안까지 출력했다. |

글자 수는 제목·본문 구분선과 내부 줄바꿈을 포함하고 명령, 로그, 양끝 공백은 제외했다. 형식 검사는 [원문](evidence/runs.txt)에서 초안만 분리해 실행했다. 동일한 입력으로 다시 호출해도 문구와 글자 수는 달라질 수 있다.

## 항목 2 · 프로그램 설계

### 1. Git 수집과 API 호출을 왜 분리했는가?

`collect()`는 Git 루트와 변경 상태를 확인하고 기본적으로 `git diff`를 읽는다. `--staged`를 주면 `git diff --cached`를 읽는다. `call_api()`는 제공자별 주소, 인증, 응답 처리를 담당한다. 이렇게 나누면 Git 변경이 없을 때 네트워크 요청을 생략하고, Git 수집은 임시 저장소로, API 응답은 모의 데이터로 각각 테스트할 수 있다.

### 2. 프롬프트와 출력 규칙은 어떻게 나눴는가?

`build_payload()`가 [공통 지침](../output/prompt-template-pack/instructions/common.md)과 [커밋](../output/prompt-template-pack/prompts/commit.md) 또는 [PR](../output/prompt-template-pack/prompts/pr.md) 템플릿에 입력을 결합한다. 응답을 받은 뒤 `format_commit()`이 커밋의 표기와 공백을 정리하고 `validate()`가 제목 길이와 본문 구조를 검사한다. 프롬프트를 수정해도 같은 기준으로 전후 결과를 비교할 수 있다.

### 3. 파라미터를 CLI 옵션으로 만든 이유는?

명령을 기록해 두면 코드를 고치지 않고 같은 조건으로 다시 실행할 수 있다. 이번 실험에서는 `--max-tokens`만 바꿔 응답 완료 여부를 비교했다. 재현하려면 명령과 함께 입력 diff, 모델, 프롬프트 버전도 보관해야 한다.

### 4. 오류를 어떻게 처리했는가?

`run()`은 키가 없으면 요청 전에 중단한다. 네트워크 연결 실패, 시간 초과, HTTP 오류는 `AppError`로 변환해 표준 오류로 안내하고 1로 종료한다. 형식 오류만 한 번 더 생성한다. 인증 실패를 같은 키로 반복하지 않고, 호출 횟수를 보고 실패 지점을 구분할 수 있다. 변경이 전혀 없을 때는 정상 종료하고 미추적 파일만 있어 선택한 diff가 비면 범위를 확인하도록 안내한다.

## 항목 3 · AI 파라미터와 프롬프트

### 1. temperature를 바꾸면 무엇이 달라지는가?

낮추면 확률이 높은 표현에 선택이 집중되고 높이면 다양한 표현이 나올 가능성이 커진다. 커밋 제목처럼 일관성이 중요한 작업은 모델이 지원하는 낮은 값부터 비교한다. 낮은 값도 동일한 결과를 보장하지 않는다. PR 실험에서는 생략했고 커밋 실험에서는 0.1과 0.9를 비교했다.

### 2. max_tokens의 기준은 무엇인가?

생성 토큰 수의 상한이다. 기본값 1,500은 PR의 세 섹션과 테스트 설명까지 작성할 여유를 주는 설정이다. 이번 한 줄 변경에는 512로 충분했다. 더 큰 변경에서는 미완료 빈도와 사용량을 측정해 조절한다. 제목의 72자·80자 제한은 별도 검사기가 적용한다.

### 3. 프롬프트에 어떤 정보를 왜 넣었는가?

Git 상태는 파일 범위, diff는 실제 변경 근거, 생성 모드는 출력 형식을 결정한다. `--why`는 변경 배경을, `--test-result`는 실제 검사 결과를 전달한다. 일부만 보낸 경우 범위를 알린다. 이번 예시에서는 배경과 테스트 결과를 생략했기 때문에 Why에 확인 요청이 나왔다. 테스트 정보가 없다는 사실만으로 실제 미실행 여부까지 단정할 수는 없다.

### 4. 재생성과 후처리 중 무엇을 선택했는가?

두 방법을 나눠 쓴다. 코드 펜스 제거, 불릿 통일, 제목 뒤 빈 줄처럼 의미가 유지되는 수정은 로컬에서 처리한다. 긴 제목이나 변경 요약 3개를 임의로 잘라내면 정보가 사라질 수 있어 오류 항목을 알려 한 번 재생성한다. 다시 실패하면 초안을 내보내지 않는다. 토큰 상한으로 중단된 응답은 형식 검사 전에 거부한다.

## 항목 4 · 검토와 팀 적용

### 1. 형식 검사를 통과한 결과도 검토해야 하는 이유는?

![실제 함수 실행과 두 초안의 형식 검사](evidence/validation.png)

PR은 빈 문자열이면 `Guest`를 반환한다고 요약했다. 화면에서 `chr(32)`는 공백, `chr(65)`는 A다. 공백만 주면 실제 결과는 `Hello, Guest`이고 앞에 공백이 있는 A는 `Hello, A`가 된다. 리뷰할 때는 **“공백을 제거한 이름이 비면 Guest를 이름으로 사용한다”**로 고친다. 검사기는 문장 내용의 사실 여부까지 판단하지 않는다.

### 2. diff에 민감정보가 섞이는 상황과 예방책은?

설정 파일에 넣었던 키를 지워도 diff의 삭제 줄에 이전 값이 남을 수 있다. 로그나 테스트 데이터에는 이메일이 들어갈 수 있다. 기본 안전 모드는 일부 비밀 파일을 제외하고 키와 이메일 패턴을 가린다. 파일명과 낯선 형식의 비밀값은 남을 수 있어 `git diff --cached`와 `python main.py pr --provider codyssey --staged --dry-run`으로 전송 범위를 확인한다. 노출된 키는 폐기하고 재발급한다.

### 3. 팀에서 가장 먼저 개선할 기능은?

전송 직전에 의심되는 비밀값을 발견하면 요청을 차단하고 파일명과 줄 번호만 알려주는 기능을 우선한다. 잘못된 제목은 리뷰에서 고칠 수 있지만 외부로 보낸 키는 회수하기 어렵다. 가짜 키를 추가한 줄과 삭제한 줄 모두에서 API 호출 0회가 되는지 자동 테스트로 확인하겠다.
