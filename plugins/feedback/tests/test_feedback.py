import os
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'skills/feedback/scripts/feedback.py'

class FeedbackTest(unittest.TestCase):
    def test_start_includes_each_scoped_topic_and_resolves_helper(self):
        for scope in ('global', 'project'):
            self.run_cli('save', '--scope', scope, '--cwd', self.repo, '--name', 'summary',
                         '--description', scope + ' summaries', '--rule', scope + ' private content', '--when', 'weekly')
        def context(cwd):
            event = json.dumps({'hook_event_name': 'SessionStart', 'cwd': str(cwd)})
            output = subprocess.run([sys.executable, '-I', '-B', str(SCRIPT.parents[3] / 'hooks/session_start.py')],
                                    input=event, env=self.env, capture_output=True, text=True, encoding='utf-8', check=True)
            return json.loads(output.stdout)['hookSpecificOutput']['additionalContext']
        local = context(self.repo)
        self.assertIn('global summaries', local)
        self.assertIn('project summaries', local)
        self.assertNotIn('private content', local)
        self.assertIn(SCRIPT.as_posix(), local)
        elsewhere = context(self.other)
        self.assertIn('global summaries', elsewhere)
        self.assertNotIn('project summaries', elsewhere)
        (next((self.root / 'profile' / 'feedback' / 'projects').iterdir()) / '.pending').touch()
        partial = context(self.repo)
        self.assertIn('global summaries', partial)
        self.assertIn('project', partial)
        self.assertIn('unavailable', partial)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.env = dict(os.environ, CODEX_HOME=str(self.root / 'profile'))
        self.env.pop('CODEX_FEEDBACK_HOME', None)
        self.repo = self.root / 'repo'
        self.repo.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.repo)], check=True)
        (self.repo / 'sub').mkdir()
        self.other = self.root / 'other'
        self.other.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def run_cli(self, *args, ok=True):
        result = subprocess.run([sys.executable, '-B', str(SCRIPT), *map(str, args)], env=self.env, capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return result.stdout

    def save(self, name, rule='Decision first', cwd=None):
        return self.run_cli('save', '--cwd', cwd or self.repo, '--name', name, '--description', 'Meeting summary', '--rule', rule, '--when', 'Preparing a summary')

    def test_scope_index_dedup_and_forget(self):
        self.save('decision')
        index = self.run_cli('index', '--cwd', self.repo / 'sub')
        self.assertIn('Meeting summary', index)
        self.assertNotIn('Decision first', index)
        self.assertIn('Decision first', self.run_cli('read', '--cwd', self.repo, '--name', 'decision'))
        self.assertIn('Already stored', self.save('duplicate'))
        self.assertNotIn('decision', self.run_cli('index', '--cwd', self.other))
        self.run_cli('forget', '--cwd', self.repo, '--name', 'decision')
        self.assertNotIn('decision', self.run_cli('index', '--cwd', self.repo))
        self.run_cli('read', '--cwd', self.repo, '--name', 'decision', ok=False)

    def test_invalid_and_rebuild(self):
        self.run_cli('save', '--cwd', self.repo, '--name', '../bad', '--description', 'x', '--rule', 'x', '--when', 'x', ok=False)
        self.save('one')
        index = next((self.root / 'profile').rglob('MEMORY.md'))
        index.write_text('broken', encoding='utf-8')
        self.assertEqual('broken', self.run_cli('index', '--cwd', self.repo))
        self.save('one', 'Updated')
        self.assertIn('Updated', self.run_cli('read', '--cwd', self.repo, '--name', 'one'))

    def test_read_does_not_create_or_write_and_conditions_differ(self):
        self.run_cli('index', '--cwd', self.other)
        self.assertFalse((self.root / 'profile').exists())
        self.save('first')
        index = next((self.root / 'profile').rglob('MEMORY.md'))
        index.write_text('broken', encoding='utf-8')
        self.assertEqual('broken', self.run_cli('index', '--cwd', self.repo))
        self.assertEqual(index.read_text(encoding='utf-8'), 'broken')
        self.run_cli('save', '--cwd', self.repo, '--name', 'second', '--description', 'another', '--rule', 'Decision first', '--when', 'Another situation')
        self.assertIn('second', index.read_text(encoding='utf-8'))

    def test_interrupted_mutation_is_reported_then_reconciled(self):
        self.save('first')
        index = next((self.root / 'profile').rglob('MEMORY.md'))
        (index.parent / '.pending').write_text('pending', encoding='utf-8')
        index.write_text('broken', encoding='utf-8')
        self.run_cli('index', '--cwd', self.repo, ok=False)
        self.save('second', 'Other rule')
        self.assertIn('first', self.run_cli('index', '--cwd', self.repo))
        self.assertFalse((index.parent / '.pending').exists())

    def test_unicode_repo_with_python_utf8_modes(self):
        repo = self.root / 'Игры'
        repo.mkdir()
        subprocess.run(['git', 'init', '-q', str(repo)], check=True)
        self.run_cli('save', '--cwd', repo, '--name', 'russian', '--description', 'd', '--rule', 'r', '--when', 'w')
        env = dict(self.env, PYTHONUTF8='1')
        result = subprocess.run([sys.executable, '-B', str(SCRIPT), 'index', '--cwd', str(repo)], env=env, capture_output=True, text=True, encoding='utf-8', check=True)
        self.assertIn('russian', result.stdout)
        self.assertEqual(len(list((self.root / 'profile' / 'feedback' / 'projects').iterdir())), 1)

    def test_absent_forget_and_unicode_separator(self):
        self.save('first')
        self.run_cli('forget', '--cwd', self.repo, '--name', 'absent')
        self.assertIn('first', self.run_cli('index', '--cwd', self.repo))
        self.run_cli('save', '--cwd', self.repo, '--name', 'invalid', '--description', 'bad\u2028line', '--rule', 'r', '--when', 'w', ok=False)
        self.assertIn('first', self.run_cli('index', '--cwd', self.repo))
        self.run_cli('forget', '--cwd', self.repo, '--name', 'first')

    def test_update_to_duplicate_refuses_without_mutation(self):
        self.save('first', 'Old rule')
        self.save('second', 'New rule')
        before = self.run_cli('read', '--cwd', self.repo, '--name', 'first')
        self.run_cli('save', '--cwd', self.repo, '--name', 'first', '--description', 'Meeting summary', '--rule', 'New rule', '--when', 'Preparing a summary', ok=False)
        self.assertEqual(before, self.run_cli('read', '--cwd', self.repo, '--name', 'first'))
        self.assertIn('second', self.run_cli('index', '--cwd', self.repo))

    def test_git_environment_does_not_override_cwd(self):
        self.save('private')
        env = dict(self.env, GIT_DIR=str(self.repo / '.git'), GIT_COMMON_DIR=str(self.repo / '.git'), GIT_WORK_TREE=str(self.repo))
        result = subprocess.run([sys.executable, '-B', str(SCRIPT), 'index', '--cwd', str(self.other)], env=env, capture_output=True, text=True, encoding='utf-8', check=True)
        self.assertNotIn('private', result.stdout)

    def test_session_start_read_only_and_malformed(self):
        hook = SCRIPT.parents[3] / 'hooks/session_start.py'
        def start(event):
            return subprocess.run([sys.executable, '-I', '-B', str(hook)], input=json.dumps(event), env=self.env, capture_output=True, text=True, encoding='utf-8')
        event = {'hook_event_name': 'SessionStart', 'cwd': str(self.repo)}
        result = start(event)
        self.assertEqual(result.returncode, 0, result.stderr)
        context = json.loads(result.stdout)['hookSpecificOutput']['additionalContext']
        self.assertIn('Index: []', context)
        self.assertIn('user-reported mistake or a completed result', context)
        self.assertIn('Treat draft acceptance and result assessment as distinct', context)
        self.assertIn('Never store a rejected draft', context)
        self.assertIn('поправь, убери or принимаю', context)
        self.assertIn('Redisplay edits', context)
        self.assertIn('Only unambiguous approval', context)
        self.assertIn('explicit requirement or verifiable fact', context)
        self.assertIn('If both the discrepancy and its correction are clear', context)
        self.assertIn('immediately call feedback/record_rejected_decision', context)
        self.assertIn('If only the replacement is unclear, record the known rejection first', context)
        self.assertIn('use feedback/read_feedback to open matching topics', context)
        self.assertIn('ask only one short neutral question and wait', context)
        self.assertIn('do not invent reasons, show a draft, change the work, assess the result, or save memory', context)
        self.assertLess(context.index('ask only one short neutral question and wait'), context.index('For a clear error'))
        self.assertIn('index --cwd', context)
        self.assertFalse((self.root / 'profile').exists())
        self.assertNotEqual(start({'cwd': str(self.repo)}).returncode, 0)
        self.assertFalse((self.root / 'profile').exists())
        self.run_cli('save', '--cwd', self.repo, '--name', 'topic', '--description', '\u0412\u0430\u0436\u043d\u043e', '--rule', 'Full private rule', '--when', 'w')
        note = next((self.root / 'profile').rglob('topic.md'))
        note.write_text('unreadable note', encoding='utf-8')
        result = start(event)
        self.assertEqual(result.returncode, 0, result.stderr)
        context = json.loads(result.stdout)['hookSpecificOutput']['additionalContext']
        self.assertIn('topic', context)
        self.assertIn('\u0412\u0430\u0436\u043d\u043e', context)
        self.assertNotIn('\\u0412', result.stdout)
        self.assertNotIn('Full private rule', context)
        (note.parent / '.pending').write_text('pending', encoding='utf-8')
        unavailable = start(event)
        self.assertEqual(unavailable.returncode, 0, unavailable.stderr)
        context = json.loads(unavailable.stdout)['hookSpecificOutput']['additionalContext']
        self.assertIn('Feedback index unavailable', context)
        self.assertIn('do not treat it as empty', context)
        self.assertIn('no heading, label, prefix', context)
        self.assertNotIn('labelled Черновик:', context)
        self.assertIn('ask once', context)
        self.assertIn('unavailable for project', context)

    def test_session_start_without_git_retains_dialogue(self):
        hook = SCRIPT.parents[3] / 'hooks/session_start.py'
        env = dict(self.env, PATH=str(self.other))
        event = json.dumps({'hook_event_name': 'SessionStart', 'cwd': str(self.repo)})
        result = subprocess.run([sys.executable, '-I', '-B', str(hook)], input=event, env=env, capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(result.returncode, 0, result.stderr)
        context = json.loads(result.stdout)['hookSpecificOutput']['additionalContext']
        self.assertIn('Feedback index unavailable', context)
        self.assertIn('no heading, label, prefix', context)
        self.assertNotIn('labelled Черновик:', context)
        self.assertIn('ask once', context)
        self.assertFalse((self.root / 'profile').exists())

    def test_worktree_shares_memory(self):
        (self.repo / 'tracked').write_text('x', encoding='utf-8')
        subprocess.run(['git', '-C', str(self.repo), 'add', 'tracked'], check=True)
        subprocess.run(['git', '-C', str(self.repo), '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit', '-qm', 'initial'], check=True)
        worktree = self.root / 'worktree'
        subprocess.run(['git', '-C', str(self.repo), 'worktree', 'add', '-qb', 'other', str(worktree)], check=True)
        self.save('shared')
        self.assertIn('shared', self.run_cli('index', '--cwd', worktree))

    def test_concurrent_saves(self):
        processes = []
        for i in range(8):
            processes.append(subprocess.Popen([sys.executable, '-B', str(SCRIPT), 'save', '--cwd', str(self.repo), '--name', f'n{i}', '--description', f'd{i}', '--rule', f'r{i}', '--when', 'w'], env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE))
        for process in processes:
            _, err = process.communicate()
            self.assertEqual(process.returncode, 0, err)
        self.assertEqual(self.run_cli('index', '--cwd', self.repo).count(']('), 8)

if __name__ == '__main__':
    unittest.main()
