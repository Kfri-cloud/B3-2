import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.validate_output import validate
from tools.compare_runs import report
import main

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / 'output/prompt-template-pack'


class OutputTests(unittest.TestCase):
    def test_recorded_comparisons(self):
        summary = report()
        for result in ('131자', '128자', '393자', '미완료 (종료 1)'):
            self.assertEqual(summary.count(result), 2)

    def setUp(self):
        self.commit = (PACK / 'examples/commit-example.md').read_text(encoding='utf-8')
        self.pr = (PACK / 'examples/pr-example.md').read_text(encoding='utf-8')

    def test_commit_example(self):
        self.assertEqual(validate(self.commit, 'commit'), [])

    def test_pr_example(self):
        self.assertEqual(validate(self.pr, 'pr'), [])

    def test_title_boundaries(self):
        for mode, sample, limit in [('commit', self.commit, 72), ('pr', self.pr, 80)]:
            lines = sample.splitlines()
            lines[1] = '가' * limit
            self.assertEqual(validate('\n'.join(lines), mode), [])
            lines[1] += '나'
            self.assertTrue(validate('\n'.join(lines), mode))

    def test_missing_sections(self):
        for section in ['Why', 'What', 'How to Test']:
            self.assertTrue(validate(self.pr.replace('## ' + section, '## Other'), 'pr'))

    def test_wrong_section_order(self):
        swapped = self.pr.replace('## Why', '## Temp').replace('## What', '## Why').replace('## Temp', '## What')
        self.assertEqual(validate(swapped, 'pr'), ['Incorrect section order'])

    def test_empty_bullets(self):
        self.assertTrue(validate(self.pr.replace('- ', ''), 'pr'))

    def test_placeholder(self):
        self.assertTrue(validate(self.commit + '\n{{missing}}', 'commit'))

    def test_multiline_title(self):
        lines = self.commit.splitlines()
        lines.insert(2, 'extra title line')
        self.assertTrue(validate('\n'.join(lines), 'commit'))

    def test_duplicate_section(self):
        self.assertTrue(validate(self.pr + '\n## Why\n- duplicate', 'pr'))

    def test_missing_body_marker(self):
        self.assertTrue(validate(self.pr.replace('--- PR Body ---', ''), 'pr'))

    def test_example_does_not_claim_test_success(self):
        self.assertIn('미실행: 테스트를 실행하지 않았습니다.', self.pr)
        self.assertNotIn('테스트 통과', self.pr)

    def test_git_input_and_sample_change(self):
        # Isolated repository: no changes to the user's project or real remote.
        (ROOT / 'tmp').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / 'tmp') as folder:
            def git(*args):
                proc = subprocess.run(['git', *args], cwd=folder,
                                      capture_output=True, encoding='utf-8')
                self.assertEqual(proc.returncode, 0, proc.stderr)
                return proc.stdout
            git('init', '-b', 'main')
            path = Path(folder) / 'greeting.py'
            path.write_text('def greet(name):\n    return f"안녕하세요, {name}님!"\n', encoding='utf-8')
            git('add', 'greeting.py')
            git('-c', 'user.name=Template Test', '-c', 'user.email=test@example.invalid',
                'commit', '-m', 'Initial test fixture')
            self.assertEqual(git('status', '--porcelain'), '')
            self.assertEqual(git('diff'), '')
            self.assertEqual(main.collect(Path(folder), False), ('', ''))
            updated = ('def greet(name):\n    name = name.strip()\n    if not name:\n'
                       '        return "안녕하세요, 방문자님!"\n    return f"안녕하세요, {name}님!"\n')
            path.write_text(updated, encoding='utf-8')
            self.assertIn('greeting.py', git('status', '--porcelain'))
            diff = git('diff', '--', 'greeting.py')
            self.assertIn('+    name = name.strip()', diff)
            self.assertEqual(main.collect(Path(folder), False)[1], diff)
            preview = subprocess.run(
                [__import__('sys').executable, str(ROOT / 'main.py'), 'pr', '--repo', folder, '--dry-run'],
                check=True, capture_output=True, encoding='utf-8',
                env={**__import__('os').environ, 'PYTHONIOENCODING': 'utf-8'})
            self.assertIn('max_output_tokens', preview.stdout)
            self.assertIn('API 호출 횟수: 0', preview.stderr)
            scope = {}
            exec(compile(updated, 'greeting.py', 'exec'), scope)
            for name, expected in [('', '방문자'), ('   ', '방문자'), (' 민수 ', '민수')]:
                self.assertEqual(scope['greet'](name), f'안녕하세요, {expected}님!')
            git('add', 'greeting.py')
            self.assertEqual(git('diff'), '')
            self.assertIn('name.strip()', git('diff', '--cached'))
            self.assertIn('name.strip()', main.collect(Path(folder), True)[1])


if __name__ == '__main__':
    unittest.main()
