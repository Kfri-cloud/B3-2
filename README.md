# B3-2: Git 변경 설명용 프롬프트 템플릿

Git 변경 내용을 커밋 메시지와 PR 초안으로 설명하는 학습 프로젝트입니다.
현재는 **지침·입출력 템플릿과 오프라인 검증 도구**까지 준비되어 있습니다.
LLM API 생성 CLI, API 인증·오류 처리·안전 모드는 아직 구현하지 않았습니다.

## 처음 실행하기

Python 3.10 이상과 Git이 필요합니다. 외부 Python 패키지는 필요하지 않습니다.

```powershell
cd D:\github\B3-2
python -m unittest discover -s tests -v
python tools/validate_output.py commit output/prompt-template-pack/examples/commit-example.md
python tools/validate_output.py pr output/prompt-template-pack/examples/pr-example.md
```

이 명령은 저장된 예시와 Git 입력 수집을 검증합니다. AI를 호출하거나 새 커밋/PR 문구를 생성하지 않습니다. 테스트는 별도 임시 Git 저장소를 만들며 프로젝트 변경 이력을 수정하지 않습니다.

## 실제 프롬프트 사용

1. `output/prompt-template-pack/inputs/change-input.md`를 복사해 Git 상태·diff·변경 배경·테스트 결과를 채웁니다.
2. 공통 지침 `instructions/common.md`와 작업 프롬프트 `prompts/commit.md` 또는 `prompts/pr.md`를 입력과 함께 AI에 전달합니다.
3. 응답을 파일로 저장한 뒤 검증 도구에 파일 경로를 전달합니다. 형식 PASS만으로 내용 정확성이 보장되지는 않습니다.

템플릿 사용법: [템플릿 README](output/prompt-template-pack/README.md)

## 자료

- [테스트 결과 및 재현 방법](docs/test-report.md)
- [직접 할 두 가지와 스토리 양식](docs/next-steps-and-story.md)
- 학습 가이드·발표·동료 평가 자료: `output/study/`

원문 PDF, 임시 렌더링 파일, 로컬 비밀 값은 Git 추적에서 제외합니다.
