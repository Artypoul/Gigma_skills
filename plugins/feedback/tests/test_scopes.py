import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[1] / 'skills/feedback/scripts/feedback.py'


class FeedbackScopesTest(unittest.TestCase):
    def test_mcp_manifest_forwards_profile_environment(self):
        config = json.loads((SCRIPT.parents[3] / '.mcp.json').read_text(encoding='utf-8'))
        forwarded = config['mcpServers']['feedback']['env_vars']
        self.assertTrue({'CODEX_HOME', 'CODEX_FEEDBACK_HOME', 'USERPROFILE',
                         'HOMEDRIVE', 'HOMEPATH'} <= set(forwarded))

    @unittest.skipUnless(os.name == 'nt', 'Windows profile resolution')
    def test_missing_home_environment_uses_current_windows_profile(self):
        # Compare paths only. Never open a real profile in this test.
        original = Path.home()
        env = self.env.copy()
        for key in ('CODEX_HOME', 'CODEX_FEEDBACK_HOME', 'USERPROFILE', 'HOME', 'HOMEDRIVE', 'HOMEPATH'):
            env.pop(key, None)
        probe = ("import runpy,sys;sys.stdout.reconfigure(encoding='utf-8');"
                 "print(runpy.run_path(sys.argv[1])['feedback_root']())")
        result = subprocess.run([sys.executable, '-I', '-B', '-c', probe, str(SCRIPT)],
                                cwd=self.root, env=env, capture_output=True, encoding='utf-8')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(Path(result.stdout.strip()), original / '.codex' / 'feedback')

    def test_relative_codex_home_does_not_create_project_memory(self):
        self.env['CODEX_HOME'] = 'relative-profile'
        error = self.run_cli('save', self.repo, '--scope', 'global', '--name', 'local',
                             '--description', 'd', '--rule', 'r', '--when', 'w', status=1)
        self.assertIn('CODEX_HOME must be an absolute path', error)
        self.assertFalse((self.root / 'relative-profile').exists())

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.profile = self.root / 'profile'
        self.env = dict(os.environ, CODEX_HOME=str(self.profile))
        self.env.pop('CODEX_FEEDBACK_HOME', None)
        self.repo = self.root / 'repo'
        self.other = self.root / 'other'
        for repo in (self.repo, self.other):
            subprocess.run(['git', 'init', '-q', str(repo)], check=True, env=self.env)
        self.subdir = self.repo / 'subdir'
        self.subdir.mkdir()

    def run_cli(self, command, cwd, *args, status=0):
        result = subprocess.run(
            [sys.executable, '-I', '-B', str(SCRIPT), command, '--cwd', str(cwd), *args],
            cwd=self.root, env=self.env, capture_output=True, text=True, encoding='utf-8',
        )
        self.assertEqual(result.returncode, status, result.stderr)
        return result.stdout if status == 0 else result.stderr

    def save(self, cwd, name, description, rule, *scope):
        return self.run_cli('save', cwd, *scope, '--name', name, '--description', description,
                            '--rule', rule, '--when', 'On a weekly summary')

    def test_global_and_project_rules_can_share_slug_and_round_trip_independently(self):
        self.save(self.repo, 'summary', 'global description', 'global rule', '--scope', 'global')
        self.save(self.repo, 'summary', 'project description', 'project rule', '--scope', 'project')
        self.assertIn('global description', self.run_cli('index', self.other, '--scope', 'global'))
        self.assertIn('project description', self.run_cli('index', self.subdir, '--scope', 'project'))
        self.assertNotIn('summary.md', self.run_cli('index', self.other))
        self.assertIn('global rule', self.run_cli('read', self.other, '--scope', 'global', '--name', 'summary'))
        self.assertIn('project rule', self.run_cli('read', self.subdir, '--name', 'summary'))
        self.save(self.other, 'summary', 'updated global description', 'updated global rule', '--scope', 'global')
        self.assertIn('updated global rule', self.run_cli('read', self.repo, '--scope', 'global', '--name', 'summary'))
        self.assertIn('project rule', self.run_cli('read', self.subdir, '--name', 'summary'))
        self.run_cli('forget', self.other, '--scope', 'global', '--name', 'summary')
        self.assertNotIn('summary.md', self.run_cli('index', self.repo, '--scope', 'global'))
        self.assertIn('project rule', self.run_cli('read', self.subdir, '--name', 'summary'))
        self.run_cli('forget', self.repo, '--scope', 'project', '--name', 'summary')
        self.assertNotIn('summary.md', self.run_cli('index', self.subdir))

    def test_legacy_projects_and_global_default_to_original_profile(self):
        identity = (self.repo / '.git').resolve()
        key = hashlib.sha256(os.path.normcase(str(identity)).encode('utf-8')).hexdigest()
        project = self.profile / 'feedback' / 'projects' / key
        project.mkdir(parents=True)
        note = ('---\nname: "existing"\ndescription: "legacy description"\n'
                'type: "feedback"\n---\nlegacy rule\nКогда применять: Weekly\n')
        (project / 'existing.md').write_text(note, encoding='utf-8')
        (project / 'MEMORY.md').write_text('legacy index\n', encoding='utf-8')
        self.assertEqual('legacy index\n', self.run_cli('index', self.subdir, '--scope', 'project'))
        self.assertEqual(note, self.run_cli('read', self.repo, '--name', 'existing'))
        self.save(self.repo, 'new', 'global description', 'global rule', '--scope', 'global')
        self.assertTrue((self.profile / 'feedback' / 'global' / 'new.md').is_file())
        self.assertEqual(note, (project / 'existing.md').read_text(encoding='utf-8'))

    def test_feedback_home_replaces_root_for_both_scopes(self):
        override = self.root / 'feedback-sandbox'
        self.env['CODEX_FEEDBACK_HOME'] = str(override)
        self.save(self.repo, 'personal', 'global description', 'global rule', '--scope', 'global')
        self.save(self.repo, 'local', 'project description', 'project rule')
        self.assertTrue((override / 'global' / 'personal.md').is_file())
        self.assertEqual(len(list((override / 'projects').glob('*/local.md'))), 1)
        self.assertIn('personal.md', self.run_cli('index', self.other, '--scope', 'global'))
        self.assertIn('local.md', self.run_cli('index', self.repo))
        self.assertFalse(self.profile.exists())

    def test_relative_feedback_home_rejects_writes_in_both_scopes(self):
        relative = 'relative-feedback'
        self.env['CODEX_FEEDBACK_HOME'] = relative
        for scope in ('global', 'project'):
            with self.subTest(scope=scope):
                error = self.run_cli('save', self.repo, '--scope', scope, '--name', 'summary',
                                     '--description', 'd', '--rule', 'r', '--when', 'w', status=1)
                self.assertIn('CODEX_FEEDBACK_HOME must be an absolute path', error)
        self.assertFalse((self.root / relative).exists())
        self.assertFalse((self.repo / relative).exists())
        self.assertFalse(self.profile.exists())

    def test_invalid_scope_is_rejected_for_every_command(self):
        for command in ('index', 'read', 'save', 'forget', 'reject'):
            with self.subTest(command=command):
                args = ('--name', 'summary') if command in ('read', 'save', 'forget') else ()
                if command == 'save':
                    args += ('--description', 'd', '--rule', 'r', '--when', 'w')
                if command == 'reject':
                    args += ('--decision', 'd', '--when', 'w')
                error = self.run_cli(command, self.repo, '--scope', 'invalid', *args, status=2)
                self.assertIn('invalid choice', error)
        self.assertFalse(self.profile.exists())

    def test_index_and_read_are_read_only_and_global_works_without_git(self):
        self.env['PATH'] = str(self.other)
        self.assertEqual('# Feedback index\n\n', self.run_cli('index', self.repo, '--scope', 'global'))
        self.run_cli('read', self.other, '--scope', 'global', '--name', 'missing', status=1)
        self.assertFalse(self.profile.exists())
        self.save(self.other, 'summary', 'global description', 'global rule', '--scope', 'global')
        directory = self.profile / 'feedback' / 'global'
        before = {path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in directory.iterdir()}
        self.assertIn('summary.md', self.run_cli('index', self.repo, '--scope', 'global'))
        self.assertIn('global rule', self.run_cli('read', self.repo, '--scope', 'global', '--name', 'summary'))
        self.assertEqual(before, {path.name: (path.read_bytes(), path.stat().st_mtime_ns)
                                  for path in directory.iterdir()})

    def test_interrupted_write_blocks_only_reads_in_its_scope_until_recovery(self):
        self.save(self.repo, 'summary', 'global description', 'global rule', '--scope', 'global')
        self.save(self.repo, 'summary', 'project description', 'project rule')
        feedback = self.profile / 'feedback'
        directories = {'global': feedback / 'global', 'project': next((feedback / 'projects').iterdir())}
        for scope, other in (('global', 'project'), ('project', 'global')):
            directory = directories[scope]
            marker = directory / '.pending'
            marker.write_text('pending\n', encoding='utf-8')
            (directory / 'MEMORY.md').write_text('stale', encoding='utf-8')
            self.assertIn('summary.md', self.run_cli('index', self.repo, '--scope', other))
            self.assertIn(other + ' rule', self.run_cli('read', self.repo, '--scope', other, '--name', 'summary'))
            for command, args in (('index', ()), ('read', ('--name', 'summary'))):
                with self.subTest(scope=scope, command=command):
                    error = self.run_cli(command, self.repo, '--scope', scope, *args, status=1)
                    self.assertIn('Interrupted mutation', error)
            self.assertTrue(marker.exists())
            self.save(self.repo, 'new', 'next description', 'next rule', '--scope', scope)
            self.assertFalse(marker.exists())
            self.assertIn('summary.md', self.run_cli('index', self.repo, '--scope', scope))
            self.assertIn(scope + ' rule', self.run_cli('read', self.repo, '--scope', scope, '--name', 'summary'))

    def test_pending_marker_appearing_during_read_prevents_output(self):
        self.save(self.repo, 'summary', 'global description', 'global rule', '--scope', 'global')
        directory = self.profile / 'feedback' / 'global'
        marker = directory / '.pending'
        spec = importlib.util.spec_from_file_location('feedback', SCRIPT)
        feedback = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(feedback)
        read_text = Path.read_text
        for command, args, filename in (('index', (), 'MEMORY.md'), ('read', ('--name', 'summary'), 'summary.md')):
            with self.subTest(command=command):
                def interrupted_read(path, *read_args, **kwargs):
                    content = read_text(path, *read_args, **kwargs)
                    if path == directory / filename:
                        marker.touch()
                    return content

                argv = [str(SCRIPT), command, '--cwd', str(self.repo), '--scope', 'global', *args]
                try:
                    with (mock.patch.dict(os.environ, self.env, clear=True),
                          mock.patch.object(sys, 'argv', argv),
                          mock.patch('sys.stdout') as stdout,
                          mock.patch('sys.stderr'),
                          mock.patch.object(Path, 'read_text', interrupted_read)):
                        with self.assertRaisesRegex(RuntimeError, 'Interrupted mutation'):
                            feedback.main()
                        stdout.write.assert_not_called()
                    self.assertTrue(marker.exists())
                finally:
                    marker.unlink(missing_ok=True)

    def test_in_process_command_returns_output_without_writing_streams(self):
        spec = importlib.util.spec_from_file_location('feedback', SCRIPT)
        feedback = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(feedback)
        args = ['index', '--cwd', str(self.repo), '--scope']
        with (mock.patch.dict(os.environ, self.env, clear=True),
              mock.patch('sys.stdout') as stdout, mock.patch('sys.stderr') as stderr):
            self.assertEqual('# Feedback index\n\n', feedback.run_command([*args, 'global']))
            with self.assertRaisesRegex(ValueError, 'invalid choice'):
                feedback.run_command([*args, 'invalid'])
            with self.assertRaises(ValueError):
                feedback.run_command(['--help'])
            stdout.assert_not_called()
            stderr.assert_not_called()
            self.assertEqual([], stdout.mock_calls)
            self.assertEqual([], stderr.mock_calls)

    def test_reject_reuses_scoped_note_and_preserves_unspecified_refinements(self):
        rejection = ('--decision', 'Группировать проекты', '--when', 'В ежедневном отчёте')
        first = json.loads(self.run_cli('reject', self.repo, *rejection, '--why', 'Скрывает детали'))
        self.assertEqual({'name', 'rule'}, set(first))
        self.assertIn('Группировать проекты', first['rule'])
        index = self.run_cli('index', self.repo)
        self.assertIn(first['name'] + '.md', index)
        self.assertIn('В ежедневном отчёте', index)
        self.assertNotIn('Скрывает детали', index)
        self.assertNotIn(first['name'], self.run_cli('index', self.other))
        global_note = json.loads(self.run_cli('reject', self.other, *rejection, '--scope', 'global'))
        self.assertEqual(first['name'], global_note['name'])
        updated = json.loads(self.run_cli('reject', self.subdir, *rejection, '--alternative', 'Показывать отдельно'))
        self.assertEqual(first['name'], updated['name'])
        self.assertIn('Показывать отдельно', updated['rule'])
        self.assertIn('Почему: Скрывает детали', self.run_cli('read', self.repo, '--name', first['name']))
        result = json.loads(self.run_cli('reject', self.repo, *rejection, '--why', 'Нужна разбивка'))
        self.assertEqual(updated, result)
        repeated = json.loads(self.run_cli('reject', self.repo, *rejection))
        self.assertEqual(result, repeated)
        note = self.run_cli('read', self.repo, '--name', first['name'])
        self.assertIn('\n---\n' + result['rule'] + '\n', note)
        self.assertIn('Почему: Нужна разбивка', note)
        self.assertIn('Когда применять: В ежедневном отчёте', note)
        self.assertEqual(1, self.run_cli('index', self.repo).count(']('))
        self.assertNotIn('Показывать отдельно', self.run_cli('read', self.repo, '--scope', 'global', '--name', first['name']))
        different = json.loads(self.run_cli('reject', self.repo, '--decision', 'Группировать проекты', '--when', 'В недельном отчёте'))
        self.assertNotEqual(first['name'], different['name'])

    def test_reject_does_not_replace_an_unrelated_note_at_existing_slug(self):
        args = ('--decision', 'Group the projects', '--when', 'Daily report')
        name = json.loads(self.run_cli('reject', self.repo, *args))['name']
        note = next(self.profile.rglob(name + '.md'))
        original = note.read_text(encoding='utf-8')
        for field, value in (('when', 'Different condition'), ('decision', 'Different decision')):
            with self.subTest(field=field):
                header, body = original.split('\n---\n', 1)
                header, source = header.rsplit('\nrejection: ', 1)
                recorded = json.loads(source)
                recorded[field] = value
                changed = header + '\nrejection: ' + json.dumps(recorded) + '\n---\n' + body
                note.write_text(changed, encoding='utf-8')
                self.assertIn('belongs to another note', self.run_cli('reject', self.repo, *args, status=1))
                self.assertEqual(changed, note.read_text(encoding='utf-8'))
        self.run_cli('forget', self.repo, '--name', name)
        self.save(self.repo, name, 'Other topic', 'Other rule')
        before = self.run_cli('read', self.repo, '--name', name)
        error = self.run_cli('reject', self.repo, *args, status=1)
        self.assertIn('belongs to another note', error)
        self.assertEqual(before, self.run_cli('read', self.repo, '--name', name))


if __name__ == '__main__':
    unittest.main()
