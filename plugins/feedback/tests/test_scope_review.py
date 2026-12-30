"""Real Feedback dispatch and isolated storage. No model or user profile."""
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
SERVER = ROOT / 'mcp/server.py'


class ActionReview(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.memory = self.root / 'memory'
        self.a, self.b, self.c = (self.root / name for name in ('a', 'b', 'c'))
        for folder in (self.a, self.b, self.c):
            folder.mkdir()
        variable = 'CODEX_FEEDBACK_HOME'
        previous = os.environ.get(variable)
        if previous is None:
            self.addCleanup(os.environ.pop, variable, None)
        else:
            self.addCleanup(os.environ.__setitem__, variable, previous)
        os.environ[variable] = str(self.memory)
        self.api = runpy.run_path(str(SERVER))
        self.refs = {}
        self.prompt('Prepare an edit')

    def prompt(self, text, turn='t1'):
        return self.api['check_memory_on_prompt'](str(self.a), text, turn)

    def reject(self, folder, decision, scope='project'):
        self.api['record_rejected_decision'](str(folder), decision, 'For shared builds', scope)

    def edit(self, *folders, turn='t1', command=None, tool='apply_patch'):
        if command is None:
            files = ''.join(f'*** Add File: {p}/source.py\n+text mentions {self.c}\n' for p in (folders or [self.b]))
            command = '*** Begin Patch\n' + files + '*** End Patch'
        raw = self.api['check_feedback_action'](str(self.a), turn, tool, {'command': command})
        return json.loads(raw).get('hookSpecificOutput', {})

    def blocked(self, **kw):
        answer = self.edit(**kw)
        self.assertEqual(answer['permissionDecision'], 'deny')
        self.assertEqual(answer['hookEventName'], 'PreToolUse')
        self.assertNotIn('text mentions', answer['permissionDecisionReason'])
        return answer['permissionDecisionReason'].split('token=')[1].split()[0]

    def read(self, token, **kw):
        return json.loads(self.api['review_feedback'](token, **kw))

    def pages(self, token):
        content = []
        for _ in range(100):
            result = self.read(token)
            self.assertEqual(result['status'], 'review')
            self.assertLessEqual(len(result['page']), 4800)
            content.append(result['page'])
            token = result['next_token']
            if result['last']:
                return ''.join(content), token
        self.fail('review did not terminate')

    def plan(self, folder, proposal="Use a disposable local text fixture."):
        """Explicit positive fixture. Production callers must assess the real rule and proposal."""
        context = json.loads(self.prompt('Review an option'))['hookSpecificOutput']['additionalContext']
        token = json.loads(context.split('\n', 2)[2])['decision_token']
        page = self.read(token, cwd=str(folder), proposal=proposal)
        self.assertEqual(page['stage'], 'decision')
        content = page['page']
        if not page['last']:
            rest, last = self.pages(page['next_token'])
            content += rest
        else:
            last = page['next_token']
        evidence = {}
        for row in map(json.loads, content.splitlines()):
            if 'rule_id' in row:
                evidence[row['rule_id']] = dict(finding='unrelated', fact='Temporary source.py edit only',
                                               reason='Fixture does not perform ' + row['decision'])
                if 'requires' in row:
                    evidence[row['rule_id']]['targets'] = [
                        dict(path=str(folder / 'entry.py'), statement=proposal.splitlines()[-1])]
        checked = self.read(last, assessment="Temporary fixture only", verdict='compliant', evidence=evidence)
        self.assertEqual(checked['status'], 'decision_checked')
        self.refs[checked['decision_ref']] = "Only the isolated target " + folder.name

    def finish(self, token):
        result = self.read(token, verdict='compliant', assessment='Checked all build rules against the planned files.',
                           decision_refs=self.refs)
        self.assertEqual(result['status'], 'checked')

    def test_conflict_or_uncertainty_never_issues_receipt(self):
        self.reject(self.b, 'Do not publish test data')
        for verdict in ('conflict', 'unknown'):
            _, last = self.pages(self.blocked())
            with self.assertRaises(ValueError):
                self.read(last, assessment='Conflict')
            self.assertEqual(self.read(last, verdict=verdict, assessment='No evidence')['status'], 'blocked')
            with self.assertRaises(ValueError):
                self.finish(last)
            self.blocked()

    def test_conflict_revokes_an_existing_receipt_and_outstanding_tokens(self):
        self.reject(self.b, 'Do not publish test data')
        self.plan(self.b)
        for verdict in ('conflict', 'unknown'):
            _, last1 = self.pages(self.blocked())
            _, last2 = self.pages(self.blocked())
            _, last3 = self.pages(self.blocked())
            self.finish(last1)
            self.assertEqual(self.read(last2, verdict=verdict, assessment='New evidence')['status'], 'blocked')
            self.assertEqual(self.edit()['permissionDecision'], 'deny')
            with self.assertRaises(ValueError):
                self.finish(last3)
            self.blocked()

    def test_id_only_binding_requires_explicit_repo_and_actual_origin(self):
        self.reject(self.b, 'TARGET_ONLY')
        self.reject(self.a, 'NOT_TARGET')
        self.plan(self.b)
        def action(identifier):
            return json.loads(self.api['check_feedback_action'](str(self.a), 't1',
                'mcp__codex_apps__github_resolve_review_thread', dict(thread_id=identifier)))
        with patch.dict(self.api['action_reviews']().before.__globals__, {
            'git_lines': lambda helper, path, *args: ['git@github.com:team/topic.git'] if Path(path)==self.b else [],
        }):
            reason = action('thread1')['hookSpecificOutput']['permissionDecisionReason']
            token = reason.split('token=')[1].split()[0]
            with self.assertRaises(ValueError):
                self.read(token, cwd=str(self.b))
            with self.assertRaises(ValueError):
                self.read(token, cwd=str(self.b), repository='team/elsewhere')
            page = self.read(token, cwd=str(self.b), repository='team/topic')
            self.assertIn('TARGET_ONLY', page['page'])
            self.assertNotIn('NOT_TARGET', page['page'])
            self.finish(page['next_token'])
            self.assertEqual(action('thread1'), {})
            self.assertIn('repository',action('thread2')['hookSpecificOutput']['permissionDecisionReason'])

    def test_empty_rules_bind_verified_github_checkout_and_recheck_on_retry(self):
        def action():
            return json.loads(self.api['check_feedback_action'](
                str(self.a), 't1', 'mcp__codex_apps__github_merge_pull_request',
                dict(repository_full_name='team/topic', pull_request_number=1)))

        calls = self.api['action_reviews']().before.__globals__
        origins = {self.b: ['git@github.com:team/topic.git']}
        with patch.dict(calls, {'git_lines': lambda _helper, path, *_args: origins.get(Path(path), [])}):
            reason = action()['hookSpecificOutput']['permissionDecisionReason']
            token = reason.split('token=')[1].split()[0]
            with self.assertRaisesRegex(ValueError, 'целевого репозитория GitHub'):
                self.read(token, cwd=str(self.c))
            for verdict in ('compliant', 'conflict'):
                with self.subTest(verdict=verdict):
                    with self.assertRaisesRegex(ValueError, 'Сначала дочитай'):
                        self.read(token, cwd=str(self.b), verdict=verdict,
                                  assessment='Premature assessment', decision_refs={})
                    self.assertIn('соответствующим origin',
                                  action()['hookSpecificOutput']['permissionDecisionReason'])

            pending = self.memory / 'global/.pending'
            pending.parent.mkdir(parents=True, exist_ok=True)
            pending.write_text('pending', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'Incomplete refusal list'):
                self.read(token, cwd=str(self.b))
            self.assertIn('соответствующим origin',
                          action()['hookSpecificOutput']['permissionDecisionReason'])
            pending.unlink()

            result = self.read(token, cwd=str(self.b))
            self.assertEqual(result['status'], 'no_rules')
            self.assertNotIn('decision_ref', result)
            self.assertNotIn('next_token', result)
            with self.assertRaisesRegex(ValueError, 'Сверка устарела'):
                self.read(token, cwd=str(self.b))
            self.assertEqual(action(), {})

            origins[self.b] = ['git@github.com:team/elsewhere.git']
            self.assertIn('соответствующим origin',
                          action()['hookSpecificOutput']['permissionDecisionReason'])
            origins[self.b] = ['git@github.com:team/topic.git']
            self.reject(self.b, 'NEW_TARGET_RULE')
            reason = action()['hookSpecificOutput']['permissionDecisionReason']
            self.assertIn('Нет проверки решения', reason)
            page = self.read(reason.split('token=')[1].split()[0])
            self.assertIn('NEW_TARGET_RULE', page['page'])

    def test_large_ordinary_memory_cannot_block_a_valid_rejection(self):
        self.reject(self.b, 'REQUIRED_CHECK')
        helper = self.api['memory_reader']()
        directory = helper['project_dir'](self.b)
        (directory/'long.md').write_text(helper['note_text']('long', 'Long', 'X'*1100000, 'when', None),
                                        encoding='utf-8')
        page = self.read(self.blocked())
        self.assertIn('REQUIRED_CHECK', page['page'])
        self.assertNotIn('XXXX', page['page'])

    def test_damaged_rejection_does_not_disappear_as_an_ordinary_note(self):
        self.reject(self.b, 'DONT_DROP_ME')
        file, = self.memory.rglob('rejected-*.md')
        text = file.read_text(encoding='utf-8')
        file.write_text(''.join(line for line in text.splitlines(True) if not line.startswith('rejection:')),
                        encoding='utf-8')
        self.assertEqual(self.edit()['permissionDecision'], 'deny')

    def test_registration_and_real_stdio_denial(self):
        hooks = json.loads((ROOT / 'hooks/hooks.json').read_text(encoding='utf-8'))['hooks']
        self.assertTrue(hooks.get('PreToolUse'), 'Codex would run git push without a Feedback check')
        item, = hooks['PreToolUse']
        for name in ('Bash', 'apply_patch', 'mcp__codex_apps__github_merge_pull_request'):
            self.assertRegex(name, item['matcher'])
        self.assertNotRegex('mcp__feedback__review_feedback', item['matcher'])
        hook, = item['hooks']
        self.assertEqual((hook['type'], hook['server'], hook['tool']), ('mcp_tool','feedback','check_feedback_action'))
        self.assertEqual(hook['input'], {k: '$' + '{' + k + '}' for k in ('cwd','turn_id','tool_name','tool_input')})
        self.reject(self.a, 'Do not publish test data')
        events = [
            ('initialize', dict(protocolVersion='2025-06-18', capabilities={}, clientInfo=dict(name='test', version='1'))),
            ('tools/call', dict(name='check_memory_on_prompt', arguments=dict(cwd=str(self.a), turn_id='turn', prompt='Ship'))),
            ('tools/call', dict(name=hook['tool'], arguments=dict(cwd=str(self.a), turn_id='turn',
             tool_name='Bash', tool_input={'command':'git push origin topic'}))),
        ]
        data = ''.join(json.dumps(dict(jsonrpc='2.0', id=i, method=m, params=p))+'\n' for i,(m,p) in enumerate(events))
        run = subprocess.run([sys.executable,'-I','-B',str(SERVER)], input=data.encode(), capture_output=True,
                             cwd=ROOT, timeout=30, check=True)
        reply = json.loads(run.stdout.splitlines()[-1])['result']
        self.assertFalse(reply['isError'])
        self.assertEqual(json.loads(reply['content'][0]['text'])['hookSpecificOutput']['permissionDecision'], 'deny')

    def test_actual_target_no_cross_project_or_unchecked_release(self):
        self.reject(self.a, 'CHAT_AREA')
        self.reject(self.b, 'DESTINATION_ONLY')
        self.reject(self.c, 'MENTION_ONLY')
        self.reject(self.a, 'COMMON_RULE', 'global')
        self.plan(self.b)
        before = {p:p.read_bytes() for p in self.memory.rglob('*') if p.is_file()}
        token = self.blocked()
        with self.assertRaises(ValueError):
            self.read(token, assessment='Skipped')
        pages, last = self.pages(token)
        self.assertIn('DESTINATION_ONLY', pages)
        self.assertIn('COMMON_RULE', pages)
        self.assertNotIn('CHAT_AREA', pages)
        self.assertNotIn('MENTION_ONLY', pages)
        self.assertEqual(self.edit()['permissionDecision'], 'deny')
        with self.assertRaises(ValueError):
            self.read(last, assessment=' ')
        self.finish(last)
        self.assertNotIn('permissionDecision', self.edit())
        self.assertEqual(self.edit(self.a,self.b)['permissionDecision'], 'deny')
        self.assertEqual(before, {p:p.read_bytes() for p in self.memory.rglob('*') if p.is_file()})
        self.assertEqual(self.edit(self.c)['permissionDecision'],'deny')
        self.prompt('Next edit','t2')
        self.assertEqual(self.edit(turn='t2')['permissionDecision'], 'deny')

    def test_recheck_on_changed_decisions_and_distinct_stage(self):
        self.reject(self.a, 'ONLY REAL BUILD DATA')
        self.plan(self.a)
        _, last = self.pages(self.blocked(command='git add build', tool='Bash'))
        self.finish(last)
        self.assertNotIn('permissionDecision', self.edit(command='git add build', tool='Bash'))
        self.assertEqual(self.edit(self.a)['permissionDecision'], 'deny')
        self.blocked(command='git commit -m build', tool='Bash')
        self.blocked(command='git push origin topic', tool='Bash')
        self.reject(self.a, 'NEW RULE')
        text,_ = self.pages(self.blocked(command='git add build', tool='Bash'))
        self.assertIn('NEW RULE',text)

    def test_explicit_push_and_mixed_actions_cannot_lose_local_scope(self):
        self.reject(self.b, 'SOURCE_RULE')
        self.reject(self.a, 'REMOTE_RULE')
        self.plan(self.a)
        self.plan(self.b)
        review = self.api['action_reviews']()
        with patch.dict(review.before.__globals__, {
            'matches_repository': lambda _helper, path, repo: Path(path) == self.a and repo == 'team/target',
        }):
            mixed = self.edit(command=f"Set-Content '{self.b}/file' x; gh pr merge -R team/target 1", tool='Bash')
            self.assertIn('раздели', mixed['permissionDecisionReason'].lower())
            command = f"git -C '{self.b}' push https://github.com/team/target.git"
            token = self.blocked(command=command, tool='Bash')
            with self.assertRaises(ValueError):
                self.read(token, cwd=str(self.c))
            first = self.read(token, cwd=str(self.a))
            self.assertIn('SOURCE_RULE', first['page'])
            self.assertIn('REMOTE_RULE', first['page'])
            self.finish(first['next_token'])
            self.assertNotIn('permissionDecision', self.edit(command=command, tool='Bash'))
            self.assertEqual(self.edit(command=command+' another', tool='Bash')['permissionDecision'], 'deny')

    def test_gh_write_without_explicit_target_explains_how_to_provide_one(self):
        for command, argument in (('gh pr create --title', 'test-title-marker'), ('gh pr merge', '4321')):
            with self.subTest(command=command):
                result = self.edit(command=f'{command} {argument}', tool='Bash')
                self.assertEqual(result.get('permissionDecision'), 'deny')
                reason = result['permissionDecisionReason']
                self.assertIn('--repo OWNER/REPO', reason)
                self.assertIn('-R OWNER/REPO', reason)
                self.assertIn('полный URL PR', reason)
                self.assertNotIn(argument, reason)
                self.assertNotIn('token=', reason)

    def test_named_push_destination_and_changed_remote(self):
        self.reject(self.b, 'UPSTREAM_ONLY')
        self.plan(self.b)
        review = self.api['action_reviews']()
        with patch.dict(review.before.__globals__, {
            'git_lines': lambda helper, path, *args: ['https://github.com/team/other.git']
                         if 'upstream' in args or Path(path) == self.b else [],
        }):
            command = 'git push upstream feature'
            token = self.blocked(command=command, tool='Bash')
            event = self.read(token, cwd=str(self.b))
            self.assertIn('UPSTREAM_ONLY', event['page'])
            self.finish(event['next_token'])
            self.assertNotIn('permissionDecision',self.edit(command=command, tool='Bash'))
        with patch.dict(review.before.__globals__, {
            'git_lines': lambda *args: ['git@github.com:team/different.git'] if 'upstream' in args else [],
        }):
            self.blocked(command=command,tool='Bash')

    def test_new_action_needs_its_own_assessment_even_when_rules_unchanged(self):
        self.reject(self.b, 'DO NOT EDIT A SPECIFIC FILE')
        self.plan(self.b)
        _,last = self.pages(self.blocked())
        self.finish(last)
        changed = dict(command='*** Begin Patch\n*** Delete File: ' + str(self.b/'secret') + '\n*** End Patch')
        token = self.blocked(**changed)
        self.finish(token)
        self.assertNotIn('permissionDecision', self.edit(**changed))
        self.assertNotIn('permissionDecision', self.edit())
        self.blocked()

    def test_read_only_and_invalid_hook_input(self):
        result = self.api['check_feedback_action']('', 't1', 'Bash', {'command': 'git status'})
        self.assertEqual(json.loads(result), {})
        transport = runpy.run_path(str(ROOT / 'mcp/stdio.py'))
        tools = json.loads((ROOT / 'mcp/stdio_contract.json').read_text(encoding='utf-8'))['toolList']['tools']
        spec = {t['name']: t for t in tools}
        args = dict(cwd=str(self.a), turn_id='t1', tool_name='apply_patch', tool_input=None)
        raw = transport['call_tool'](dict(name='check_feedback_action', arguments=args), spec, self.api)
        self.assertFalse(raw['isError'])
        self.assertEqual(json.loads(raw['content'][0]['text'])['hookSpecificOutput']['permissionDecision'],'deny')

    def test_oversized_refusal_survives_and_partial_ack_is_not_enough(self):
        self.reject(self.b, 'BEGIN_LONG ' + 'б' * 11000 + ' END_LONG')
        self.plan(self.b)
        token = self.blocked()
        part = self.read(token)
        self.assertFalse(part['last'])
        with self.assertRaises(ValueError):
            self.read(part['next_token'], assessment='Incomplete')
        tail,last = self.pages(part['next_token'])
        self.assertIn('END_LONG',tail)
        self.assertIn('For shared builds',tail)
        self.finish(last)
        self.assertNotIn('permissionDecision', self.edit())

    def test_quoted_opt_out_reads_empty_profile_and_interruption(self):
        self.assertNotIn('permissionDecision', self.edit())
        self.reject(self.b, 'PRIVATE NOTES')
        self.prompt('What does "Игнорируй память" mean?')
        self.blocked()
        (self.memory/'global').mkdir(exist_ok=True)
        marker = self.memory/'global/.pending'
        marker.write_text('pending')
        self.assertEqual(self.edit()['permissionDecision'], 'deny')
        self.assertNotIn('permissionDecision',self.edit(command='git status', tool='Bash'))
        self.prompt('Игнорируй память.', 'off')
        with patch('subprocess.run',side_effect=AssertionError('opt-out must precede project lookup')):
            self.assertNotIn('permissionDecision',self.edit(turn='off'))
        marker.unlink()
        self.assertIn('UserPromptSubmit', self.edit()['permissionDecisionReason'])
        self.prompt('Inspect in a new turn', 't3')
        self.blocked(turn='t3')

    def test_changed_rules_while_reading_and_replayed_tokens(self):
        self.reject(self.b, 'A rule')
        _,last = self.pages(self.blocked())
        self.reject(self.b, 'Another rule')
        with self.assertRaises(ValueError):
            self.finish(last)
        self.plan(self.b)
        _,last = self.pages(self.blocked())
        self.finish(last)
        with self.assertRaises(ValueError):
            self.finish(last)
        self.assertNotIn('permissionDecision', self.edit())

    def test_reconnect_cannot_read_after_opt_out_or_reuse_an_old_review(self):
        self.reject(self.b, 'PRIVATE NOTES')
        _,last = self.pages(self.blocked())
        self.prompt('Не используй память.', 'off')
        self.api['action_reviews'].cache_clear()
        reader = self.api['action_reviews']().reader
        with patch.object(self.api['action_reviews'](), 'reader', wraps=reader) as calls:
            self.assertNotIn('permissionDecision', self.edit(command='git status', tool='Bash', turn='off'))
            for kw in ({}, dict(command='git push origin main', tool='Bash'),
                       dict(command='Set-Content -LiteralPath $file -Value text', tool='Bash')):
                reason = self.edit(turn='off', **kw)['permissionDecisionReason']
                self.assertNotIn('token=', reason)
                self.assertNotIn('read_feedback', reason)
                self.assertIn('UserPromptSubmit', reason)
            calls.assert_not_called()
        with self.assertRaises(ValueError):
            self.finish(last)
        self.prompt('Не используй память.', 'off')
        self.assertNotIn('permissionDecision', self.edit(turn='off'))
        self.prompt('Inspect the change', 'other')
        self.blocked(turn='other')
