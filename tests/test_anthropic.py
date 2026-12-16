import io
import os
import uuid
import json
import urllib.error
import unittest
from unittest.mock import patch

import main
from tools import check_api


class AnthropicTests(unittest.TestCase):
    @patch('main.urllib.request.build_opener')
    def test_token_cutoff_never_returns_partial_text(self, build):
        opened = build.return_value.open
        opened.return_value.__enter__.return_value.read.return_value = json.dumps({
            'stop_reason': 'max_tokens', 'content': [{'type': 'text', 'text': 'partial draft'}]
        }).encode()
        with self.assertRaisesRegex(main.AppError, '--max-tokens'):
            main.call_api({'messages': []}, 'fake-key', 5, provider='codyssey')
        opened.assert_called_once()

    def test_temperature_is_only_request_difference(self):
        def build(value):
            args = main.parser().parse_args(['commit', '--provider', 'codyssey',
                                             '--temperature', value, '--max-tokens', '512'])
            return main.build_payload(args, ' M greet.py', '+name = name.strip()', False, '')

        low, high = build('0.1'), build('0.9')
        self.assertEqual(low.pop('temperature'), 0.1)
        self.assertEqual(high.pop('temperature'), 0.9)
        self.assertEqual(low, high)
        self.assertEqual(low['max_tokens'], 512)

    @unittest.skipUnless(os.name == 'nt', 'Windows credential store')
    def test_windows_credentials(self):
        vault = main.codyssey_key
        with patch.object(vault, 'TARGET', 'B3-2/test/' + uuid.uuid4().hex):
            self.assertEqual(vault.load(), '')
            try:
                vault.save('fake-school-key')
                self.assertEqual(vault.load(), 'fake-school-key')
            finally:
                vault.forget()
            self.assertEqual(vault.load(), '')

    @patch('main.os.getenv', new={'CODYSSEY_API_KEY': ''}.get)
    @patch('main.codyssey_key')
    @patch('tools.check_api.codyssey_key')
    @patch('tools.check_api.call_api')
    @patch('main.getpass.getpass', return_value='school-key')
    def test_save_after_auth(self, prompt, call, vault, reader):
        args = ['--provider', 'codyssey']
        call.side_effect = main.AppError('HTTP 401')
        self.assertEqual(check_api.run(args + ['--save-key']), 1)
        vault.save.assert_not_called()
        call.side_effect = None
        self.assertEqual(check_api.run(args + ['--save-key']), 0)
        vault.save.assert_called_once_with('school-key')
        reader.load.return_value = 'school-key'
        self.assertEqual(main.api_key('codyssey'), 'school-key')
        self.assertEqual(check_api.run(args + ['--forget-key']), 0)
        vault.forget.assert_called_once()
        self.assertEqual(call.call_count, 2)

    @patch('main.urllib.request.build_opener')
    @patch('main.getpass.getpass', return_value='school-key')
    def test_codyssey(self, prompt, build):
        opened = build.return_value.open
        opened.return_value.__enter__.return_value.read.return_value = json.dumps({
            'stop_reason': 'end_turn', 'content': [{'type': 'text', 'text': 'OK'}]
        }).encode()
        self.assertEqual(check_api.run(['--provider', 'codyssey', '--prompt']), 0)
        opened.assert_called_once()
        request = opened.call_args.args[0]
        self.assertEqual(request.full_url, 'https://copa.codyssey.kr/v1/messages')
        self.assertEqual(request.get_header('Authorization'), 'Bearer school-key')
        self.assertIsNone(request.get_header('X-api-key'))
        self.assertEqual(request.get_header('Anthropic-version'), '2023-06-01')
        self.assertEqual(json.loads(request.data)['model'], 'claude-haiku-4')
        args = main.parser().parse_args(['commit', '--provider', 'codyssey'])
        body = main.build_payload(args, ' M file', '+change', False, '')
        self.assertEqual(body['model'], 'claude-haiku-4')
        self.assertIn('system', body)

    @patch('main.os.getenv', new={'ANTHROPIC_API_KEY': 'personal', 'CODYSSEY_API_KEY': ''}.get)
    def test_school_key_isolation(self):
        with patch('main.codyssey_key.load', return_value=''):
            self.assertFalse(main.api_key('codyssey'))

    @patch('main.os.getenv', new={'ANTHROPIC_API_KEY': '*'}.get)
    @patch('tools.check_api.call_api')
    @patch('main.getpass.getpass', return_value='  fake-key  ')
    def test_prompt(self, prompt, call):
        self.assertEqual(check_api.run(['--provider', 'anthropic', '--prompt']), 0)
        self.assertEqual(call.call_args.args[1], 'fake-key')
        self.assertEqual(main.api_key('anthropic'), '*')

    @patch('tools.check_api.call_api')
    @patch('main.getpass.getpass', return_value='sk-ant-****')
    def test_masked_input(self, prompt, call):
        self.assertEqual(check_api.run(['--provider', 'anthropic', '--prompt']), 1)
        call.assert_not_called()

    def test_probe_details(self):
        def diagnose(message):
            raw = json.dumps({'error': {'type': 'invalid_request_error', 'message': message}})
            return main.anthropic_bad_request(io.BytesIO(raw.encode()), 'fake-key', True)

        detail = diagnose('Invalid model\nfake-key sk-ant-abc test@example.com')
        self.assertIn('Invalid model', detail)
        for value in ['fake-key', 'sk-ant-', '@', '\n']:
            self.assertNotIn(value, detail)
        self.assertIn('사용 한도', diagnose('You have reached your API usage limits'))
        self.assertIn('JSON', main.anthropic_bad_request(io.BytesIO(b'<html>'), 'key', True))

    @patch('main.urllib.request.build_opener')
    def test_credit_error(self, build):
        for message, expected in [('Your credit balance is too low secret', '잔액이 부족'),
                                  ('unknown secret', '요청 거부')]:
            raw = json.dumps({'error': {'message': message}}).encode()
            build.return_value.open.side_effect = urllib.error.HTTPError(
                'https://api.anthropic.com/v1/messages', 400, '', {}, io.BytesIO(raw))
            with self.assertRaisesRegex(main.AppError, expected) as caught:
                main.call_api({'messages': []}, 'fake-key', 5)
            self.assertNotIn('secret', str(caught.exception))

    @patch('main.urllib.request.build_opener')
    def test_bad_key(self, build):
        with self.assertRaisesRegex(main.AppError, '입력 오류'):
            main.call_api({'messages': []}, '*', 5)
        build.assert_not_called()

    @patch('main.os.getenv', new={'ANTHROPIC_API_KEY': 'claude-test', 'OPENAI_API_KEY': 'other'}.get)
    @patch('main.urllib.request.build_opener')
    def test_check(self, build):
        opened = build.return_value.open
        opened.return_value.__enter__.return_value.read.return_value = json.dumps({
            'stop_reason': 'end_turn', 'content': [{'type': 'text', 'text': 'OK'}]
        }).encode()
        self.assertEqual(check_api.run([]), 0)
        request = opened.call_args.args[0]
        self.assertEqual(request.full_url, 'https://api.anthropic.com/v1/messages')
        self.assertEqual(request.get_header('X-api-key'), 'claude-test')
        self.assertIsNone(request.get_header('Authorization'))
        self.assertEqual(request.get_header('Anthropic-version'), '2023-06-01')
        self.assertEqual(json.loads(request.data), {
            'model': 'claude-haiku-4-5', 'max_tokens': 32,
            'messages': [{'role': 'user', 'content': 'Reply only with OK.'}]})

    @patch('main.os.getenv', new={'ANTHROPIC_API_KEY': '', 'OPENAI_API_KEY': 'other'}.get)
    @patch('tools.check_api.call_api')
    def test_no_fallback(self, call):
        self.assertEqual(check_api.run(['--provider', 'anthropic']), 1)
        call.assert_not_called()

    def test_commit(self):
        args = main.parser().parse_args(['commit', '--provider', 'anthropic'])
        body = main.build_payload(args, ' M file', '+change', False, '')
        self.assertIn('system', body)
        self.assertNotIn('instructions', body)
        self.assertIn('+change', body['messages'][0]['content'])
