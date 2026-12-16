import contextlib
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import urllib.error

import main

PACK = Path(__file__).resolve().parents[1] / 'output/prompt-template-pack'
DIFF = 'diff --git a/app.py b/app.py\n--- a/app.py\n+++ b/app.py\n@@ -1 +1 @@\n-old\n+new\n'


class CliTests(unittest.TestCase):
    def invoke(self, args=(), status=' M app.py\n', diff=DIFF, responses=None, key='test-only-key'):
        out, err = io.StringIO(), io.StringIO()
        with patch('main.os.getenv', side_effect={'OPENAI_API_KEY': key, 'AI_API_KEY': ''}.get), \
             patch('main.collect', return_value=(status, diff)), \
             patch('main.call_api', side_effect=responses) as api, \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main.run(list(args))
        return code, out.getvalue(), err.getvalue(), api

    def test_no_changes_needs_no_key(self):
        code, out, _, api = self.invoke(['commit'], '', '', key='')
        self.assertEqual(code, 0)
        self.assertIn('변경 사항이 없습니다', out)
        api.assert_not_called()

    def test_untracked_only_is_not_no_changes(self):
        code, _, err, api = self.invoke(['commit'], '?? new.py\n', '')
        self.assertEqual(code, 1)
        self.assertIn('git add', err)
        api.assert_not_called()

    def test_missing_key(self):
        code, _, err, api = self.invoke(['commit'], key='')
        self.assertEqual(code, 1)
        self.assertIn('환경변수', err)
        api.assert_not_called()

    def test_dry_run_payload(self):
        code, out, _, api = self.invoke(['pr', '--dry-run', '--model', 'chosen-model',
                                       '--temperature', '0.2', '--max-tokens', '700'], key='')
        payload = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(payload['model'], 'chosen-model')
        self.assertEqual(payload['max_output_tokens'], 700)
        self.assertEqual(payload['temperature'], 0.2)
        self.assertFalse(payload['store'])
        self.assertEqual(json.loads(payload['input'])['생성 모드'], 'pr')
        api.assert_not_called()

    def test_success_both_modes(self):
        for mode in ['commit', 'pr']:
            text = (PACK / f'examples/{mode}-example.md').read_text(encoding='utf-8')
            code, out, err, api = self.invoke([mode], responses=[text])
            self.assertEqual(code, 0)
            self.assertEqual(out.strip(), text.strip())
            self.assertIn('API 호출 횟수: 1', err)
            self.assertEqual(api.call_count, 1)

    def test_commit_format_and_partial_notice(self):
        reply = '```text\n--- Commit Message ---\n\nfeat: 모델 추가\n* 학교 API 지원\n```'
        code, out, _, api = self.invoke(['commit', '--max-lines', '3'], responses=[reply])
        self.assertEqual(code, 0)
        self.assertEqual(api.call_count, 1)
        self.assertEqual(out, '--- Commit Message ---\nfeat: 모델 추가\n\n- 학교 API 지원\n'
                         + main.SCOPE_NOTICE + '\n')

    def test_conventional_commit_without_header(self):
        code, out, _, api = self.invoke(['commit'], responses=['fix: 오류 수정\n• 검사 추가'])
        self.assertEqual(code, 0)
        self.assertEqual(out, '--- Commit Message ---\nfix: 오류 수정\n\n- 검사 추가\n')
        self.assertEqual(api.call_count, 1)

    def test_invalid_commit_is_not_truncated_or_logged(self):
        reply = 'feat: 모델 추가\n- private draft\n- 변경 2\n- 변경 3'
        code, out, err, api = self.invoke(['commit'], responses=[reply, reply])
        self.assertEqual((code, out, api.call_count), (1, '', 2))
        self.assertIn('2차 검증 오류', err)
        self.assertIn('1 or 2 changes', err)
        self.assertNotIn('private draft', err)

    def test_retry_once_then_success(self):
        valid = (PACK / 'examples/commit-example.md').read_text(encoding='utf-8')
        code, _, err, api = self.invoke(['commit'], responses=['invalid', valid])
        self.assertEqual(code, 0)
        self.assertEqual(api.call_count, 2)
        self.assertIn('API 호출 횟수: 2', err)

    def test_retry_limit_no_invalid_output(self):
        code, out, _, api = self.invoke(['pr'], responses=['invalid', 'invalid'])
        self.assertEqual(code, 1)
        self.assertEqual(out, '')
        self.assertEqual(api.call_count, 2)

    def test_api_failure_no_retry(self):
        code, out, err, api = self.invoke(['pr'], responses=main.AppError('HTTP 401: 인증 실패'))
        self.assertEqual(code, 1)
        self.assertEqual(out, '')
        self.assertIn('401', err)
        self.assertEqual(api.call_count, 1)

    def test_partial_requires_notice(self):
        text = (PACK / 'examples/pr-example.md').read_text(encoding='utf-8')
        code, _, _, api = self.invoke(['pr', '--max-lines', '3'], responses=[text, text])
        self.assertEqual(code, 1)
        self.assertEqual(api.call_count, 2)

    def test_mask_and_json_survive(self):
        secret = 'sk-fakefixture12345678'
        diff = DIFF + '+API_KEY="' + secret + '"\n+email="person@example.com"\n'
        code, out, _, _ = self.invoke(['pr', '--dry-run', '--why', 'contact person@example.com'], diff=diff)
        self.assertEqual(code, 0)
        self.assertNotIn(secret, out)
        self.assertNotIn('person@example.com', out)
        self.assertIn('Diff', json.loads(json.loads(out)['input']))

    def test_exact_auth_key_removed_even_unsafe(self):
        code, out, _, _ = self.invoke(['pr', '--dry-run', '--no-safe-mode'], diff=DIFF + '+test-only-key')
        self.assertEqual(code, 0)
        self.assertNotIn('test-only-key', out)

    def test_safe_mode_exclusions_and_limits(self):
        env = 'diff --git a/.env b/.env\n+secret=private\n'
        clean, partial = main.prepare_diff(env + DIFF, True, 10, 200)
        self.assertNotIn('private', clean)
        self.assertIn('app.py', clean)
        self.assertTrue(partial)
        clean, partial = main.prepare_diff(DIFF, True, 10, 3)
        self.assertEqual(len(clean.splitlines()), 3)
        self.assertTrue(partial)
        second = DIFF.replace('app.py', 'other.py')
        clean, partial = main.prepare_diff(DIFF + second, True, 1, 200)
        self.assertNotIn('other.py', clean)
        self.assertTrue(partial)

    def test_safe_on_off_and_partial_marker(self):
        diff = DIFF + '+person@example.com\n'
        _, safe, _, _ = self.invoke(['pr', '--dry-run', '--max-lines', '4'], diff=diff)
        _, unsafe, _, _ = self.invoke(['pr', '--dry-run', '--no-safe-mode'], diff=diff)
        self.assertIn('일부 diff', json.loads(json.loads(safe)['input'])['Diff 범위'])
        self.assertNotIn('person@example.com', safe)
        self.assertIn('person@example.com', unsafe)

    def test_invalid_numbers_no_api(self):
        for option, value in [('--max-tokens', '0'), ('--temperature', 'nan'), ('--timeout', '-1')]:
            code, _, _, api = self.invoke(['commit', option, value])
            self.assertEqual(code, 1)
            api.assert_not_called()

    def test_only_excluded_files(self):
        code, _, err, api = self.invoke(['pr'], diff='diff --git a/.env b/.env\n+KEY=x')
        self.assertEqual(code, 1)
        self.assertIn('전송할 diff가 없습니다', err)
        api.assert_not_called()


class TransportTests(unittest.TestCase):
    def call(self, response):
        with patch('main.urllib.request.build_opener') as build:
            build.return_value.open.return_value.__enter__.return_value.read.return_value = json.dumps(response).encode()
            return main.call_api({'model': 'test'}, 'fake-key', 5)

    def test_real_http_request_shape(self):
        with patch('main.urllib.request.build_opener') as build:
            build.return_value.open.return_value.__enter__.return_value.read.return_value = b'{"status":"completed","output":[{"type":"message","content":[{"type":"output_text","text":"draft"}]}]}'
            self.assertEqual(main.call_api({'model': 'test'}, 'fake-key', 5), 'draft')
            request = build.return_value.open.call_args.args[0]
            self.assertEqual(request.full_url, 'https://api.openai.com/v1/responses')
            self.assertEqual(request.get_method(), 'POST')
            self.assertEqual(request.get_header('Authorization'), 'Bearer fake-key')
            self.assertEqual(json.loads(request.data), {'model': 'test'})

    def test_incomplete_and_malformed(self):
        for response in [{'status': 'incomplete'}, {'status': 'completed', 'output': None},
                         {'status': 'completed', 'output': []},
                         {'status': 'completed', 'output': [{'type': 'message', 'content': None}]}]:
            with self.assertRaises(main.AppError):
                self.call(response)

    def test_http_errors_and_network_do_not_leak(self):
        errors = [urllib.error.HTTPError(main.API_URL, n, 'secret-response', {}, None) for n in [400, 401, 403, 404, 429, 500]]
        errors += [urllib.error.URLError('secret-response'), TimeoutError('secret-response')]
        for error in errors:
            with patch('main.urllib.request.build_opener') as build:
                build.return_value.open.side_effect = error
                with self.assertRaises(main.AppError) as ctx:
                    main.call_api({}, 'fake-key', 5)
                self.assertNotIn('secret-response', str(ctx.exception))
                self.assertNotIn('fake-key', str(ctx.exception))

    def test_invalid_json(self):
        with patch('main.urllib.request.build_opener') as build:
            build.return_value.open.return_value.__enter__.return_value.read.return_value = b'not-json'
            with self.assertRaises(main.AppError):
                main.call_api({}, 'fake-key', 5)

    def test_redirect_blocked(self):
        with self.assertRaises(main.AppError):
            main.NoRedirect().redirect_request(None, None, 302, '', {}, 'https://elsewhere.invalid')


if __name__ == '__main__':
    unittest.main()
