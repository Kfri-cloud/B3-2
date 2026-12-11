# 가상 입력 예시

실제 저장소를 수정하거나 테스트한 결과가 아닙니다. 출력 형태를 설명하기 위한 가상의 변경입니다.
커밋 예시를 만들 때는 생성 모드를 commit으로, PR 예시를 만들 때는 pr로 사용합니다.

## 생성 모드

pr

## 변경 상태

있음

## Git 상태

```text
 M greeting.py
```

## Diff

```diff
diff --git a/greeting.py b/greeting.py
--- a/greeting.py
+++ b/greeting.py
@@ -1,2 +1,5 @@
 def greet(name):
+    name = name.strip()
+    if not name:
+        return "안녕하세요, 방문자님!"
     return f"안녕하세요, {name}님!"
```

## Diff 범위

작업 트리의 전체 diff

## 변경 배경

공백만 입력하면 이름이 비어 보이는 인사말이 나와서, 빈 이름에는 기본 호칭을 사용하려고 한다.

## 실제 테스트 결과

미실행

## 팀 컨벤션

기본값 사용

## 커밋 본문

포함

## 추가 맥락

없음
