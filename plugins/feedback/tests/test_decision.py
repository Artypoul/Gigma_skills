"""Replay the regression through the real review functions with disposable memory."""
import json
import unittest

import test_scope_review as fixture


class DecisionChecks(unittest.TestCase):
    def setUp(self):
        fixture.ActionReview.setUp(self)
        self.rule = 'Жёстко привязывать выбор обработчика к одному примеру Orion.'
        self.reject(self.b, self.rule)
        self.safe = 'Read the selected handler from the operator registry, leave an empty registry idle.'
        self.action = dict(command=f"*** Begin Patch\n*** Update File: {self.b}/entry.py\n+handler = registry.selected\n*** End Patch")

    prompt = fixture.ActionReview.prompt
    reject = fixture.ActionReview.reject
    edit = fixture.ActionReview.edit
    blocked = fixture.ActionReview.blocked
    read = fixture.ActionReview.read
    pages = fixture.ActionReview.pages
    def plan(self, *args):
        return fixture.ActionReview.plan(self, *args)

    def begin(self, proposal):
        payload = json.loads(self.prompt('Review an option'))['hookSpecificOutput']['additionalContext']
        token = json.loads(payload.split('\n', 2)[2])['decision_token']
        return self.read(token, cwd=str(self.b), proposal=proposal)

    def test_old_automatic_compliance_never_unlocks_action(self):
        _, last = self.pages(self.blocked(**self.action))
        result = self.read(last, assessment="All rules checked", verdict="compliant")
        self.assertEqual(result['status'], 'blocked')
        self.assertEqual(self.edit(**self.action)['permissionDecision'], 'deny')

    def test_conflict_detected_at_proposal_before_any_edit(self):
        for proposal in (self.rule, 'Оставить Orion по умолчанию для совместимости.',
                         'Keep /api/orion as a route.', "handler = settings.get('kind', 'ORION')"):
            with self.subTest(proposal=proposal):
                result = self.begin(proposal)
                self.assertEqual(result['status'], 'blocked')
                self.assertNotIn('next_token', result)
        self.plan(self.b, self.safe)

    def test_real_action_rechecked_and_removal_not_blocked(self):
        self.plan(self.b, self.safe)
        for line in ("return args.get('name', 'orion')", "Route('/api/orion', handler)",
                     'DEFAULT_MODE = ORION_MODE', 'default: Orion'):
            raw = self.action['command'].replace('handler = registry.selected', line)
            denial = self.edit(command=raw)['permissionDecisionReason']
            self.assertIn('conflict', denial)
            self.assertNotIn(line, denial)
        removal = self.action['command'].replace('+handler', "-handler = args.get('name', 'orion')\n+handler")
        _, end = self.pages(self.blocked(command=removal))
        self.assertEqual(self.read(end, assessment="Removed the old default", verdict="compliant",
                                   decision_refs=self.refs)['status'], 'checked')
        self.assertEqual(self.edit(command=removal), {})
        self.assertEqual(self.edit(command=removal)['permissionDecision'], 'deny')

    def test_plan_cannot_be_substituted_after_action_or_across_scopes(self):
        self.reject(self.a, 'Do not publish artifacts')
        self.plan(self.a, self.safe)
        _, end = self.pages(self.blocked(**self.action))
        self.assertEqual(self.read(end, verdict='compliant', assessment='Old decision',
                                   decision_refs=self.refs)['status'], 'blocked')
        self.plan(self.b, self.safe)
        _, end = self.pages(self.blocked(**self.action))
        refs = self.refs.copy()
        self.plan(self.b, 'Use an explicitly installed optional integration and no implicit source.')
        with self.assertRaises(ValueError):
            self.read(end, verdict='compliant', assessment='Changed plan', decision_refs=refs)
        self.assertEqual(self.edit(**self.action)['permissionDecision'], 'deny')

    def test_blanket_verdict_and_missing_or_duplicate_evidence_are_rejected(self):
        self.reject(self.b, 'Do not publish a report')
        for bad in ('missing', 'duplicate', 'unknown', 'conflict'):
            page = self.begin(self.safe)
            ids = [row['rule_id'] for row in map(json.loads, page['page'].splitlines()) if 'rule_id' in row]
            self.assertEqual(len(ids), 2)
            evidence = {k:dict(finding='satisfied', fact='Only local changes', reason='No remote requests')
                        for k in ids}
            if bad == 'missing':
                del evidence[ids[0]]
            elif bad != 'duplicate':
                evidence[ids[0]].update(finding=bad, fact='Unclear choice')
            result = self.read(page['next_token'], assessment='All checked', evidence=evidence, verdict='compliant')
            self.assertEqual(result['status'], 'blocked')
            self.assertNotIn('decision_ref', result)

    def test_old_action_assessment_cannot_piggyback_on_valid_decision(self):
        self.plan(self.b, self.safe)
        _, end = self.pages(self.blocked(**self.action))
        self.assertEqual(self.read(end, assessment='All checked', verdict='compliant')['status'], 'blocked')
        self.assertEqual(self.edit(**self.action)['permissionDecision'], 'deny')

    def test_wrong_turn_replacement_and_optout(self):
        page = self.begin(self.safe)
        revoked = page['next_token']
        self.begin(self.safe + ' A different proposal.')
        with self.assertRaises(ValueError):
            self.read(revoked)
        opt = json.loads(self.prompt('Игнорируй память.'))['hookSpecificOutput']['additionalContext']
        self.assertNotIn('decision_token', opt)
        self.assertNotIn('Orion', opt)
        self.assertEqual(self.edit(**self.action), {})
        self.prompt('Inspect', 't2')
        self.assertEqual(self.edit(**self.action, turn='t2')['permissionDecision'], 'deny')

    def test_unrelated_domain_and_different_name(self):
        self.reject(self.c, 'Hardcode selector Delta as default.')
        self.plan(self.c, 'Read approved data from an optional extension.')
        other = self.action['command'].replace(str(self.b), str(self.c)).replace('registry.selected', "'Delta'")
        self.assertIn('conflict', self.edit(command=other)['permissionDecisionReason'])
        self.assertNotIn('conflict', self.edit(command=other.replace('Delta', 'Orion'))['permissionDecisionReason'])

    def test_existing_rule_context_is_not_a_ban_on_the_tools(self):
        self.reject(self.b, 'Жёстко привязывать запуск через Transport из Client Kit к одному примеру Vega.')
        for text in ('Оставить отдельную обработку Vega ради совместимости',
                     'Keep a fixed handler for Vega', 'Сохранить маршрут /api/vega',
                     'Keep the fallback to Vega', 'Вернуть значение VEGA_DEFAULT'):
            with self.subTest(text=text):
                self.assertEqual(self.begin(text)['status'], 'blocked')
        for text in ('Удалить старый маршрут /api/vega.', 'Remove the old default for Vega.',
                     'Проверить причину ошибки /api/vega без изменений.',
                     'Не использовать Vega по умолчанию.', 'Разобрать прежнюю привязку Vega.',
                     'Use the operator-selected /api/transport endpoint.',
                     'Подключать необязательный пакет Vega только по запросу.'):
            with self.subTest(text=text):
                self.assertEqual(self.begin(text)['status'], 'review')
        added = self.action['command'].replace('registry.selected', 'Transport.selected')
        self.assertNotIn('conflict', self.edit(command=added)['permissionDecisionReason'])

    def test_evidence_from_another_proposal_is_not_a_template(self):
        first = self.begin(self.safe)
        key = next(x['rule_id'] for x in map(json.loads, first['page'].splitlines()) if 'rule_id' in x)
        other = self.begin("Do not start until a user chooses the source.")
        old = {key:dict(finding='satisfied', fact='Runtime reads the registry', reason='No default')}
        result = self.read(other['next_token'], verdict='compliant', assessment='Old choice', evidence=old)
        self.assertEqual(result['status'], 'blocked')

    def test_generic_refusal_covers_a_new_instance(self):
        self.reject(self.b, 'Принимать решение сохранить привязку к конкретному курсу или экзамену.')
        for text in ('Закрепить один курс по умолчанию для всех',
                     'Сохранить привязку к конкретному курсу ради совместимости.',
                     'Оставить курс Azur по умолчанию для всех запусков.'):
            self.assertEqual(self.begin(text)['status'], 'blocked')
        for text in ('Курс выбирается в реестре. Без выбора ничего не запускается.',
                     'Разрешить необязательный курс Azur по запросу.'):
            self.assertEqual(self.begin(text)['status'], 'review')

    def test_next_prompt_revokes_old_read_tokens_even_before_lookup(self):
        from unittest.mock import patch
        context = json.loads(self.prompt("Prepare"))['hookSpecificOutput']['additionalContext']
        token = json.loads(context.split('\n', 2)[2])['decision_token']
        page = self.begin(self.safe)
        _, action = self.pages(self.blocked(**self.action))
        self.prompt('Не используй память.', 't2')
        with patch.object(self.api['action_reviews'](), 'reader', side_effect=AssertionError('No lookup')):
            for key, args in [(token, dict(cwd=str(self.b), proposal=self.safe)),
                              (page['next_token'], {}), (action, {})]:
                with self.assertRaises(ValueError):
                    self.read(key, **args)
            self.assertEqual(self.edit(turn='t2', **self.action), {})
            self.assertEqual(self.edit(turn='t1', **self.action)['permissionDecision'], 'deny')

    def test_new_literal_requires_prior_assessment_for_a_generic_binding_rule(self):
        self.reject(self.b, 'Сохранить привязку к конкретному курсу или экзамену.')
        self.plan(self.b, self.safe)
        for addition in ("course = settings.get('course', 'Azur')", "return options.get('type', VIOLET_KIND)",
                         "Route('/api/new-name', handler)", "item = selection or 'Example'",
                         "course = settings.get(\n+  'course',\n+  'Azur',\n+)",
                         "course = selected if selected else 'Azur'"):
            with self.subTest(addition=addition):
                patch = self.action['command'].replace('handler = registry.selected', addition)
                self.assertIn('conflict', self.edit(command=patch)['permissionDecisionReason'])
        # Unrelated literal defaults are subject to an explicit, prior review.
        snippet = "encoding = args.get('encoding', 'utf-8')"
        self.refs.clear()  # The old plan is superseded, its key must not accompany the new one.
        self.plan(self.b, "Read settings with a standard text encoding.\n" + snippet)
        patch = self.action['command'].replace('handler = registry.selected', snippet)
        _, token = self.pages(self.blocked(command=patch))
        result = self.read(token, decision_refs=self.refs, assessment='Text decoding only', verdict='compliant')
        self.assertEqual(result['status'], 'checked')
        self.assertEqual(self.edit(command=patch), {})

    def test_project_rule_sees_only_its_own_patch_even_with_nested_paths(self):
        self.plan(self.b, self.safe)
        other = f"*** Add File: {self.a}/expected.py\n+expected = 'Orion'\n"
        both = self.action['command'].replace('*** End Patch', other + '*** End Patch')
        _, token = self.pages(self.blocked(command=both))
        result = self.read(token, decision_refs=self.refs, assessment='Other workspace only', verdict='compliant')
        self.assertEqual(result['status'], 'checked')
        self.assertEqual(self.edit(command=both), {})
        moved = both.replace(str(self.a), str(self.b))
        self.assertIn('conflict', self.edit(command=moved)['permissionDecisionReason'])

    def test_declared_fixture_does_not_authorize_another_line(self):
        sample = "expected = 'Orion'"
        self.plan(self.b, 'Compare isolated test output only.\n' + sample)
        review = self.action['command'].replace('handler = registry.selected', sample)
        _, token = self.pages(self.blocked(command=review))
        result = self.read(token, decision_refs=self.refs, assessment='Test comparison only', verdict='compliant')
        self.assertEqual(result['status'], 'checked')
        self.assertEqual(self.edit(command=review), {})
        moved = review.replace('entry.py', 'another.py')
        self.assertIn('conflict', self.edit(command=moved)['permissionDecisionReason'])
        changed = review.replace('expected =', 'default =')
        self.assertIn('conflict', self.edit(command=changed)['permissionDecisionReason'])

    def test_build_inputs_must_not_be_mandatory(self):
        self.reject(self.b, 'Делать материалы конкретного экзамена и протокол обязательными входами сборки.')
        self.assertEqual(self.begin('Оставить материалы экзамена обязательными для сборки.')['status'], 'blocked')
        self.assertEqual(self.begin('Требовать прежний протокол экзамена при запуске.')['status'], 'blocked')
        self.assertEqual(self.begin('Добавить необязательный пакет экзамена через реестр.')['status'], 'review')
        self.assertEqual(self.begin('Убрать обязательную зависимость от экзамена.')['status'], 'review')

    def test_generic_default_cannot_be_approved_as_satisfied(self):
        self.reject(self.b, 'Сохранять привязку к конкретному курсу.')
        page = self.begin("course = settings.get('course', 'Azur')")
        rules = [x for x in map(json.loads, page['page'].splitlines()) if 'rule_id' in x]
        self.assertEqual([x.get('requires') for x in rules].count('unrelated'), 1)
        evidence = {x['rule_id']: dict(finding='satisfied', fact='Runtime reads the registry',
                                       reason='Considered ' + x['decision']) for x in rules}
        for row in rules:
            if 'requires' in row:
                evidence[row['rule_id']]['targets'] = [
                    dict(path=str(self.b / 'entry.py'), statement="course = settings.get('course', 'Azur')")]
        result = self.read(page['next_token'], verdict='compliant', assessment='Read settings', evidence=evidence)
        self.assertEqual(result['status'], 'blocked')

    def test_closed_prompt_cannot_reactivate_a_decision_or_read_memory(self):
        from unittest.mock import patch
        context = json.loads(self.prompt("Prepare"))['hookSpecificOutput']['additionalContext']
        token = json.loads(context.split('\n', 2)[2])['decision_token']
        self.prompt('Не используй память.', 't2')
        with patch.object(self.api['action_reviews'](), 'reader', side_effect=AssertionError('No lookup')):
            with self.assertRaises(ValueError):
                self.prompt('Prepare', 't1')
            with self.assertRaises(ValueError):
                self.read(token, cwd=str(self.b), proposal=self.safe)
            current = self.prompt('Prepare', 't2')
            self.assertIn('opted_out', current)
            self.assertNotIn('decision_token', current)

    def test_shell_commands_do_not_exchange_project_rules(self):
        self.plan(self.b, self.safe)
        both = (f"Set-Content '{self.a}/expected.py' \"expected = 'Orion'\"\n"
                f"Set-Content '{self.b}/entry.py' \"handler = registry.selected\"")
        _, end = self.pages(self.blocked(command=both, tool='Bash'))
        self.assertEqual(self.read(end, assessment='Independent projects', verdict='compliant',
                                   decision_refs=self.refs)['status'], 'checked')
        self.assertEqual(self.edit(command=both, tool='Bash'), {})
        moved = both.replace(str(self.a), str(self.b))
        self.assertIn('conflict', self.edit(command=moved, tool='Bash')['permissionDecisionReason'])

    def test_partial_lookup_patch_uses_context_without_scanning_unchanged_calls(self):
        self.reject(self.b, 'Сохранять привязку к конкретному курсу.')
        self.plan(self.b, self.safe)
        raw = self.action['command'].replace('+handler = registry.selected',
            "@@\n course = settings.get(\n     'course',\n+    'Azur',\n )")
        self.assertIn('conflict', self.edit(command=raw)['permissionDecisionReason'])
        for context in (raw.replace("+    'Azur'", "     'Azur'"), raw.replace("+    'Azur'", "-    'Azur'")):
            unrelated = context.replace('*** End Patch', '+handler = registry.selected\n*** End Patch')
            self.assertNotIn('conflict', self.edit(command=unrelated)['permissionDecisionReason'])

    def test_disclosure_does_not_cross_pairs_in_the_same_project(self):
        self.reject(self.b, 'Сохранять привязку к конкретному курсу.')
        course = "course = options.get('type', 'Azur')"
        codec = "encoding = args.get('encoding', 'utf-8')"
        page = self.begin(course + '\n' + codec)
        rules = [x for x in map(json.loads, page['page'].splitlines()) if 'rule_id' in x]
        evidence = {}
        for rule in rules:
            item = dict(finding='unrelated', fact='Fixture and encoding only', reason='No ' + rule['decision'])
            if 'requires' in rule:
                item['targets'] = [dict(path=str(self.b/'test.py'), statement=course),
                                   dict(path=str(self.b/'entry.py'), statement=codec)]
            evidence[rule['rule_id']] = item
        checked = self.read(page['next_token'], verdict='compliant', assessment='Isolated sample', evidence=evidence)
        self.assertEqual(checked['status'], 'decision_checked')
        change = self.action['command'].replace('handler = registry.selected', course)
        self.assertNotIn('conflict', self.edit(command=change.replace('entry.py','test.py'))['permissionDecisionReason'])
        self.assertIn('conflict', self.edit(command=change)['permissionDecisionReason'])

    def test_exact_multiline_evidence_matches_the_same_wrapped_lookup(self):
        self.reject(self.b, 'Сохранять привязку к конкретному курсу.')
        statement = "encoding = args.get(\n    'encoding',\n    'utf-8',\n)"
        page = self.begin(statement)
        evidence = {}
        for rule in map(json.loads, page['page'].splitlines()):
            if 'rule_id' not in rule:
                continue
            item = dict(finding='unrelated', fact='Text decoding only', reason='No ' + rule['decision'])
            if 'requires' in rule:
                item['targets'] = [dict(path=str(self.b/'entry.py'), statement=statement)]
            evidence[rule['rule_id']] = item
        checked = self.read(page['next_token'], verdict='compliant', assessment='Encoding only', evidence=evidence)
        self.assertEqual(checked['status'], 'decision_checked')
        change = self.action['command'].replace('handler = registry.selected', statement.replace('\n', '\n+'))
        self.assertNotIn('conflict', self.edit(command=change)['permissionDecisionReason'])
        self.assertIn('conflict', self.edit(command=change.replace('utf-8', 'utf-16'))['permissionDecisionReason'])
