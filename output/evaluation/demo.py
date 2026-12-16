"""Create an isolated greeting example and run the actual B3-2 CLI."""
from pathlib import Path
import argparse
import os
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import main


def run():
    parser = argparse.ArgumentParser(description="코디세이 키를 한 번 입력해 커밋과 PR을 실시간 생성합니다.")
    parser.add_argument("mode", nargs="?", choices=["live", "offline", "commit", "pr"], default="live")
    parser.add_argument("--prompt", action="store_true", help="실시간 모드는 항상 키를 숨김 입력합니다.")
    args = parser.parse_args()
    if args.mode == "offline" and args.prompt:
        parser.error("offline 모드에는 키가 필요하지 않습니다.")
    with tempfile.TemporaryDirectory(prefix="b32-demo-") as work:
        def git(*params):
            subprocess.run(["git", *params], cwd=work, check=True)

        def cli(*params, key=None):
            print("\n> python main.py", *params, "--repo <임시 저장소>", flush=True)
            env = dict(os.environ, PYTHONIOENCODING=sys.stdout.encoding or "utf-8")
            if key is not None:
                env["CODYSSEY_API_KEY"] = key
            return subprocess.run([sys.executable, str(ROOT / "main.py"), *params,
                                   "--repo", work], cwd=ROOT, env=env).returncode

        git("init", "-q")
        path = Path(work) / "greet.py"
        before = 'def greet(name):\n    return "Hello, " + name\n'
        path.write_text(before, encoding="utf-8")
        git("add", "greet.py")
        git("-c", "user.name=Demo", "-c", "user.email=demo@example.invalid",
            "-c", "commit.gpgsign=false", "commit", "-qm", "baseline")
        print("[1/3] 임시 Git 저장소에서 변경 전 상태를 확인합니다.", flush=True)
        code = cli("commit", "--dry-run")
        if code:
            return code
        print("\n[2/3] API로 보낼 변경과 인사 함수 실행 결과입니다.", flush=True)
        path.write_text(before.replace("    return", '    name = name.strip() or "Guest"\n    return'), encoding="utf-8")
        git("--no-pager", "diff", "--", "greet.py")
        results = subprocess.check_output(
            [sys.executable, "-c", "from greet import greet; print(greet('   ')); print(greet('  A  '))"],
            cwd=work, text=True).splitlines()
        if results != ["Hello, Guest", "Hello, A"]:
            print("예시 함수 검증 실패. API를 호출하지 않았습니다.", file=sys.stderr)
            return 1
        evidence = f"공백만 입력한 결과 {results[0]} / 앞뒤 공백이 있는 A의 결과 {results[1]}"
        print(evidence, flush=True)
        if args.mode == "offline":
            print("\n[3/3] 오프라인 연습 · 저장된 로그만 비교합니다.", flush=True)
            return subprocess.run([sys.executable, str(ROOT / "tools/compare_runs.py")], cwd=ROOT).returncode
        modes = ("commit", "pr") if args.mode == "live" else (args.mode,)
        print("\n[3/3] 코디세이 실시간 생성 · claude-haiku-4", flush=True)
        print("평가용 키를 붙여넣고 Enter를 누르세요. 입력은 보이지 않으며 저장되지 않습니다.", flush=True)
        print(f"예상 API 요청 {len(modes)}회, 형식 재시도 포함 최대 {2 * len(modes)}회입니다.", flush=True)
        try:
            key = main.api_key("codyssey", prompt=True)
            if not key:
                raise main.AppError("키가 비어 있어 API를 호출하지 않았습니다.")
            main.validate_anthropic_key(key)
        except main.AppError as exc:
            print(f"[오류] {exc}", file=sys.stderr)
            return 1
        for mode in modes:
            params = ["--provider", "codyssey", "--max-tokens", "512"]
            if mode == "pr":
                params += ["--why", "공백만 입력해도 이름이 비지 않도록 기본 호칭을 사용합니다.",
                           "--test-result", evidence]
            code = cli(mode, *params, key=key)
            if code:
                print(f"{mode} 생성 실패. 다시 실행하려면 python output/evaluation/demo.py {mode}")
                return code
            print(f"[완료] {mode} 실시간 응답과 출력 형식 검사를 확인했습니다.", flush=True)
        return 0


if __name__ == "__main__":
    raise SystemExit(run())
