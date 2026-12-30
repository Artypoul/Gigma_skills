"""Real Feedback dispatch and isolated storage. No model or user profile."""
from base64 import b64encode
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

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

    def test_direct_fixed_value_conflict_requires_changing_the_proposal(self):
        self.reject(self.b, 'Жёстко привязывать рабочий транспорт к Orion.')
        self.plan(self.b, 'Определять рабочий транспорт по настройкам.')
        statement = 'default_theme = "Orion"'
        command = f'*** Begin Patch\n*** Add File: {self.b}/theme.py\n+{statement}\n*** End Patch'

        rejected = self.edit(command=command)
        self.assertEqual(rejected['permissionDecision'], 'deny')
        reason = rejected['permissionDecisionReason']
        self.assertNotIn('Orion', reason)
        self.assertNotIn('default_theme', reason)
        self.assertNotIn('token=', reason)
        context = json.loads(self.prompt('Review an option'))['hookSpecificOutput']['additionalContext']
        token = json.loads(context.split('\n', 2)[2])['decision_token']
        review = self.read(token, cwd=str(self.b), proposal=statement)
        self.assertEqual(review['status'], 'blocked')
        self.assertNotIn('next_token', review)
        self.assertNotIn('decision_ref', review)
        self.assertIn('Если фиксируемое значение прямо совпадает с запретом, измени решение', reason)
        self.assertIn('только для неоднозначного совпадения', reason)
        self.assertIn('requires=unrelated', reason)

    def test_combined_redirects_cannot_lose_fixed_value_evidence(self):
        self.reject(self.b, 'Жёстко привязывать рабочий транспорт к Orion.')
        self.plan(self.b, 'Определять рабочий транспорт по настройкам.')
        statement = """printf '%s\\n' "handler = settings.get('kind', 'Orion')" """
        for redirect, filename, prefix in (
            ('>', 'entry.py', ''), ('>>', 'entry.py', ''),
            ('&>', 'entry.py', ''), ('&>>', 'test_entry.py', 'git status && '),
            ('&>', 'test_entry.py', f"touch '{self.a / 'trace.log'}'; "),
        ):
            with self.subTest(redirect=redirect, prefix=prefix):
                result = self.edit(command=f"{prefix}{statement}{redirect} '{self.b / filename}'", tool='Bash')
                self.assertEqual('deny', result['permissionDecision'])
                self.assertIn('Feedback conflict', result['permissionDecisionReason'])
                self.assertNotIn('token=', result['permissionDecisionReason'])

    def test_git_repository_environment_denies_writes_before_consuming_receipts(self):
        self.reject(self.a, 'REVIEW_SOURCE')
        self.plan(self.a)
        command = 'git add entry.txt'
        _, last = self.pages(self.blocked(command=command, tool='Bash'))
        self.finish(last)
        environment = dict(os.environ)
        for override in ('GIT_DIR', 'GIT_COMMON_DIR', 'GIT_WORK_TREE', 'GIT_CEILING_DIRECTORIES',
                         'GIT_DISCOVERY_ACROSS_FILESYSTEM', 'GIT_INDEX_FILE', 'GIT_OBJECT_DIRECTORY'):
            with self.subTest(override=override), patch.object(os, 'environ', {**environment, override: ''}):
                result = self.edit(command=command, tool='Bash')
                self.assertEqual('deny', result.get('permissionDecision'))
                self.assertNotIn('token=', result['permissionDecisionReason'])
                self.assertEqual({}, self.edit(command='git status', tool='Bash'))
                self.assertEqual({}, self.edit(command=f"touch '{self.c / 'data.txt'}'", tool='Bash'))

        redirected = {**environment, 'GIT_DIR': str(self.b / '.git'), 'GIT_WORK_TREE': str(self.b)}
        with patch.object(os, 'environ', redirected):
            for write in (
                'git commit -m example', 'git merge topic',
                'git push https://github.com/team/topic.git HEAD',
                f"touch '{self.c / 'trace.log'}'; git -C '{self.a}' add entry.txt",
            ):
                with self.subTest(write=write):
                    result = self.edit(command=write, tool='Bash')
                    self.assertEqual('deny', result.get('permissionDecision'))
                    self.assertNotIn('token=', result['permissionDecisionReason'])
            for unaffected in ('git status', 'git log -1', f"Set-Content '{self.c / 'entry.txt'}' sample"):
                with self.subTest(unaffected=unaffected):
                    self.assertEqual({}, self.edit(command=unaffected, tool='Bash'))
        self.assertEqual({}, self.edit(command=command, tool='Bash'))
        self.blocked(command=command, tool='Bash')

        self.prompt('Не используй память.', 'off')
        with patch.object(os, 'environ', redirected):
            self.assertEqual({}, self.edit(command=command, tool='Bash', turn='off'))

    def test_powershell_transfer_checks_all_move_sources_and_effective_copy_destination(self):
        destination = self.root / 'd'
        destination.mkdir()
        self.reject(self.c, 'MOVE_SECOND_SOURCE')
        self.reject(destination, 'TRANSFER_DESTINATION')
        sources = f"'{self.b / 'first.txt'}' , '{self.c / 'second, part.txt'}'"
        move = f"Move-Item -LiteralPath {sources} -Destination '{destination}'"
        page, _ = self.pages(self.blocked(command=move, tool='Bash'))
        self.assertIn('MOVE_SECOND_SOURCE', page)
        self.assertIn('TRANSFER_DESTINATION', page)
        copy = f"Set-Location '{destination}'; Copy-Item -LiteralPath {sources}"
        page, _ = self.pages(self.blocked(command=copy, tool='Bash'))
        self.assertNotIn('MOVE_SECOND_SOURCE', page)
        self.assertIn('TRANSFER_DESTINATION', page)

    def test_cdpath_denies_ambiguous_retry_without_consuming_the_receipt(self):
        local = self.a / 'workspace'
        other = self.c / 'workspace'
        local.mkdir()
        other.mkdir()
        self.reject(local, 'CHECK_LOCAL_WRITE')
        self.plan(local)
        command = "cd -- 'workspace' && echo content > created.txt"
        environment = dict(os.environ)
        with patch.object(os, 'environ', {**environment, 'CDPATH': ''}):
            _, last = self.pages(self.blocked(command=command, tool='Bash'))
            self.finish(last)
        with patch.object(os, 'environ', {**environment, 'CDPATH': str(self.c)}):
            rejected = self.edit(command=command, tool='Bash')
            self.assertEqual('deny', rejected.get('permissionDecision'))
            self.assertNotIn('token=', rejected['permissionDecisionReason'])
            self.assertEqual({}, self.edit(command="pushd 'workspace' && git status", tool='Bash'))
        with patch.object(os, 'environ', {**environment, 'CDPATH': ''}):
            self.assertEqual({}, self.edit(command=command, tool='Bash'))
            self.blocked(command=command, tool='Bash')

    def test_recursive_deletion_checks_nested_repositories_and_rechecks_at_retry(self):
        root = self.b / 'generated'
        nested = root / 'one' / 'nested'
        linked = nested / 'deep' / 'linked'
        nested.mkdir(parents=True)
        env = {key: value for key, value in os.environ.items() if not key.upper().startswith('GIT_')}
        subprocess.run(['git', 'init', '-q', str(nested)], env=env, check=True, capture_output=True)
        posix = f"rm -rf -- '{root}'"
        powershell = f"Remove-Item -Recurse -LiteralPath '{root}'"
        self.assertEqual({}, self.edit(command=posix, tool='Bash'))
        self.assertEqual({}, self.edit(command=powershell, tool='Bash'))
        self.reject(nested, 'NESTED_REPOSITORY_ONLY')
        self.plan(nested)
        page, last = self.pages(self.blocked(command=posix, tool='Bash'))
        self.assertIn('NESTED_REPOSITORY_ONLY', page)
        self.finish(last)

        linked.mkdir(parents=True)
        subprocess.run(
            ['git', 'init', '-q', '--separate-git-dir', str(self.root / 'linked-metadata'), str(linked)],
            env=env, check=True, capture_output=True,
        )
        self.reject(linked, 'NEW_NESTED_REPOSITORY_ONLY')
        page, _ = self.pages(self.blocked(command=posix, tool='Bash'))
        self.assertIn('NESTED_REPOSITORY_ONLY', page)
        self.assertIn('NEW_NESTED_REPOSITORY_ONLY', page)
        self.prompt('Prepare a PowerShell deletion review', 't2')
        page, _ = self.pages(self.blocked(command=powershell, tool='Bash', turn='t2'))
        self.assertIn('NESTED_REPOSITORY_ONLY', page)
        self.assertIn('NEW_NESTED_REPOSITORY_ONLY', page)

    def test_recursive_deletion_keeps_plain_directory_and_bare_git_rules(self):
        env = {key: value for key, value in os.environ.items() if not key.upper().startswith('GIT_')}
        for kind in ('plain', 'bare'):
            with self.subTest(kind=kind):
                root = self.b / kind
                protected = root / 'protected'
                ordinary = root / 'other'
                protected.mkdir(parents=True)
                ordinary.mkdir()
                if kind == 'bare':
                    subprocess.run(
                        ['git', 'init', '-q', '--bare', str(protected)], env=env, check=True, capture_output=True,
                    )
                direct = f"Remove-Item -LiteralPath '{protected}' -Recurse"
                parent = f"Remove-Item -LiteralPath '{root}' -Recurse"
                self.assertEqual({}, self.edit(command=parent, tool='Bash'))
                rule = f'PROTECTED_{kind.upper()}_DIRECTORY'
                self.reject(protected, rule)
                self.blocked(command=direct, tool='Bash')
                helper = self.api['action_reviews']().reader()
                with patch.dict(helper, {'project_dir': Mock(wraps=helper['project_dir'])}):
                    page, _ = self.pages(self.blocked(command=parent, tool='Bash'))
                    self.assertIn(rule, page)
                    checked = set(map(lambda call: Path(call.args[0]), helper['project_dir'].call_args_list))
                self.assertIn(protected, checked)
                self.assertNotIn(ordinary, checked)

    def test_directory_writes_review_only_the_affected_nested_projects(self):
        source = self.b / 'tree'
        destination = self.c / 'tree'
        source_project = source / 'protected'
        destination_project = destination / 'protected'
        unrelated = self.c / 'other'
        env = {key: value for key, value in os.environ.items() if not key.upper().startswith('GIT_')}
        for project, rule in (
            (source_project, 'SOURCE_SUBPROJECT'),
            (destination_project, 'DESTINATION_SUBPROJECT'),
            (unrelated, 'UNRELATED_DESTINATION'),
        ):
            project.mkdir(parents=True)
            subprocess.run(['git', 'init', '-q', str(project)], env=env, check=True, capture_output=True)
            self.reject(project, rule)
        paths = f"'{source}' '{self.c}'"
        for command, source_checked, destination_checked in (
            (f"chmod -R u+x '{source}'", True, False),
            (f'mv {paths}', True, True),
            (f'cp -R {paths}', False, True),
        ):
            with self.subTest(command=command):
                page, _ = self.pages(self.blocked(command=command, tool='Bash'))
                self.assertEqual(source_checked, 'SOURCE_SUBPROJECT' in page)
                self.assertEqual(destination_checked, 'DESTINATION_SUBPROJECT' in page)
                self.assertNotIn('UNRELATED_DESTINATION', page)

    def test_powershell_joined_new_item_and_array_writes_keep_actual_project_rules(self):
        self.reject(self.c, 'Жёстко привязывать рабочий транспорт к Orion.')
        self.plan(self.c, 'Брать транспорт из настроек.')
        content = """'transport = "Orion"'"""
        for command in (
            f"New-Item -Path .. -Name 'c/entry.txt' -ItemType File -Value {content}",
            f"ni -Name '../c/entry.txt' -ItemType File -Value {content}",
            f"Set-Content -Path: '../b/entry.txt', '../c/entry.txt' -Value {content}",
            f'Add-Content -LiteralPath ../b/entry.txt, "../c/entry,2.txt" -Value {content}',
        ):
            with self.subTest(command=command):
                denied = self.edit(command=command, tool='Bash')
                self.assertEqual('deny', denied.get('permissionDecision'))
                self.assertIn('Feedback conflict', denied['permissionDecisionReason'])
                self.assertNotIn('token=', denied['permissionDecisionReason'])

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
        git_env = {key: value for key, value in os.environ.items() if not key.upper().startswith('GIT_')}
        for folder in (self.a, self.b):
            subprocess.run(['git', 'init', '-q', str(folder)], env=git_env, check=True, capture_output=True)
        subprocess.run(['git', '-C', str(self.a), 'remote', 'add', 'origin', '../b'],
                       env=git_env, check=True, capture_output=True)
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

    def test_github_push_standard_ports_work_for_urls_origin_and_pushurl(self):
        env = {key: value for key, value in os.environ.items() if not key.upper().startswith('GIT_')}
        stage = 'https://github.com:443/team/stage.git'
        https = 'https://github.com:443/team/target.git'
        ssh = 'ssh://git@github.com:22/team/target.git'
        for folder, url in ((self.a, stage), (self.b, https)):
            subprocess.run(['git', 'init', '-q', str(folder)], env=env, check=True, capture_output=True)
            subprocess.run(['git', '-C', str(folder), 'remote', 'add', 'origin', url],
                           env=env, check=True, capture_output=True)
        subprocess.run(['git', '-C', str(self.a), 'remote', 'set-url', '--push', 'origin', ssh],
                       env=env, check=True, capture_output=True)
        self.reject(self.b, 'STANDARD_PORT_TARGET')
        for address in (https, ssh, 'origin'):
            with self.subTest(address=address):
                token = self.blocked(command=f'git push {address} HEAD', tool='Bash')
                self.assertIn('STANDARD_PORT_TARGET', self.read(token, cwd=str(self.b))['page'])
        for address in ('https://github.com:444/team/target.git', 'ssh://git@other.invalid:22/team/target.git'):
            with self.subTest(address=address):
                self.assertEqual({}, self.edit(command=f'git push {address} HEAD', tool='Bash'))

    def test_git_push_effective_recursive_settings_fail_closed_before_receipt(self):
        env = {key: value for key, value in os.environ.items() if not key.upper().startswith('GIT_')}
        empty_config = self.root / 'empty-config'
        empty_config.write_text('', encoding='utf-8')
        env.update(GIT_CONFIG_GLOBAL=str(empty_config), GIT_CONFIG_SYSTEM=str(empty_config))

        def metadata(folder, *args):
            subprocess.run(['git', '-C', str(folder), *args], env=env, check=True, capture_output=True)

        for folder in (self.a, self.b):
            metadata(folder, 'init', '-q')
        metadata(self.a, 'remote', 'add', 'fixture', '../b')
        nested = self.a / 'nested'
        nested.mkdir()
        prefix = f"git -C '{nested}' push"
        def action(flags=''):
            return self.edit(command=f'{prefix} {flags} fixture HEAD', tool='Bash')

        def denied(flags=''):
            result = action(flags)
            self.assertEqual('deny', result.get('permissionDecision'))
            self.assertNotIn('token=', result['permissionDecisionReason'])

        with patch.object(os, 'environ', env):
            self.assertEqual({}, action())
            metadata(self.a, 'config', '--local', 'submodule.recurse', 'true')
            denied()
            self.assertEqual({}, action('--no-recurse-submodules'))
            metadata(self.a, 'config', '--local', 'push.recurseSubmodules', 'check')
            self.assertEqual({}, action())
            metadata(self.a, 'config', '--local', 'push.recurseSubmodules', 'only')
            denied()
            self.assertEqual({}, action('--recurse-submodules no'))
            metadata(self.a, 'config', '--local', 'push.recurseSubmodules', 'invalid')
            denied()
            metadata(self.a, 'config', '--local', 'push.recurseSubmodules', 'no')
            with patch.object(os, 'environ', {**env, 'GIT_CONFIG_COUNT': '1',
                              'GIT_CONFIG_KEY_0': 'push.recurseSubmodules', 'GIT_CONFIG_VALUE_0': 'on-demand'}):
                denied()
                self.assertEqual({}, action('--recurse-submodules=check'))
            calls = self.api['action_reviews']().before.__globals__
            git_metadata = calls['git_metadata']
            def failing_config(helper, folder, *args):
                if args and args[0] == 'config' and 'recursesubmodules' in args[-1]:
                    return subprocess.CompletedProcess(args, 128, b'', b'confidential diagnostic')
                return git_metadata(helper, folder, *args)
            with patch.dict(calls, {'git_metadata': failing_config}):
                denied()

            self.reject(self.a, 'RECURSION_REVIEW_REQUIRED')
            self.plan(self.a)
            _, last = self.pages(self.blocked(command=f'{prefix}  fixture HEAD', tool='Bash'))
            self.finish(last)
            metadata(self.a, 'config', '--local', 'push.recurseSubmodules', 'on-demand')
            denied()
            metadata(self.a, 'config', '--local', 'push.recurseSubmodules', 'no')
            self.assertEqual({}, action())
            self.blocked(command=f'{prefix}  fixture HEAD', tool='Bash')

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

    def test_local_push_checks_actual_destination_and_rechecks_when_it_changes(self):
        env = {key: value for key, value in os.environ.items() if not key.upper().startswith('GIT_')}
        for folder in (self.a, self.b, self.c):
            subprocess.run(['git', 'init', '-q', str(folder)], env=env, check=True, capture_output=True)

        def git(*args):
            subprocess.run(['git', '-C', str(self.a), *args], env=env, check=True, capture_output=True)

        git('remote', 'add', 'fixture', '../c')
        git('remote', 'set-url', '--push', 'fixture', '../b')
        git('config', '--local', 'remote.pushDefault', 'fixture')
        self.reject(self.a, 'LOCAL_PUSH_SOURCE_RULE')
        self.reject(self.b, 'LOCAL_PUSH_DESTINATION_RULE')
        self.reject(self.c, 'CHANGED_PUSH_DESTINATION_RULE')
        self.reject(self.a, 'GLOBAL_PUSH_RULE', scope='global')
        for directory in (self.a, self.b):
            self.plan(directory)
        nested = self.a / 'nested'
        nested.mkdir()
        for destination in ('../b', '../b/.git', self.b.as_uri(), 'fixture', ''):
            with self.subTest(destination=destination):
                command = f"git -C '{nested}' push {destination} HEAD:refs/heads/review-test"
                if not destination:
                    command = f"git -C '{nested}' push"
                token = self.blocked(command=command, tool='Bash')
                review = self.api['action_reviews']().pending[token]
                self.assertEqual((str(nested), str(self.b)), review.directories)
                last = token
                if destination == '../b':
                    page, last = self.pages(token)
                    self.assertIn('LOCAL_PUSH_SOURCE_RULE', page)
                    self.assertIn('LOCAL_PUSH_DESTINATION_RULE', page)
                    self.assertIn('GLOBAL_PUSH_RULE', page)
                    self.assertNotIn('CHANGED_PUSH_DESTINATION_RULE', page)
                self.finish(last)
                self.assertNotIn('permissionDecision', self.edit(command=command, tool='Bash'))
                self.blocked(command=command, tool='Bash')

        command = f"git -C '{self.a}' push fixture HEAD:refs/heads/review-test"
        token = self.blocked(command=command, tool='Bash')
        self.finish(token)
        git('remote', 'set-url', '--push', 'fixture', '../c')
        token = self.blocked(command=command, tool='Bash')
        page, _ = self.pages(token)
        self.assertIn('CHANGED_PUSH_DESTINATION_RULE', page)
        self.assertNotIn('LOCAL_PUSH_DESTINATION_RULE', page)
        for destination in ('../missing', '../b/no-repository', '"$target"'):
            answer = self.edit(command=f'git push {destination} HEAD', tool='Bash')
            self.assertEqual('deny', answer['permissionDecision'])
            self.assertNotIn('token=', answer['permissionDecisionReason'])
        bare = self.root / 'bare space.git'
        subprocess.run(['git', 'init', '-q', '--bare', str(bare)], env=env, check=True, capture_output=True)
        self.reject(bare, 'BARE_DESTINATION_RULE')
        for destination in ("'../bare space'", bare.as_uri()):
            token = self.blocked(command=f'git push {destination} HEAD', tool='Bash')
            review = self.api['action_reviews']().pending[token]
            self.assertEqual((str(self.a), str(bare)), review.directories)

    def test_shell_deletion_keeps_path_review_without_a_fixed_value_conflict(self):
        self.reject(self.b, 'Жёстко привязывать рабочий транспорт к Orion.')
        self.plan(self.b, 'Удалить устаревший файл из проекта.')
        path = self.b / 'default_Orion.py'
        output = self.b / 'trace.log'
        for command in (
            f"rm '{path}'",
            f"Remove-Item -LiteralPath '{path}'",
            f"rm '{path}' > '{output}'",
            f"Remove-Item -LiteralPath '{path}' | Out-File '{output}'",
        ):
            with self.subTest(command=command):
                token = self.blocked(command=command, tool='Bash')
                review = self.api['action_reviews']().pending[token]
                last = token if review.complete else self.pages(token)[1]
                self.finish(last)
                self.assertNotIn('permissionDecision', self.edit(command=command, tool='Bash'))
                self.blocked(command=command, tool='Bash')
        for command in (
            f"rm '{path}'; Set-Content '{self.b / 'entry.py'}' 'default_transport = \"Orion\"'",
            f"rm '{path}' > '{path}'",
            f"rm '{path}' | Set-Content '{self.b / 'entry.py'}' 'default_transport = \"Orion\"'",
        ):
            with self.subTest(command=command):
                answer = self.edit(command=command, tool='Bash')
                self.assertIn('Feedback conflict', answer['permissionDecisionReason'])

    def test_unresolved_push_destination_fails_without_a_review_token(self):
        git_env = {key: value for key, value in os.environ.items() if not key.upper().startswith('GIT_')}
        for folder in (self.a, self.b):
            subprocess.run(['git', 'init', '-q', str(folder)], env=git_env, check=True, capture_output=True)

        def check(command):
            return self.edit(command=command, tool='Bash')

        for command in ('git push missing-target HEAD', 'git push origin HEAD', 'git push'):
            with self.subTest(command=command):
                result = check(command)
                self.assertEqual('deny', result['permissionDecision'])
                self.assertNotIn('token=', result['permissionDecisionReason'])
        self.assertEqual({}, check('git push ../b HEAD'))
        subprocess.run(['git', '-C', str(self.a), 'remote', 'add', 'origin', '../b'],
                       env=git_env, check=True, capture_output=True)
        self.assertEqual({}, check('git push origin HEAD'))
        self.assertEqual({}, check('git push'))

    def test_explicit_push_url_rechecks_local_rewrites_before_consuming_receipt(self):
        self.assert_explicit_push_url_rechecks_rewrite('pushInsteadOf')

    def test_explicit_push_url_rechecks_even_fetch_rewrites(self):
        self.assert_explicit_push_url_rechecks_rewrite('insteadOf')

    def test_push_shorthand_without_named_remote_still_checks_url_rewrite(self):
        git_env = {key: value for key, value in os.environ.items() if not key.upper().startswith('GIT_')}
        production_url = 'git@github.com:team/production.git'
        subprocess.run(['git', 'init', '-q', str(self.a)], env=git_env, check=True, capture_output=True)
        git = ['git', '-C', str(self.a)]
        subprocess.run([*git, 'config', '--local', f'url.{production_url}.pushInsteadOf', 'alias'],
                       env=git_env, check=True, capture_output=True)
        result = self.edit(command='git push alias HEAD', tool='Bash')
        self.assertEqual(result.get('permissionDecision'), 'deny')
        self.assertIn('перенаправляет', result['permissionDecisionReason'])
        self.assertNotIn(production_url, result['permissionDecisionReason'])

    def test_explicit_push_url_does_not_treat_git_config_error_as_no_rewrite(self):
        calls = self.api['action_reviews']().before.__globals__
        def metadata(_helper, _path, *args):
            return subprocess.CompletedProcess(args, 128, b'', b'private Git diagnostic')
        with patch.dict(calls, {'git_metadata': metadata}):
            result = self.edit(command='git push https://github.com/team/stage.git HEAD', tool='Bash')
        self.assertEqual(result.get('permissionDecision'), 'deny')
        self.assertNotIn('private Git diagnostic', result['permissionDecisionReason'])
        self.assertNotIn('token=', result['permissionDecisionReason'])

    def test_explicit_push_checks_environment_configuration_overrides(self):
        source = 'https://github.com/team/stage.git'
        key = 'url.git@github.com:team/production.git.pushInsteadOf'
        git_env = {key: value for key, value in os.environ.items() if not key.upper().startswith('GIT_')}
        git_env['CODEX_FEEDBACK_HOME'] = str(self.memory)
        git = ['git', '-C', str(self.a)]
        subprocess.run([*git, 'init', '-q'], env=git_env, check=True, capture_output=True)
        subprocess.run([*git, 'remote', 'add', 'origin', source], env=git_env, check=True, capture_output=True)
        subprocess.run(['git', '-C', str(self.b), 'init', '-q'],
                       env=git_env, check=True, capture_output=True)
        config = self.root / 'git-overrides'
        subprocess.run([*git, 'config', '--file', str(config), key, source],
                       env=git_env, check=True, capture_output=True)
        empty_config = self.root / 'git-empty-config'
        empty_config.write_text('', encoding='utf-8')
        script = """
import runpy
import sys

server = runpy.run_path(sys.argv[1])
cwd = sys.argv[2]
server['check_memory_on_prompt'](cwd, 'Check push', 'turn')
result = server['check_feedback_action'](
    cwd, 'turn', 'Bash', {'command': 'git push https://github.com/team/stage.git HEAD'})
print(result)
"""
        scenarios = (
            ({'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': key, 'GIT_CONFIG_VALUE_0': source}, 'перенаправляет'),
            ({'GIT_CONFIG_PARAMETERS': f"'{key}={source}'"}, 'перенаправляет'),
            ({'GIT_CONFIG_GLOBAL': str(config)}, 'перенаправляет'),
            ({'GIT_CONFIG_SYSTEM': str(config)}, 'перенаправляет'),
            ({'GIT_CONFIG_SYSTEM': str(config), 'GIT_CONFIG_NOSYSTEM': '1'}, None),
            ({'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'user.name', 'GIT_CONFIG_VALUE_0': ''}, None),
            ({'GIT_DIR': str(self.b / '.git')}, 'не смог проверить'),
        )
        for overrides, expected in scenarios:
            with self.subTest(variables=tuple(overrides)):
                env = {**git_env, 'GIT_CONFIG_GLOBAL': str(empty_config),
                       'GIT_CONFIG_SYSTEM': str(empty_config), **overrides}
                run = subprocess.run([sys.executable, '-B', '-X', 'utf8', '-c', script, str(SERVER), str(self.a)],
                                     env=env, capture_output=True, check=True)
                reply = json.loads(run.stdout)
                if expected is None:
                    self.assertEqual(reply, {})
                else:
                    result = reply.get('hookSpecificOutput', {})
                    self.assertEqual(result.get('permissionDecision'), 'deny')
                    self.assertIn(expected, result['permissionDecisionReason'])
                    self.assertNotIn(source, result['permissionDecisionReason'])
                    self.assertNotIn('production', result['permissionDecisionReason'])

    def assert_explicit_push_url_rechecks_rewrite(self, setting):
        git_env = {key: value for key, value in os.environ.items() if not key.upper().startswith('GIT_')}
        stage_url = 'https://github.com/team/stage.git'
        production_url = 'git@github.com:team/production.git'

        def git(folder, *arguments):
            subprocess.run(['git', '-C', str(folder), *arguments], check=True, env=git_env, capture_output=True)

        git(self.a, 'init', '-q')
        git(self.a, 'remote', 'add', 'origin', stage_url)
        git(self.b, 'init', '-q')
        git(self.b, 'remote', 'add', 'origin', production_url)
        self.reject(self.a, 'STAGE_RULE')
        self.reject(self.b, 'PRODUCTION_RULE')
        self.plan(self.a)
        command = f'git push {stage_url} HEAD'
        key = f"url.{production_url.removesuffix('.git')}.{setting}"
        git(self.a, 'config', '--local', key, stage_url + '-unrelated')
        _, receipt_token = self.pages(self.blocked(command=command, tool='Bash'))
        self.finish(receipt_token)
        git(self.a, 'config', '--local', '--replace-all', key, 'https://github.com/team/stage')
        result = self.edit(command=command, tool='Bash')
        self.assertEqual(result.get('permissionDecision'), 'deny')
        reason = result['permissionDecisionReason']
        self.assertIn('перенаправляет', reason)
        self.assertIn('конечный URL', reason)
        self.assertNotIn(stage_url, reason)
        self.assertNotIn(production_url, reason)
        self.assertNotIn('token=', reason)
        git(self.a, 'config', '--local', '--unset-all', key)
        # The same clean explicit URL is permitted after a fresh review.
        self.refs.clear()
        self.plan(self.a)
        self.finish(self.blocked(command=command, tool='Bash'))
        self.assertEqual(self.edit(command=command, tool='Bash'), {})

    def test_gh_pr_creation_without_head_checks_the_possible_push_source(self):
        self.reject(self.a, 'SOURCE_ONLY')
        self.reject(self.b, 'DESTINATION_ONLY')
        calls = self.api['action_reviews']().before.__globals__
        with patch.dict(calls, {'matches_repository': lambda _helper, path, _repo: Path(path) == self.b}):
            for operation in ('create', 'new'):
                command = f'gh pr {operation} --repo team/topic --fill'
                token = self.blocked(command=command, tool='Bash')
                page = self.read(token, cwd=str(self.b))
                self.assertIn('SOURCE_ONLY', page['page'])
                self.assertIn('DESTINATION_ONLY', page['page'])

            for command in ('gh pr create --repo team/topic --head topic --fill',
                            'gh pr merge --repo team/topic 123'):
                token = self.blocked(command=command, tool='Bash')
                page = self.read(token, cwd=str(self.b))
                self.assertNotIn('SOURCE_ONLY', page['page'])
                self.assertIn('DESTINATION_ONLY', page['page'])
            mcp = json.loads(self.api['check_feedback_action'](
                str(self.a), 't1', 'mcp__github__create_pull_request', dict(owner='team', repo='topic')))
            reason = mcp['hookSpecificOutput']['permissionDecisionReason']
            page = self.read(reason.split('token=')[1].split()[0], cwd=str(self.b))
            self.assertNotIn('SOURCE_ONLY', page['page'])
            self.assertIn('DESTINATION_ONLY', page['page'])

    def test_github_file_payload_checks_contents_before_issuing_receipt(self):
        self.reject(self.b, 'Сохранять привязку к конкретному курсу.')
        self.plan(self.b, 'Preserve the optional setting.')

        def action(operation, *, native=True, **arguments):
            tool = ('mcp__codex_apps__github_' if native else 'mcp__github__') + operation
            target = dict(repository_full_name='team/topic') if native else dict(owner='team', repo='topic')
            return json.loads(self.api['check_feedback_action'](
                str(self.a), 't1', tool, {**target, **arguments}))

        def reason(result):
            return result['hookSpecificOutput']['permissionDecisionReason']

        def checkout_git(_helper, path, *args):
            if Path(path) == self.b:
                return ([str(self.b)] if args[0] == 'rev-parse' else ['git@github.com:team/topic.git'])
            return []

        calls = self.api['action_reviews']().before.__globals__
        with patch.dict(calls, {'git_lines': checkout_git}):
            body = "course = settings.get('course', 'Azur')"
            payload = dict(path='source.py', content=body)
            first = reason(action('create_file', **payload))
            token = first.split('token=')[1].split()[0]
            with self.assertRaises(ValueError):
                self.read(token, cwd=str(self.c))
            binding = self.read(token, cwd=str(self.b))
            self.assertNotIn('next_token', binding)
            with self.assertRaises(ValueError):
                self.read(token)
            blocked = reason(action('create_file', **payload))
            self.assertIn('Feedback conflict', blocked)
            self.assertNotIn(body, blocked)
            self.assertNotIn('token=', blocked)

            reference = dict(path='existing.py', type='blob', mode='100644', sha='a' * 40)
            for operation, native, arguments in (
                ('update_file', True, payload),
                ('create_tree', True, dict(tree_elements=[reference, dict(**payload, type='blob', mode='100644')])),
                ('create_blob', True, dict(content=body)),
                ('create_blob', True, dict(content=b64encode(body.encode()).decode(), encoding='base64')),
                ('create_or_update_file', False, payload),
                ('push_files', False, dict(files=[dict(path='safe.txt', content='safe'), payload])),
            ):
                with self.subTest(operation=operation):
                    self.assertIn('Feedback conflict', reason(action(operation, native=native, **arguments)))
            for path in ('../outside.py', '/outside.py', 'C:/outside.py', r'sub\..\outside.py'):
                with self.subTest(path=path):
                    denied = reason(action('create_file', path=path, content='safe'))
                    self.assertNotIn('token=', denied)

            safe = dict(path='sources/valid.py', content='def run():\n    return True')
            safe_token = reason(action('create_file', **safe)).split('token=')[1].split()[0]
            _, last = self.pages(safe_token)
            self.finish(last)
            self.assertEqual(action('create_file', **safe), {})

            for operation, arguments in (
                ('create_blob', dict(content='/w==', encoding='base64')),
                ('create_tree', dict(tree_elements=[reference])),
            ):
                with self.subTest(operation=operation):
                    token = reason(action(operation, **arguments)).split('token=')[1].split()[0]
                    self.finish(token)
                    self.assertEqual(action(operation, **arguments), {})
            self.assertNotIn('token=', reason(action('create_blob', content='!!!', encoding='base64')))

    def test_github_file_targets_use_checkout_root_and_keep_empty_rule_flow(self):
        git_env = {key: value for key, value in os.environ.items() if not key.upper().startswith('GIT_')}
        subprocess.run(['git', 'init', '-q', str(self.b)], check=True, env=git_env)
        subprocess.run(['git', '-C', str(self.b), 'remote', 'add', 'origin',
                        'https://github.com/team/topic.git'], check=True, env=git_env)
        subdir = self.b / 'nested'
        subdir.mkdir()

        statement = "course = settings.get('course', 'Azur')"

        def action(path):
            return json.loads(self.api['check_feedback_action'](
                str(self.a), 't1', 'mcp__codex_apps__github_update_file',
                dict(repository_full_name='team/topic', path=path, content=statement)))

        def reason(result):
            return result['hookSpecificOutput']['permissionDecisionReason']

        token = reason(action('entry.py')).split('token=')[1].split()[0]
        self.assertEqual(self.read(token, cwd=str(subdir))['status'], 'no_rules')
        self.assertEqual(action('entry.py'), {})
        self.assertNotIn('token=', reason(action('../entry.py')))

        self.reject(self.b, 'Сохранять привязку к конкретному курсу.')
        self.plan(self.b, statement)
        token = reason(action('entry.py')).split('token=')[1].split()[0]
        self.assertNotIn('Azur', repr(self.api['action_reviews']().pending))
        _, last = self.pages(token)
        self.finish(last)
        self.assertEqual(action('entry.py'), {})
        self.assertIn('Feedback conflict', reason(action('nested/entry.py')))

    def test_native_repository_creation_checks_cwd_rules_without_an_origin(self):
        create = 'mcp__github__create_repository'
        args = dict(name='new-project', organization='team', private=True, autoInit=True)

        def action(data=args, *, turn='t1', tool=create):
            return json.loads(self.api['check_feedback_action'](str(self.a), turn, tool, data))

        def reason(result):
            hook = result['hookSpecificOutput']
            self.assertEqual('deny', hook['permissionDecision'])
            return hook['permissionDecisionReason']

        def no_origin(*_args):
            self.fail('Creation must not inspect a Git origin')

        calls = self.api['action_reviews']().before.__globals__
        self.reject(self.b, 'OTHER_CHECKOUT_RULE')
        with patch.dict(calls, {'git_lines': no_origin}):
            self.assertEqual({}, action())
            self.assertEqual({}, action(dict(name='personal-project')))
            self.assertIn('UserPromptSubmit', reason(action(turn='t2')))
            self.assertNotIn('token=', reason(action(dict(args, owner='other', repo='existing'))))

            self.reject(self.a, 'CWD_RULE')
            self.reject(self.a, 'GLOBAL_RULE', scope='global')
            self.plan(self.a, 'Create a private disposable repository.')
            token = reason(action()).split('token=')[1].split()[0]
            page, last = self.pages(token)
            self.assertIn('CWD_RULE', page)
            self.assertIn('GLOBAL_RULE', page)
            self.assertNotIn('OTHER_CHECKOUT_RULE', page)
            self.finish(last)

            for change in (dict(name='other'), dict(organization='elsewhere'), dict(private=False),
                           dict(autoInit=False), dict(description='Different purpose')):
                with self.subTest(change=change):
                    self.assertIn('token=', reason(action(dict(args, **change))))
            self.assertEqual({}, action())
            self.assertIn('token=', reason(action()))

        with patch.dict(calls, {'git_lines': lambda _, path, *args:
                                ['git@github.com:team/topic.git'] if Path(path) == self.b else []}):
            result = action(dict(owner='team', repo='topic'), tool='mcp__github__create_pull_request')
            token = reason(result).split('token=')[1].split()[0]
            page = self.read(token, cwd=str(self.b))
            self.assertIn('OTHER_CHECKOUT_RULE', page['page'])
            self.assertNotIn('CWD_RULE', page['page'])
            self.assertIn('token=', reason(action(dict(owner='team', repo='topic'),
                                                   tool='mcp__github__create_pull_request')))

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
