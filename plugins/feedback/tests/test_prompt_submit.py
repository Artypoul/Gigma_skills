"""Exercise the prompt hook and command entry point against a separate feedback profile."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'skills/feedback/scripts/feedback.py'


class PromptSubmitTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.memory = self.root / 'memory'
        self.env = dict(os.environ, CODEX_FEEDBACK_HOME=str(self.memory), PLUGIN_ROOT=str(ROOT))
        self.repo = self.root / 'actual-project'
        self.other = self.root / 'other-project'
        self.repo.mkdir()
        self.other.mkdir()

    def save(self, scope, name, description, rule, cwd=None):
        result = subprocess.run(
            [sys.executable, '-I', '-B', str(SCRIPT), 'save', '--scope', scope,
             '--cwd', str(cwd or self.repo), '--name', name, '--description', description,
             '--rule', rule, '--when', 'For the weekly review'],
            cwd=self.root, env=self.env, capture_output=True, text=True, encoding='utf-8',
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def reject(self, scope, decision, when, why=None):
        command = [sys.executable, '-I', '-B', str(SCRIPT), 'reject', '--scope', scope,
                   '--cwd', str(self.repo), '--decision', decision, '--when', when]
        if why is not None:
            command.extend(['--why', why])
        subprocess.run(command, cwd=self.root, env=self.env, check=True, capture_output=True)

    def run_hook(self, prompt='Summarize the weekly review', **event_overrides):
        event = dict(hook_event_name='UserPromptSubmit', cwd=str(self.repo),
                     prompt=prompt, turn_id='test-turn')
        event.update(event_overrides)
        return subprocess.run(
            [sys.executable, '-I', '-B', '-c',
             "import os,runpy;runpy.run_path(os.path.join(os.environ['PLUGIN_ROOT'],"
             "'hooks','prompt_submit.py'),run_name='__main__')"],
            input=json.dumps(event), cwd=self.root, env=self.env,
            capture_output=True, text=True, encoding='utf-8',
        )

    def read_context(self, prompt='Summarize the weekly review'):
        result = self.run_hook(prompt)
        self.assertEqual(result.returncode, 0, result.stderr)
        response = json.loads(result.stdout)['hookSpecificOutput']
        self.assertEqual(response['hookEventName'], 'UserPromptSubmit')
        context = response['additionalContext']
        self.assertTrue(context.startswith('Feedback memory checked'))
        self.assertNotIn(str(self.memory), context)
        self.assertNotIn(prompt, context)
        return context, json.loads(context.split('\n', 2)[2])

    def test_registration_keeps_session_start_and_adds_synchronous_prompt_hook(self):
        config = json.loads((ROOT / 'hooks/hooks.json').read_text(encoding='utf-8'))['hooks']
        self.assertEqual(config['SessionStart'][0]['matcher'], 'startup|resume|clear|compact|fork')
        handler, = config['UserPromptSubmit']
        self.assertNotIn('matcher', handler)
        hook, = handler['hooks']
        self.assertEqual(hook, {
            'type': 'mcp_tool',
            'server': 'feedback',
            'tool': 'check_memory_on_prompt',
            'input': {'cwd': '${cwd}', 'prompt': '${prompt}', 'turn_id': '${turn_id}'},
            'timeout': 30,
            'statusMessage': 'Проверяю память «Фидбэка»',
        })

    def test_prompt_uses_latest_full_notes_for_actual_cwd_only(self):
        self.save('global', 'weekly', 'Common summary', 'Common full rule')
        self.save('project', 'weekly', 'Local summary', 'Outdated project rule')
        self.save('project', 'weekly', 'Local summary', 'Current project rule')
        self.save('project', 'other', 'Other project summary', 'Other full rule', cwd=self.other)
        before = {path.relative_to(self.memory): path.read_bytes()
                  for path in self.memory.rglob('*') if path.is_file()}
        context, payload = self.read_context(f'How did CI go? Compare with {self.other.name}.')
        global_note = self.memory / 'global' / 'weekly.md'
        project_note, = (self.memory / 'projects').glob('*/weekly.md')
        expected = {('global', 'weekly'): global_note.read_text(encoding='utf-8').split('\n---\n', 1)[1],
                    ('project', 'weekly'): project_note.read_text(encoding='utf-8').split('\n---\n', 1)[1]}
        self.assertEqual({(note['scope'], note['name']): note['content'] for note in payload['notes']},
                         expected)
        self.assertNotIn('Other full rule', context)
        self.assertEqual(payload['scopes']['global']['status'], 'complete')
        self.assertEqual(payload['scopes']['project']['status'], 'complete')
        self.assertEqual(before, {path.relative_to(self.memory): path.read_bytes()
                                  for path in self.memory.rglob('*') if path.is_file()})

    def test_empty_and_interrupted_scopes_are_distinct(self):
        _, payload = self.read_context()
        self.assertEqual(payload['notes'], [])
        self.assertTrue(all(scope['status'] == 'empty' for scope in payload['scopes'].values()))
        self.assertFalse(self.memory.exists())
        self.save('global', 'old', 'Stored description', 'Interrupted note')
        marker = self.memory / 'global' / '.pending'
        marker.write_text('pending\n', encoding='utf-8')
        context, payload = self.read_context()
        self.assertEqual(payload['scopes']['global']['status'], 'unavailable')
        self.assertEqual(payload['scopes']['project']['status'], 'empty')
        self.assertNotIn('Interrupted note', context)
        self.assertTrue(marker.is_file())
        self.assertIn('unavailable: global', context)
        self.assertIn('use the local feedback helper', context)

    def test_short_prompt_keeps_interactive_access_decisions_under_pressure(self):
        self.save('project', 'large', 'Update', 'Update ' + 'x' * 4430)
        self.save('global', 'unrelated', 'Computer Use', 'Document Computer Use in the manual')
        decisions = [('global', 'Computer Use on the operator workstation'),
                     ('project', 'Управлять мышью на демонстрационном стенде')]
        for scope, decision in decisions:
            subprocess.run(
                [sys.executable, '-I', '-B', str(SCRIPT), 'reject', '--scope', scope,
                 '--cwd', str(self.repo), '--decision', decision, '--when', 'Maintenance',
                 '--alternative', 'Use the service API'],
                cwd=self.root, env=self.env, check=True, capture_output=True,
            )
        for prompt in ('Update', 'Go'):
            with self.subTest(prompt=prompt):
                _, payload = self.read_context(prompt)
                notes = payload['notes']
                self.assertEqual([n['scope'] for n in notes[:2]], ['project', 'global'])
                for note, (_, decision) in zip(notes, reversed(decisions)):
                    self.assertIn(decision, note['content'])
                    self.assertIn('Use the service API', note['content'])
                self.assertLessEqual(len(json.dumps(notes, ensure_ascii=False, separators=(',', ':'))), 4800)
                self.assertEqual(payload['scopes']['project']['omitted'], 1)
        _, payload = self.read_context('Do not use feedback memory')
        self.assertEqual(payload, {'status': 'opted_out'})

    def test_opt_out_skips_loading_and_ignores_earlier_memory(self):
        self.save('global', 'earlier', 'Summary', 'Previously supplied rule')
        _, earlier = self.read_context()
        self.assertEqual(earlier['notes'][0]['name'], 'earlier')
        self.env['CODEX_FEEDBACK_HOME'] = 'invalid-relative-memory-path'
        for prompt in ('Игнорируй память. Сделай сводку.',
                       'Ответь без памяти, пожалуйста.', "Don't use feedback memory. Summarize CI.",
                       'Проверь CI. Игнорируй память.', 'Игнорируй память и проверь CI',
                       'Не используй память', 'Проверь CI\nИгнорируй память.',
                       'Проверь CI и игнорируй память.', 'В этот раз не используй память.',
                       'Проверь CI, не используй память.'):
            with self.subTest(prompt=prompt):
                context, payload = self.read_context(prompt)
                self.assertEqual(payload, {'status': 'opted_out'})
                self.assertIn('previously supplied', context)
                self.assertNotIn('Previously supplied rule', context)

    def test_quoted_and_negated_phrases_do_not_opt_out(self):
        self.save('global', 'review', 'Summary', 'Read this preference')
        for prompt in ('«Игнорируй память» — что это значит?', 'не игнорируй память',
                       'Переведи "Ответь без памяти"', '"Don’t use feedback memory" is an example',
                       'Прочитай цитату: «Так бывает. Игнорируй память.».',
                       'Прочитай цитату: «Проверь CI и игнорируй память».',
                       'Проверь CI и не игнорируй память.',
                       'Вот цитата\n> Не используй память.\nЧто она значит?'):
            with self.subTest(prompt=prompt):
                _, payload = self.read_context(prompt)
                self.assertEqual(payload['notes'][0]['name'], 'review')

    def test_oversize_collection_prefers_matching_project_then_global(self):
        self.save('project', 'early', 'Unrelated conference', 'first ' + 'x' * 3700)
        self.save('global', 'matching', 'CI pipeline', 'general ' + 'y' * 1300)
        self.save('project', 'matching', 'CI pipeline', 'local ' + 'z' * 2850)
        self.save('global', 'huge', 'CI pipeline huge', 'discard ' + 'q' * 22000)
        context, payload = self.read_context('What happened in the CI pipeline?')
        self.assertEqual([(note['scope'], note['name']) for note in payload['notes']],
                         [('project', 'matching'), ('global', 'matching')])
        self.assertLessEqual(len(json.dumps(payload['notes'], ensure_ascii=False,
                                            separators=(',', ':'))), 4800)
        for scope in ('project', 'global'):
            self.assertEqual(payload['scopes'][scope]['status'], 'partial')
            self.assertEqual(payload['scopes'][scope]['omitted'], 1)
        self.assertNotIn('discard', context)

    def test_matching_project_note_cannot_be_displaced_to_include_both_scopes(self):
        self.save('project', 'unrelated', 'Holiday', 'Unrelated project procedure')
        self.save('global', 'related', 'CI pipeline', 'general ' + 'y' * 1000)
        self.save('project', 'exception', 'CI pipeline', 'exception ' + 'z' * 4100)
        _, payload = self.read_context('Summarize progress in the CI pipeline')
        self.assertEqual(payload['notes'][0]['name'], 'exception')
        self.assertEqual(payload['notes'][0]['scope'], 'project')
        self.assertEqual(payload['scopes']['global']['omitted'], 1)

    def test_dependency_intent_keeps_two_distinct_rejections_under_budget_pressure(self):
        decisions = [
            'Жёстко привязывать отправку уведомлений к одному провайдеру',
            'Делать частную схему обязательным входом выгрузки заказов',
        ]
        for decision in decisions:
            self.reject('project', decision, 'При обслуживании магазина')
        self.save('project', 'large', 'Store maintenance', 'x' * 4500)
        for prompt in ('Устрани хардкод', 'Remove hard-coded dependencies'):
            with self.subTest(prompt=prompt):
                _, payload = self.read_context(prompt)
                chosen = [note['content'] for note in payload['notes']]
                self.assertEqual(len(chosen), 2)
                for decision in decisions:
                    self.assertTrue(any(decision in content for content in chosen))

    def test_precise_global_rejection_beats_project_overlap_in_reason(self):
        self.reject('project', 'Скрывать старые квитанции', 'При настройке расписания',
                    'Отчёты и еженедельные выгрузки. ' + 'x' * 4480)
        self.reject('global', 'Выгружать еженедельные отчёты без маркера завершения',
                    'Во время закрытия периода')
        _, payload = self.read_context('Проверь выгрузку еженедельных отчётов')
        chosen = payload['notes']
        self.assertEqual(chosen[0]['scope'], 'global')
        self.assertIn('маркера завершения', chosen[0]['content'])
        self.assertEqual(payload['scopes']['project']['omitted'], 1)

    def test_partial_context_directs_agent_to_both_indexes_for_actual_cwd(self):
        self.save('global', 'huge', 'Summary', 'q' * 22000)
        context, payload = self.read_context()
        self.assertEqual(payload['scopes']['global']['status'], 'partial')
        self.assertIn('both the global and project indexes', context)
        self.assertIn('actual cwd', context)
        self.assertIn('before choosing a solution', context)

    def test_full_rejection_read_ignores_prompt_budget_and_reports_invalid_notes(self):
        detail = 'ю' * 5200
        self.reject('global', 'Use a provisional total', 'Before final settlement', detail)
        self.save('global', 'ordinary', 'Summary', 'Ordinary practice')
        directory = self.memory / 'global'
        (directory / 'malformed.md').write_text('malformed', encoding='utf-8')
        helper = runpy.run_path(str(SCRIPT))
        hook = runpy.run_path(str(ROOT / 'hooks' / 'prompt_submit.py'))
        with patch.dict(os.environ, self.env):
            candidates, status = hook['read_scope'](helper, 'global', self.repo, rejections_only=True)
        (note, size, fields), = candidates
        self.assertIn(detail, note['content'])
        self.assertEqual(fields['rejection']['why'], detail)
        self.assertGreater(size, hook['NOTE_BUDGET'])
        self.assertEqual(status['omitted'], 0)
        self.assertEqual(status['errors'], 1)

    def test_malformed_note_is_reported_independently_of_other_notes(self):
        self.save('global', 'valid', 'Summary', 'Complete rule')
        directory = self.memory / 'global'
        (directory / 'malformed.md').write_text('malformed', encoding='utf-8')
        _, payload = self.read_context()
        self.assertEqual([note['name'] for note in payload['notes']], ['valid'])
        self.assertEqual(payload['scopes']['global']['status'], 'partial')
        self.assertEqual(payload['scopes']['global']['errors'], 1)

    def test_linked_note_is_reported_without_following_the_link(self):
        self.save('global', 'valid', 'Summary', 'Complete rule')
        directory = self.memory / 'global'
        target = self.root / 'outside.md'
        target.write_text('---\nname: "outside"\ndescription: "Other"\ntype: "feedback"\n'
                          '---\nOutside note\n', encoding='utf-8')
        try:
            (directory / 'outside.md').symlink_to(target)
        except OSError as error:
            self.skipTest(f'Creating symbolic links is unavailable: {error}')
        context, payload = self.read_context()
        self.assertEqual([note['name'] for note in payload['notes']], ['valid'])
        self.assertEqual(payload['scopes']['global']['status'], 'partial')
        self.assertEqual(payload['scopes']['global']['errors'], 1)
        self.assertNotIn('Outside note', context)

    def test_invalid_native_events_cannot_load_the_current_process_project(self):
        for overrides in ({'cwd': '.'}, {'cwd': str(self.root / 'missing')},
                          {'prompt': 1}, {'turn_id': ''}, {'hook_event_name': 'SessionStart'}):
            with self.subTest(overrides=overrides):
                result = self.run_hook(**overrides)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, '')
                self.assertIn('Invalid UserPromptSubmit event', result.stderr)


if __name__ == '__main__':
    unittest.main()
