import importlib.util
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest import mock


HELPER = Path(__file__).resolve().parents[1] / 'hooks' / 'action_targets.py'


class ActionTargetsTest(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('action_targets', HELPER)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.cwd = Path(temporary.name).resolve()
        self.first = self.cwd / 'source dir'
        self.second = self.cwd / 'destination'
        self.first.mkdir()
        self.second.mkdir()

    def targets(self, command, **extra):
        return self.module.action_targets(str(self.cwd), 'Bash', dict(command=command, **extra))

    def test_patch_routes_every_header_and_move_ignores_body(self):
        command = (
            '*** Begin Patch\n'
            '*** Update File: source dir/old.txt\n'
            '*** Move to: destination/renamed.txt\n'
            '@@\n'
            '-old\n'
            '+*** Add File: /unrelated.txt\n'
            '*** Add File: destination/new/nested.txt\n'
            '+content\n'
            '*** Delete File: source dir/deleted.txt\n'
            '*** End Patch\n'
        )
        self.assertEqual(
            ('write', (str(self.first), str(self.second)), None),
            self.module.action_targets(str(self.cwd), 'apply_patch', {'command': command}),
        )

    def test_patch_payload_fields_route_files_and_additions(self):
        patch = '*** Begin Patch\n*** Add File: source dir/item\n+hello\n*** End Patch'
        for field in ('patch', 'input', 'command'):
            with self.subTest(field=field):
                additions = {}
                targets = self.module.action_targets(
                    str(self.cwd), 'apply_patch', {field: patch}, additions=additions,
                )
                self.assertEqual(('write', (str(self.first),), None), targets)
                self.assertEqual({self.first: [(self.first / 'item', [('hello', True)])]}, additions)
        for payload in ({}, {'patch': ''}, {'input': '  '}, {'input': None}, {'patch': 42},
                        {'input': patch, 'patch': patch}, {'input': patch, 'command': ''},
                        {'patch': 'bad', 'command': patch}):
            with self.subTest(payload=payload), self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.module.action_targets(str(self.cwd), 'apply_patch', payload)

    def test_shell_redirection_and_named_powershell_targets(self):
        expected = ('write', (str(self.first), str(self.second)), None)
        self.assertEqual(expected, self.targets(
            "Set-Content -Value 'rm x; git push' -LiteralPath 'source dir/item'; "
            "'example > no' | Out-File -FilePath destination/result"
        ))
        self.assertEqual(expected, self.targets(
            "printf '%s' '>> example' > 'source dir/item' && cp -f one destination/result"
        ))

    def test_combined_redirects_keep_the_producer_and_separate_background_commands(self):
        producer = r"""printf '%s\n' "handler = settings.get('kind', 'Orion')" """
        for redirect in ('>', '>>', '&>', '&>>', '2>'):
            with self.subTest(redirect=redirect):
                additions = {}
                command = f'{producer}{redirect} destination/entry.py 2>&1'
                self.assertEqual(
                    ('write', (str(self.second),), None),
                    self.module.action_targets(str(self.cwd), 'Bash', {'command': command}, additions=additions),
                )
                self.assertIn('Orion', additions[self.second][0][1][0])
        self.assertIsNone(self.targets("""printf '%s' '&>> destination/entry.py' 2>&1"""))
        additions = {}
        self.assertEqual(
            ('write', (str(self.second),), None),
            self.module.action_targets(
                str(self.cwd), 'Bash', {'command': f'{producer}& > destination/entry.py'}, additions=additions,
            ),
        )
        self.assertNotIn('Orion', repr(additions))

    def test_posix_escapes_preserve_write_destinations(self):
        destination = self.cwd / 'destination space'
        destination.mkdir()
        for command, stage in (
            (r'touch ../destination\ space/created.txt', 'write'),
            (r'to\uch ../destination\ space/created.txt', 'write'),
            (r'cd ../destination\ space && touch created.txt', 'write'),
            (r'git -C ../destination\ space add created.txt', 'write'),
            (r'git -C ../destination\ space commit -m "quoted \"part\""', 'commit'),
            (r'echo hello > ../destination\ space/created.txt', 'write'),
            ('touch ../destina\\\ntion\\ space/created.txt', 'write'),
        ):
            with self.subTest(command=command), mock.patch.object(self.module, '_POSIX_SHELL', True, create=True):
                self.assertEqual((stage, (str(destination),), None),
                                 self.targets(command, workdir=str(self.first)))
        with mock.patch.object(self.module, '_POSIX_SHELL', True, create=True):
            self.assertIsNone(self.targets(r'git -C ../destination\ space status'))
            self.assertIsNone(self.targets(r'git log --grep "quoted \"part\""'))
            with self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.targets(r'touch "../destination\" space/created.txt"', workdir=str(self.first))

    @unittest.skipUnless(os.name == 'nt', 'Windows shell behavior')
    def test_windows_ambiguous_unquoted_whitespace_is_rejected(self):
        destination = self.cwd / 'destination space'
        destination.mkdir()
        for command in (
            r'touch ../destination\ space/created.txt',
            r'cd ../destination\ space && touch created.txt',
            r'git -C ../destination\ space add created.txt',
            r'echo hello > ../destination\ space/created.txt',
        ):
            with self.subTest(command=command), self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.targets(command, workdir=str(self.first))
        self.assertIsNone(self.targets(r'git -C ../destination\ space status'))
        self.assertEqual(('write', (str(destination),), None),
                         self.targets(r'touch "destination space\created.txt"'))
        self.assertEqual(('write', (str(self.second),), None),
                         self.targets(r'touch destination\created.txt'))

    @unittest.skipUnless(os.name == 'nt', 'Windows shell behavior')
    def test_windows_git_directory_with_trailing_backslash_cannot_hide_a_write(self):
        for arguments, stage in (('add entry.txt', 'write'), ('push', 'push'), ('commit -m test', 'commit')):
            with self.subTest(arguments=arguments):
                self.assertEqual(
                    (stage, (str(self.second),), None),
                    self.targets(r'git -C ..\destination\ ' + arguments, workdir=str(self.first)),
                )
        self.assertEqual(
            ('write', (self.cwd.anchor,), None),
            self.targets(f'git -C {self.cwd.anchor} add entry.txt'),
        )
        for read in ('status', 'help', '--help'):
            with self.subTest(read=read):
                self.assertIsNone(self.targets(r'git -C ..\destination\ ' + read, workdir=str(self.first)))

    def test_deletion_operands_do_not_enter_pipeline_or_redirect_additions(self):
        for command in (
            "rm 'source dir/default_Orion.py' > destination/trace",
            "Remove-Item -LiteralPath 'source dir/default_Orion.py','source dir/other_Orion.py'"
            " | Out-File -LiteralPath destination/trace",
            "Remove-Item -LiteralPath: 'source dir/default_Orion.py' , 'source dir/other_Orion.py'"
            " | Out-File -LiteralPath destination/trace",
            "Remove-Item -LiteralPath:'source dir/default_Orion.py' | Out-File destination/trace",
        ):
            with self.subTest(command=command):
                additions = {}
                self.assertEqual(
                    ('write', (str(self.first), str(self.second)), None),
                    self.module.action_targets(str(self.cwd), 'Bash', {'command': command}, additions=additions),
                )
                self.assertEqual({self.second}, set(additions))
                self.assertEqual(self.second / 'trace', additions[self.second][0][0])
                self.assertNotIn('Orion', repr(additions))

    def test_local_push_callback_adds_destination_to_source_scope(self):
        for command, option in (
            ("git -C 'source dir' push ../destination", 'resolve_push_url'),
            ("git -C 'source dir' push fixture", 'resolve_push'),
        ):
            with self.subTest(command=command):
                callback = mock.Mock(return_value=self.second)
                self.assertEqual(
                    ('push', (str(self.first), str(self.second)), None),
                    self.module.action_targets(str(self.cwd), 'Bash', {'command': command}, **{option: callback}),
                )

    def test_moves_include_both_sides_and_copies_only_destination(self):
        self.assertEqual(
            ('write', (str(self.first), str(self.second)), None),
            self.targets("mv 'source dir/item' destination/new"),
        )
        self.assertEqual(
            ('write', (str(self.second),), None),
            self.targets("Copy-Item -Destination destination/new -LiteralPath 'source dir/item'"),
        )

    def test_cdpath_only_blocks_writes_depending_on_bash_directory_search(self):
        cdpath = {**os.environ, 'CDPATH': str(self.second)}
        for change in ('cd destination', "cd 'destination'", 'cd -- destination',
                       'pushd destination', 'pushd -- "destination"'):
            with self.subTest(change=change), mock.patch.object(os, 'environ', cdpath):
                with self.assertRaisesRegex(ValueError, '^Invalid action target'):
                    self.targets(f'{change} && echo content > created.txt')
                self.assertIsNone(self.targets(f'{change} && git status'))
        with mock.patch.object(os, 'environ', cdpath):
            for change in ('cd ./destination', 'Set-Location destination', f'cd "{self.second}"'):
                with self.subTest(change=change):
                    self.assertEqual(
                        ('write', (str(self.second),), None), self.targets(f'{change}; touch created.txt'),
                    )
            self.assertEqual(
                ('write', (str(self.cwd),), None), self.targets('cd destination > trace.log && git status'),
            )
            with self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.targets('cd destination > trace.log && git status && touch created.txt')
            self.assertEqual(
                ('write', (str(self.first),), None),
                self.targets("cd '../source dir' && touch created.txt", workdir=str(self.second)),
            )
        with mock.patch.object(os, 'environ', {**os.environ, 'CDPATH': ''}):
            self.assertEqual(
                ('write', (str(self.second),), None), self.targets('cd destination && touch created.txt'),
            )

    def test_recursive_deletion_checks_the_parent_and_all_nested_projects(self):
        root = self.second / 'generated'
        first = root / 'one' / 'nested'
        second = first / 'deep' / 'subproject'
        plain = root / 'other'
        for directory in (first, second, plain):
            directory.mkdir(parents=True)
        (first / '.git').mkdir()
        (second / '.git').write_text('gitdir: no-content-read', encoding='utf-8')
        expected = {root, self.second, first, second}
        path = 'destination/generated'
        for arguments in (f'-r {path}', f'-R {path}', f'-fRv -- {path}',
                          f'{path} --recursive', f'--recursive {path}'):
            with self.subTest(arguments=arguments):
                stage, folders, repository = self.targets(f'rm {arguments}')
                self.assertEqual(('write', None), (stage, repository))
                self.assertEqual(expected, set(map(Path, folders)))
        for arguments in (f'-Recurse -LiteralPath {path}', f'-WhatIf -Path: {path} -Recurse',
                          f'-LiteralPath {path} , "source dir" -Recurse'):
            with self.subTest(arguments=arguments):
                _, folders, _ = self.targets(f'Remove-Item {arguments}')
                extras = {self.cwd, self.first} if 'source dir' in arguments else set()
                self.assertEqual(expected | extras, set(map(Path, folders)))

    def test_recursive_deletion_does_not_scan_files_missing_paths_or_unrelated_parents(self):
        (self.second / 'file.txt').write_text('fixture', encoding='utf-8')
        with mock.patch.object(os, 'scandir', side_effect=AssertionError('unexpected tree walk')):
            for command in ('rm -r destination/file.txt', 'rm -r destination/missing',
                            'rm destination', 'rm -- destination -r'):
                with self.subTest(command=command):
                    self.assertIsNotNone(self.targets(command))
        with mock.patch.object(os, 'scandir', side_effect=PermissionError):
            with self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.targets('rm -r destination')
        with self.assertRaisesRegex(ValueError, '^Invalid action target'):
            self.targets('Remove-Item -Recurse')

    def test_recursive_powershell_deletion_aliases_keep_nested_repository_scopes(self):
        repository = self.second / 'nested'
        (repository / '.git').mkdir(parents=True)
        expected = {self.cwd, self.second, repository}
        for verb in ('Remove-Item', 'rd', 'rmdir', 'del', 'erase', 'ri', 'rm'):
            with self.subTest(verb=verb):
                result = self.targets(f'{verb} -WhatIf -Recurse destination')
                self.assertIsNotNone(result)
                self.assertEqual(expected, set(map(Path, result[1])))
        with mock.patch.object(os, 'scandir', side_effect=AssertionError('unexpected tree walk')):
            self.assertEqual(('write', (str(self.second),), None), self.targets('rmdir destination'))

    def test_posix_removal_stops_parsing_options_at_first_path_when_requested(self):
        environments = ({'POSIXLY_CORRECT': '1'}, {'POSIXLY_CORRECT': ''})
        for environment in environments:
            with self.subTest(environment=environment), mock.patch.object(os, 'environ', environment):
                for args, expected in (
                    (['-r', 'folder', '--help'], (['folder', '--help'], True)),
                    (['-r', 'folder', '--version', '--'], (['folder', '--version', '--'], True)),
                    (['folder', '-R'], (['folder', '-R'], False)),
                    (['-r', '--', 'folder', '--help'], (['folder', '--help'], True)),
                ):
                    with self.subTest(args=args):
                        self.assertEqual(expected, self.module._posix_removal(args))
        with mock.patch.object(os, 'environ', {}):
            self.assertEqual(([], False), self.module._posix_removal(['-r', 'folder', '--help']))
            self.assertEqual((['folder'], True), self.module._posix_removal(['folder', '-R']))

    def test_recursive_deletion_checks_bare_repository_without_dot_git(self):
        repository = self.second / 'nested' / 'bare.git'
        (repository / 'objects').mkdir(parents=True)
        (repository / 'refs').mkdir()
        (repository / 'HEAD').write_text('ref: refs/heads/main\n', encoding='utf-8')
        _, folders, _ = self.targets('rm -r destination')
        self.assertIn(str(repository), folders)

    def test_recursive_deletion_does_not_follow_links_or_reparse_points(self):
        for mode, attributes in ((stat.S_IFLNK, 0), (stat.S_IFDIR, stat.FILE_ATTRIBUTE_REPARSE_POINT)):
            with self.subTest(mode=mode, attributes=attributes):
                entry = mock.Mock()
                entry.name = 'uncertain'
                entry.stat.return_value = mock.Mock(st_mode=mode, st_file_attributes=attributes)
                iterator = mock.MagicMock()
                iterator.__enter__.return_value = [entry]
                with mock.patch.object(os, 'scandir', return_value=iterator) as scan:
                    with self.assertRaisesRegex(ValueError, '^Invalid action target'):
                        self.targets('rm -r destination')
                scan.assert_called_once_with(self.second)
                entry.stat.assert_called_once_with(follow_symlinks=False)

    def test_recursive_permissions_check_each_tree_without_scanning_reference(self):
        first = self.first / 'tree'
        second = self.second / 'tree'
        reference = self.cwd / 'reference'
        roots = [path / 'inner' for path in (first, second, reference)]
        for path in roots:
            (path / '.git').mkdir(parents=True)
        expected = {first, second, *roots[:2]}
        operands = f"'{first}' '{second}'"
        for suffix in (
            f'chmod -fRv u+x {operands}',
            f'chgrp --recursive --reference="{reference}" {operands}',
            f'chown -R --from current --reference "{reference}" {operands}',
        ):
            with self.subTest(command=suffix):
                _, folders, _ = self.targets(suffix)
                self.assertEqual(expected, set(map(Path, folders)))
        with mock.patch.object(os, 'scandir', side_effect=AssertionError('unexpected tree walk')):
            self.assertEqual(('write', (str(first), str(second)), None), self.targets(f'chmod u+x {operands}'))

    def test_directory_moves_check_source_and_actual_destination_subtrees(self):
        source = self.first / 'tree'
        other_source = self.first / 'other'
        sink = self.second / 'tree'
        other_sink = self.second / 'other'
        rename_target = self.first / 'new'
        outside = self.second / 'unrelated'
        for path in (source, other_source, sink, other_sink, rename_target, outside):
            (path / 'nested' / '.git').mkdir(parents=True)
        for command, affected in (
            (f"mv '{source}' '{self.second}'", (source, sink)),
            (f"mv -t '{self.second}' '{source}' '{other_source}'", (source, other_source, sink, other_sink)),
            (f"mv --exchange -T '{source}' '{other_sink}'", (source, other_sink)),
            (f"mv -T '{source}' '{sink}'", (source, sink)),
            (f"Move-Item -LiteralPath '{source}' -Destination '{self.second}'", (source, sink)),
            (f"mi -LiteralPath '{source}' -Destination '{self.second}'", (source, sink)),
            (f"Set-Location '{self.second}'; move '{source}'", (source, sink)),
            (f"Rename-Item -LiteralPath '{source}' -NewName new", (source, rename_target)),
            (f"ren '{source}' new", (source, rename_target)),
            (f"rni '{source}' new", (source, rename_target)),
        ):
            with self.subTest(command=command):
                result = self.targets(command)
                self.assertIsNotNone(result)
                folders = set(map(Path, result[1]))
                self.assertTrue({path / 'nested' for path in affected}.issubset(folders))
                self.assertNotIn(outside / 'nested', folders)
        self.assertIn(str(self.second), self.targets(f"mv '{source}' '{self.second}'")[1])

    def test_recursive_copy_checks_the_effective_target_without_scanning_source_or_siblings(self):
        source = self.first / 'tree'
        sink = self.second / 'tree'
        outside = self.second / 'unrelated'
        for path in (source, sink, outside):
            (path / 'nested' / '.git').mkdir(parents=True)
        for command in (
            f"cp -fr '{source}' '{self.second}'",
            f"cp -a -t '{self.second}' '{source}'",
            f"cp -RT '{source}' '{sink}'",
            f"Copy-Item -Recurse -LiteralPath '{source}' -Destination '{self.second}'",
            f"Set-Location '{self.second}'; cpi -Recurse '{source}'",
        ):
            with self.subTest(command=command):
                result = self.targets(command)
                self.assertIsNotNone(result)
                folders = set(map(Path, result[1]))
                self.assertIn(sink / 'nested', folders)
                self.assertNotIn(outside / 'nested', folders)
                self.assertNotIn(source / 'nested', folders)
                self.assertNotIn(source, folders)
        (source / 'tree' / 'nested').mkdir(parents=True)
        with mock.patch.object(os, 'scandir', wraps=os.scandir) as scan:
            _, folders, _ = self.targets(f"cp -R '{source}/.' '{self.second}'")
        self.assertIn(str(sink / 'nested'), folders)
        self.assertNotIn(str(outside / 'nested'), folders)
        self.assertNotIn(str(source / 'nested'), folders)
        self.assertFalse(any(Path(call.args[0]).is_relative_to(source) for call in scan.call_args_list))
        direct = self.cwd / 'direct'
        (direct / 'different' / '.git').mkdir(parents=True)
        self.assertEqual(('write', (str(direct),), None), self.targets(f"cp -a -T '{source}' '{direct}'"))
        _, folders, _ = self.targets(f"mkdir '{source / 'different'}'; cp -a -T '{source}' '{direct}'")
        self.assertIn(str(direct / 'different'), folders)
        lstat = Path.lstat

        def inaccessible(path, *args, **kwargs):
            if path == source / 'nested':
                raise PermissionError
            return lstat(path, *args, **kwargs)

        with mock.patch.object(Path, 'lstat', inaccessible):
            with self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.targets(f"cp -a '{source}' '{self.second}'")
        file = source / 'file'
        file.write_text('fixture', encoding='utf-8')
        with mock.patch.object(os, 'scandir', side_effect=AssertionError('unexpected tree walk')):
            self.assertEqual(('write', (str(self.second),), None), self.targets(f"cp -R '{file}' '{self.second}'"))

    def test_copy_parents_checks_the_preserved_destination_path_for_regular_files(self):
        source = self.first / 'tree'
        source.mkdir()
        (source / 'entry').write_text('fixture', encoding='utf-8')
        target = self.second / self.first.name / 'tree'
        (target / '.git').mkdir(parents=True)
        for command in (
            "cp --parents 'source dir/tree/entry' destination",
            "cp --parents -t destination 'source dir/tree/entry'",
            "cp -R --parents 'source dir/tree/entry' destination",
        ):
            with self.subTest(command=command), mock.patch.object(
                os, 'scandir', side_effect=AssertionError('unexpected tree walk')
            ):
                self.assertEqual(('write', (str(self.second), str(target)), None), self.targets(command))

    @unittest.skipUnless(os.name == 'nt', 'Windows shell behavior')
    def test_windows_cp_mv_reject_ambiguous_positional_arrays_instead_of_losing_paths(self):
        destination = self.cwd / 'target'
        destination.mkdir()
        for verb in ('mv', 'cp'):
            for comma in (',', ', ', ' ,', ' , '):
                paths = f"'source dir/first.txt'{comma}'destination/second.txt'"
                with self.subTest(verb=verb, comma=comma):
                    with self.assertRaisesRegex(ValueError, '^Invalid action target'):
                        self.targets(f"{verb} {paths} target")
                    with self.assertRaisesRegex(ValueError, '^Invalid action target'):
                        self.targets(f"{verb} -- {paths} target")
                    expected = ((str(self.first), str(self.second), str(destination))
                                if verb == 'mv' else (str(destination),))
                    self.assertEqual(
                        ('write', expected, None),
                        self.targets(f"{verb} -LiteralPath {paths} -Destination target"),
                    )
        self.assertEqual(
            ('write', (str(self.first), str(destination)), None),
            self.targets("mv 'source dir/a,b.txt' target"),
        )
        self.assertEqual(
            ('write', (str(destination),), None),
            self.targets("cp 'source dir/a,b.txt' target"),
        )

    @unittest.skipUnless(os.name == 'nt', 'Windows shell behavior')
    def test_windows_single_operand_cp_mv_use_the_effective_current_directory(self):
        source = "'../source dir/a.txt'"
        for verb in ('mv', 'cp'):
            with self.subTest(verb=verb):
                expected = ((str(self.first), str(self.second)) if verb == 'mv' else (str(self.second),))
                self.assertEqual(
                    ('write', expected, None), self.targets(f'{verb} {source}', workdir=str(self.second)),
                )
                self.assertEqual(
                    ('write', expected, None), self.targets(f'Set-Location destination; {verb} {source}'),
                )
                self.assertEqual(
                    ('write', (str(self.first),), None),
                    self.targets(f'{verb}.exe {source}', workdir=str(self.second)),
                )
                self.assertEqual(
                    ('write', (str(self.first),), None),
                    self.targets(f'{verb}.exe -- {source}', workdir=str(self.second)),
                )
                self.assertEqual(
                    ('write', expected, None), self.targets(f'{verb} -- {source}', workdir=str(self.second)),
                )
                self.assertEqual(
                    ('write', expected, None),
                    self.targets(f'Set-Location destination; {verb} -- {source}'),
                )
                with self.assertRaisesRegex(ValueError, '^Invalid action target'):
                    self.targets(f'{verb} "--" {source}', workdir=str(self.second))
        self.assertEqual(('write', (str(self.cwd),), None), self.targets('cp destination/a.txt'))

        lstat = Path.lstat
        target = self.second / 'a.txt'

        def virtual_link(path, *args, **kwargs):
            if path == target:
                return mock.Mock(st_mode=stat.S_IFLNK, st_file_attributes=0)
            return lstat(path, *args, **kwargs)

        with mock.patch.object(Path, 'lstat', virtual_link):
            for arguments in (source, f'-- {source}'):
                with self.subTest(arguments=arguments), self.assertRaisesRegex(ValueError, '^Invalid action target'):
                    self.targets(f'cp {arguments}', workdir=str(self.second))

    def test_nonrecursive_copies_check_effective_destination_entry_for_links(self):
        target = self.second / 'a.txt'
        lstat = Path.lstat
        commands = (
            "cp 'source dir/a.txt' destination",
            "cp -t destination 'source dir/a.txt'",
            "cp -tdestination 'source dir/a.txt'",
            "Copy-Item -LiteralPath 'source dir/a.txt' -Destination destination",
            "Copy-Item 'source dir/a.txt' destination",
            "cpi -Path 'source dir/a.txt' -Destination destination",
            "cpi 'source dir/a.txt' destination",
            "Set-Location destination; Copy-Item '../source dir/a.txt'",
        )
        for mode, attributes in ((stat.S_IFLNK, 0), (stat.S_IFDIR, stat.FILE_ATTRIBUTE_REPARSE_POINT)):
            def virtual_link(path, *args, **kwargs):
                if path == target:
                    return mock.Mock(st_mode=mode, st_file_attributes=attributes)
                return lstat(path, *args, **kwargs)

            with mock.patch.object(Path, 'lstat', virtual_link):
                for command in commands:
                    with self.subTest(command=command, mode=mode), self.assertRaisesRegex(
                        ValueError, '^Invalid action target'
                    ):
                        self.targets(command)
        with mock.patch.object(os, 'scandir', side_effect=AssertionError('unexpected tree walk')):
            for command in commands:
                with self.subTest(command=command):
                    self.assertEqual(('write', (str(self.second),), None), self.targets(command))

    def test_new_item_combines_each_path_with_name_and_uses_effective_default(self):
        extra = self.cwd / 'fourth, folder'
        extra.mkdir()
        for command, workdir, expected in (
            ("New-Item -Path .. -Name 'destination/entry.txt' -ItemType File", self.first, (self.second,)),
            ("ni .. -Name 'destination/entry, spaced.txt' -ItemType File", self.first, (self.second,)),
            ("New-Item -Path: .. -Name: 'destination/entry.txt'", self.first, (self.second,)),
            ("New-Item -Path 'source dir' -Name '../destination/entry.txt'", self.cwd, (self.second,)),
            ("New-Item -Name 'destination/entry.txt' -Value 'content'", self.cwd, (self.second,)),
            ("Set-Location 'source dir'; ni -Name '../destination/entry.txt'", self.cwd, (self.second,)),
            ("New-Item -Path: 'source dir', destination -Name 'entry, text.txt'",
             self.cwd, (self.first, self.second)),
            ("New-Item -Path 'source dir' , 'fourth, folder' -Name 'entry.txt'",
             self.cwd, (self.first, extra)),
            ("ni 'source dir','destination' -Name 'entry.txt'", self.cwd, (self.first, self.second)),
            ("New-Item -Path 'source dir/item', 'destination/item'", self.cwd, (self.first, self.second)),
        ):
            with self.subTest(command=command):
                self.assertEqual(
                    ('write', tuple(map(str, expected)), None), self.targets(command, workdir=str(workdir)),
                )
        additions = {}
        self.module.action_targets(
            str(self.first), 'Bash',
            {'command': "New-Item -Path .. -Name 'destination/entry.txt' -Value 'payload, text'"},
            additions=additions,
        )
        self.assertEqual({self.second}, set(additions))
        observed, lines = additions[self.second][0]
        self.assertEqual(self.second / 'entry.txt', observed)
        self.assertIn('payload, text', lines[0])

    def test_new_item_rejects_ambiguous_names_and_path_combinations(self):
        for command in (
            "New-Item -Path . -Name 'destination:entry.txt'",
            "New-Item -Path . -Name '/destination/entry.txt'",
            "New-Item -Path . -Name 'D:/destination/entry.txt'",
            "New-Item -Path . -Name '$unknown'/entry.txt",
            "New-Item -Path . -Name ''",
            "New-Item -Path . -Name first,second",
            "New-Item -Path . -Name destination/*.txt",
            "New-Item -Path . -Name 'O''Brien/entry.txt'",
            "New-Item -Path 'O''Brien' -Name entry.txt",
            "New-Item -Path . -Name O'B''rien'/entry.txt",
            "New-Item -Path 'source dir', O'B''rien'/other -Name entry.txt",
            "New-Item -Path . -LiteralPath destination -Name entry",
            "New-Item -Path . , -Name entry",
        ):
            with self.subTest(command=command), self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.targets(command)

    def test_powershell_pattern_paths_are_ambiguous_even_with_shell_quotes(self):
        for command in (
            "New-Item -WhatIf -Path '[d]estination' -Name entry.txt -ItemType File",
            "New-Item 'source dir', '[d]estination' -Name entry.txt",
            "Set-Content -Path: 'source dir/item', 'destination/a[bc].txt' -Value example",
            "Add-Content 'destination/a[bc].txt' example",
            "Clear-Content -Path 'destination/a[bc].txt'",
            "Remove-Item -Path 'destination/a[bc].txt'",
            "Copy-Item -Path 'source dir/file[1].txt' -Destination destination",
            "Set-Content -LiteralPath 'source dir/item', O'B''rien'/item -Value example",
        ):
            with self.subTest(command=command), self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.targets(command)
        literal = self.cwd / 'destination[1]'
        literal.mkdir()
        for command in (
            "Set-Content -LiteralPath 'destination[1]/entry.txt' -Value 'text[2]'",
            "Add-Content -LiteralPath: 'destination[1]/entry.txt' example",
            "Clear-Content -LiteralPath 'destination[1]/entry.txt'",
            "Remove-Item -LiteralPath 'destination[1]/entry.txt'",
        ):
            with self.subTest(command=command):
                self.assertEqual(('write', (str(literal),), None), self.targets(command))
        double_apostrophe = self.cwd / "O''Brien"
        double_apostrophe.mkdir()
        self.assertEqual(
            ('write', (str(double_apostrophe),), None),
            self.targets('New-Item -Path . -Name "O\'\'Brien/entry.txt"'),
        )

    def test_supported_powershell_path_arrays_keep_all_literals_around_commas(self):
        for verb in ('Set-Content', 'Add-Content', 'Clear-Content', 'Remove-Item', 'sc', 'ac'):
            for separator in (',', ' ,', ', ', ' , '):
                command = f"{verb} -LiteralPath: 'source dir/a,b.txt'{separator}destination/item"
                if verb in {'Set-Content', 'Add-Content', 'sc', 'ac'}:
                    command += " -Value 'example, text'"
                with self.subTest(command=command):
                    self.assertEqual(('write', (str(self.first), str(self.second)), None), self.targets(command))
        self.assertEqual(
            ('write', (str(self.first), str(self.second)), None),
            self.targets("Set-Content 'source dir/a,b.txt' , destination/item value"),
        )
        self.assertEqual(
            ('write', (str(self.first), str(self.second)), None),
            self.targets("Set-Content -Path: 'source dir/item', destination/item -Value 'other/path', '-Destination'"),
        )

    def test_powershell_transfer_routes_all_sources_and_only_one_destination(self):
        destination = self.cwd / 'target'
        destination.mkdir()
        source = "'source dir/a,b.txt'"
        other = 'destination/second.txt'
        for separator in (',', ', ', ' ,', ' , ', ' ,  '):
            paths = f'{source}{separator}{other}'
            for arguments in (
                f'-LiteralPath {paths} -Destination target',
                f'-Path:{paths} -Dest:target',
                f'-Path: {paths} -Destination: target',
                f'-LiteralPath: {paths} -Dest: target',
                f'{paths} target',
                f'-Destination target {paths}',
                f'-Path {paths} target',
            ):
                with self.subTest(arguments=arguments):
                    self.assertEqual(
                        ('write', (str(self.first), str(self.second), str(destination)), None),
                        self.targets(f'Move-Item {arguments}'),
                    )
                    self.assertEqual(
                        ('write', (str(destination),), None),
                        self.targets(f'Copy-Item {arguments}'),
                    )

    def test_powershell_transfer_without_destination_uses_effective_current_directory(self):
        with_workdir = "Move-Item -LiteralPath '../source dir/item', second.txt"
        self.assertEqual(
            ('write', (str(self.first), str(self.second)), None),
            self.targets(with_workdir, workdir=str(self.second)),
        )
        self.assertEqual(
            ('write', (str(self.first), str(self.second)), None),
            self.targets("Set-Location destination; Move-Item '../source dir/item' , second.txt"),
        )
        self.assertEqual(
            ('write', (str(self.second),), None),
            self.targets("Set-Location destination; Copy-Item -Path '../source dir/item'"),
        )
        self.assertEqual(
            ('write', (str(self.second),), None),
            self.targets("Copy-Item '../source dir/item'", workdir=str(self.second)),
        )
        self.assertEqual(
            ('write', (str(self.first), str(self.second)), None),
            self.targets("Move-Item '../source dir/item'", workdir=str(self.second)),
        )

    @unittest.skipUnless(os.name == 'nt', 'Windows shell behavior')
    def test_powershell_transfer_keeps_destination_after_windows_trailing_backslash(self):
        destination = self.cwd / 'target'
        destination.mkdir()
        self.assertEqual(
            ('write', (str(destination),), None), self.targets(r'Copy-Item destination\ target'),
        )
        self.assertEqual(
            ('write', (str(self.second), str(self.cwd), str(destination)), None),
            self.targets(r'Move-Item -Path:destination\ target'),
        )

    def test_powershell_transfer_rejects_ambiguous_destinations_and_empty_operands(self):
        for cmd in (
            'Move-Item -Path source -LiteralPath other -Destination destination',
            'Move-Item source destination extra',
            'Move-Item -Destination destination -Dest other source',
            'Move-Item -Path source -Destination destination extra',
            "Move-Item source -Destination ''",
            'Move-Item source -Destination:',
            'Move-Item source -Destination: -Force',
            "Move-Item source -Destination: ''",
            'Move-Item -Path: -Destination destination',
            'Move-Item -Path: source -Destination: destination -Dest: other',
            "Move-Item -LiteralPath '' destination",
            'Move-Item -Path source, -Destination destination',
            'Move-Item source,,other destination',
            'Copy-Item source -Destination destination,other',
            'Copy-Item -Destination destination',
        ):
            with self.subTest(command=cmd), self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.targets(cmd)
        self.assertEqual(
            ('write', (str(self.first),), None),
            self.targets("Rename-Item -LiteralPath 'source dir/a,b.txt' -NewName new.txt"),
        )

    def test_posix_target_directory_is_parsed_with_other_options(self):
        self.assertEqual(
            ('write', (str(self.second),), None),
            self.targets('cp -t../destination source.txt', workdir=str(self.first)),
        )
        for verb in ('cp', 'mv', 'ln', 'install'):
            for option in ('-t destination', '-tdestination', '-vtdestination',
                           '--target-directory=destination', '--target-directory destination',
                           '"-tdestination"', '-t"destination"'):
                with self.subTest(verb=verb, option=option):
                    directories = (str(self.first), str(self.second)) if verb == 'mv' else (str(self.second),)
                    self.assertEqual(
                        ('write', directories, None),
                        self.targets(f"{verb} {option} -- 'source dir/item'"),
                    )

    def test_posix_target_flags_do_not_match_data_or_uppercase_t(self):
        for command in (
            "cp -T 'source dir/item' destination/item",
            "cp -S -t 'source dir/item' destination/item",
            "cp -Stsome-suffix 'source dir/item' destination/item",
            "cp --suffix -t 'source dir/item' destination/item",
            "install --owner -t 'source dir/item' destination/item",
            "cp -- -t 'source dir/item' destination/item",
        ):
            with self.subTest(command=command):
                self.assertEqual(('write', (str(self.second),), None), self.targets(command))
        for command in ('cp -t', 'cp --target-directory= source', 'cp -T -tdestination source',
                        'cp --target=destination source', 'cp -tdestination -tother source'):
            with self.subTest(command=command), self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.targets(command)

    def test_posix_target_directory_requires_literal_paths(self):
        for option in ("-t'../'$destination", "'-t'\"../$destination\"",
                       '-t "$destination"', '--target-directory="$destination"'):
            with self.subTest(option=option), self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.targets(f'cp {option} probe.txt', workdir=str(self.first))
        for option in ("-t'../'destination", "'-t'\"../destination\"",
                       "-t '../destination'", "--target-directory='../destination'"):
            with self.subTest(option=option):
                self.assertEqual(
                    ('write', (str(self.second),), None),
                    self.targets(f'cp {option} probe.txt', workdir=str(self.first)),
                )
        literal = self.second / '$literal'
        literal.mkdir()
        self.assertEqual(
            ('write', (str(literal),), None),
            self.targets("cp -t'../destination/$literal' probe.txt", workdir=str(self.first)),
        )

    def test_posix_install_directory_mode_targets_all_operands(self):
        for flag in ('-d', '-vd', '--directory'):
            with self.subTest(flag=flag):
                self.assertEqual(
                    ('write', (str(self.second), str(self.first)), None),
                    self.targets(f'install {flag} ../destination/one two', workdir=str(self.first)),
                )
        for command in ('install -d -t../destination one', 'install -dT one two',
                        'install --directory --no-target-directory one two'):
            with self.subTest(command=command), self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.targets(command, workdir=str(self.first))

    def test_posix_single_link_operand_defaults_to_working_directory(self):
        for command in ('ln ../destination/item', 'ln -s ../destination/item'):
            with self.subTest(command=command):
                self.assertEqual(
                    ('write', (str(self.first),), None), self.targets(command, workdir=str(self.first)),
                )
        self.assertEqual(
            ('write', (str(self.second),), None),
            self.targets('ln -t../destination item', workdir=str(self.first)),
        )

    def test_tool_workdir_git_change_dir_and_initial_change_dir(self):
        self.assertEqual(('commit', (str(self.first),), None),
                         self.targets('git commit -m "sample; git push"', workdir=str(self.first)))
        self.assertEqual(('push', (str(self.second),), None),
                         self.targets('git -C destination push origin topic'))
        self.assertEqual(('write+merge', (str(self.first),), None),
                         self.targets("Set-Location -LiteralPath 'source dir'; git add -A; git merge topic"))

    def test_quoted_git_options_preserve_working_directory_and_write_checks(self):
        for command in (
            "git '-C' destination add entry.txt",
            'git "-c" core.autocrlf=false "-C" destination add entry.txt',
        ):
            with self.subTest(command=command):
                self.assertEqual(('write', (str(self.second),), None), self.targets(command))
        for command in (
            'git "-C" "$other" add entry.txt',
            'git "--git-dir" destination add entry.txt',
            'git "--work-tree=destination" add entry.txt',
            "git '--namespace' protected add entry.txt",
            "git '--namespace=protected' add entry.txt",
        ):
            with self.subTest(command=command), self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.targets(command)
        self.assertIsNone(self.targets('git "-C" destination status'))
        self.assertIsNone(self.targets('git "--git-dir" destination status'))

    def test_quoted_git_push_options_do_not_change_target_resolution(self):
        resolve = mock.Mock(return_value='owner/project')
        for command, remote in (
            ('git "-C" destination push "-q" origin topic', 'origin'),
            ('git "-C" destination push "--receive-pack" git-receive-pack origin topic', 'origin'),
            ('git "-C" destination push "-vo" option origin topic', 'origin'),
            ('git "-C" destination push "--repo=upstream"', 'upstream'),
            ('git "-C" destination push "--" origin topic', 'origin'),
        ):
            with self.subTest(command=command):
                self.assertEqual(
                    ('push', (str(self.second),), 'owner/project'),
                    self.module.action_targets(str(self.cwd), 'Bash', {'command': command}, resolve_push=resolve),
                )
                resolve.assert_called_with(str(self.second), remote)
        for command in (
            'git "-c" remote.origin.url=other push',
            'git "--config-env" remote.origin.url=OVERRIDE push',
            'git "--config-env=remote.origin.url=OVERRIDE" push',
            "git push '--repo='\"$destination\"",
        ):
            with self.subTest(command=command), self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.module.action_targets(str(self.cwd), 'Bash', {'command': command}, resolve_push=resolve)

    def test_permission_writes_with_reference_check_every_operand(self):
        for verb in ('chmod', 'chgrp', 'chown'):
            for options, arguments in (
                ('--reference=ref', 'destination/entry.txt'),
                ('"--reference" ref -Rv', "destination/entry.txt 'source dir/other'"),
                ("'--reference=ref' --", "destination/entry.txt 'source dir/other'"),
                ('-R', 'destination/entry.txt --reference ref'),
            ):
                with self.subTest(verb=verb, options=options, arguments=arguments):
                    directories = (str(self.second), str(self.first)) if 'other' in arguments else (str(self.second),)
                    self.assertEqual(('write', directories, None), self.targets(f'{verb} {options} {arguments}'))

    def test_permission_writes_distinguish_mode_owner_flags_and_targets(self):
        for command in (
            'chmod -x destination/entry.txt',
            'chmod -R -x destination/entry.txt',
            'chmod "-x" destination/entry.txt',
            'chmod -- -x destination/entry.txt',
            'chmod -R u+x destination/entry.txt',
            'chgrp -hR staff destination/entry.txt',
            'chown --from old:group owner:group destination/entry.txt',
            'chown --reference ref --from=old:group destination/entry.txt',
            'chown --from --reference owner:group destination/entry.txt',
        ):
            with self.subTest(command=command):
                self.assertEqual(('write', (str(self.second),), None), self.targets(command))
        for command in ('chmod --ref=ref destination/entry.txt', 'chmod -Q 644 destination/entry.txt',
                        'chown --fromage=old owner destination/entry.txt',
                        'chgrp --reference', 'chown --unknown owner destination/entry.txt'):
            with self.subTest(command=command), self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.targets(command)

    def test_read_only_and_quoted_examples_do_not_classify_as_writes(self):
        for command in (
            "git status; git diff; git show HEAD; git log", 'gh pr view --repo owner/project',
            """echo "Set-Content item; git commit; git push > item"; rg "gh pr merge" """,
            """Write-Output 'rm other; mv x y' | Select-String 'git push'""",
            'git status # git push > item',
        ):
            with self.subTest(command=command):
                self.assertIsNone(self.targets(command))

    def test_remote_targets_require_explicit_repository(self):
        self.assertEqual(('merge', (str(self.cwd),), 'owner/project'),
                         self.targets('gh pr merge 3 --repo owner/project'))
        for tool, data, stage in (
            ('mcp__codex_apps__github_merge_pull_request', {'repository_full_name': 'owner/project'}, 'merge'),
            ('mcp__github__create_pull_request', {'owner': 'owner', 'repo': 'project'}, 'publish'),
            ('mcp__github__push_files', {'owner': 'owner', 'repo': 'project'}, 'push'),
        ):
            with self.subTest(tool=tool):
                self.assertEqual(
                    (stage, (str(self.cwd),), 'owner/project'),
                    self.module.action_targets(str(self.cwd), tool, data),
                )

    def test_native_repository_creation_uses_cwd_without_an_existing_repository(self):
        tool = 'mcp__github__create_repository'
        for data in (
            {'name': 'personal-project'},
            {'name': 'new-project', 'organization': 'team', 'private': True, 'autoInit': True},
            {'name': '.github', 'description': 'Project settings'},
        ):
            with self.subTest(data=data):
                self.assertEqual(
                    ('publish', (str(self.cwd),), None),
                    self.module.action_targets(str(self.cwd), tool, data),
                )
        for data in (
            {}, {'name': ''}, {'name': '..'}, {'name': 'team/project'}, {'name': 7},
            {'name': 'project', 'organization': ''}, {'name': 'project', 'organization': 'team/other'},
            {'name': 'project', 'organization': None}, {'name': 'project', 'private': 'true'},
            {'name': 'project', 'autoInit': 1}, {'name': 'project', 'description': False},
            {'name': 'project', 'organization': 'team', 'owner': 'other', 'repo': 'existing'},
            {'owner': 'team', 'repo': 'existing'},
        ):
            with self.subTest(data=data), self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.module.action_targets(str(self.cwd), tool, data)

    def test_merge_stages_are_distinct_for_local_and_github_writes(self):
        local = 'git merge topic'
        remote = 'gh pr merge -R team/target 1'
        for command in (f'{local}; {remote}', f'{remote}; {local}'):
            with self.subTest(command=command):
                self.assertEqual(('merge+merge', (str(self.cwd),), 'team/target'),
                                 self.targets(command))
        for command, repository in (
            (f'{local}; git merge another-topic', None),
            (f'{remote}; gh pr merge -R team/target 2', 'team/target'),
        ):
            with self.subTest(command=command):
                self.assertEqual(('merge', (str(self.cwd),), repository), self.targets(command))

    def test_explicit_repository_is_never_taken_from_flag_values(self):
        for command in (
            "gh pr create --title 'owner/project'",
            'gh pr create --title "--repo" owner/project',
            'gh pr create --body "--help"',
            'gh pr create -dt "--repo" owner/project',
            'gh pr create -t--help',
            'gh pr create --attach "--repo" owner/project',
            'gh pr new --attach "--help"',
            'gh pr merge --body "https://github.com/owner/project/pull/3"',
            'gh pr merge -t "https://github.com/owner/project/pull/3"',
            'gh pr merge --subject "https://github.com/owner/project/pull/3"',
        ):
            with self.subTest(command=command), self.assertRaises(self.module.RepositoryRequired):
                self.targets(command)
        self.assertEqual(('push', (str(self.cwd),), 'owner/project'),
                         self.targets('git push https://github.com/owner/project.git topic'))

    def test_gh_pr_writes_accept_explicit_repositories_in_supported_positions(self):
        for command, stage in (
            ('gh -R owner/project pr merge 3', 'merge'),
            ('gh --repo=owner/project pr create', 'publish'),
            ('gh pr --repo owner/project merge 3', 'merge'),
            ('gh pr -R=owner/project create', 'publish'),
            ('gh pr create --repo="owner/project" --title "--repo"', 'publish'),
            ('gh pr create -Rowner/project', 'publish'),
            ('gh pr new -R owner/project --attach "--help"', 'publish'),
            ('gh pr merge https://github.com/owner/project/pull/3', 'merge'),
            ('gh pr merge -- https://github.com/owner/project/pull/3/', 'merge'),
            ('gh pr merge --repo Owner/Project https://github.com/owner/project/pull/3', 'merge'),
        ):
            with self.subTest(command=command):
                targets = self.targets(command)
                self.assertIsNotNone(targets)
                action, directories, repository = targets
                self.assertEqual((stage, (str(self.cwd),)), (action, directories))
                self.assertIsNotNone(repository)
                self.assertEqual('owner/project', repository.casefold())

    def test_gh_pr_writes_reject_missing_or_invalid_explicit_repositories(self):
        for command in (
            'gh pr create',
            'gh pr new',
            'gh pr merge 3',
            'gh pr create --repo=',
            'gh pr create --repo owner',
            'gh pr create https://github.com/owner/project/pull/3',
            'gh pr merge https://other.invalid/owner/project/pull/3',
            'gh pr merge https://github.com/owner/project/issues/3',
            'gh pr merge https://github.com/owner/project/pull/0',
            'gh pr merge -- --repo owner/project',
            'gh pr merge 3 https://github.com/owner/project/pull/3',
            'gh pr create --help=false',
            'gh pr create --help --help=false',
            'gh pr merge -R owner/project 3 && gh pr create',
            'gh pr create && gh pr merge -R owner/project 3',
        ):
            with self.subTest(command=command), self.assertRaises(self.module.RepositoryRequired):
                self.targets(command)

    def test_gh_pr_writes_reject_conflicting_explicit_repositories(self):
        for command in (
            'gh --repo owner/one pr create -R owner/two',
            'gh pr merge -R owner/one https://github.com/owner/two/pull/3',
            'gh pr create -R owner/one && gh pr merge -R owner/two 3',
        ):
            with self.subTest(command=command), self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.targets(command)

    def test_gh_pr_help_and_read_commands_do_not_classify_as_writes(self):
        for command in (
            'gh pr create --help', 'gh pr merge -h', 'gh pr --repo owner/project merge --help',
            'gh pr merge --help=true', 'gh pr create -dh', 'gh pr new --help',
            'gh -R owner/project pr list', 'gh pr --repo owner/project view 3',
        ):
            with self.subTest(command=command):
                self.assertIsNone(self.targets(command))

    def test_all_relative_path_roles_follow_actual_shell_directory(self):
        self.assertEqual(('write', (str(self.first), str(self.second)), None),
                         self.targets("cd 'source dir' && mv item ../destination/new"))
        self.assertEqual(('write', (str(self.first), str(self.second)), None),
                         self.targets("Set-Content -LiteralPath 'source dir/item',destination/new -Value test"))

    def test_redirected_directory_change_uses_old_then_new_directory(self):
        additions = {}
        self.assertEqual(
            ('write', (str(self.first), str(self.second)), None),
            self.module.action_targets(str(self.first), 'Bash',
                                       {'command': 'cd ../destination > trace.log && touch created.txt'},
                                       additions=additions),
        )
        self.assertEqual(
            {self.first: [self.first / 'trace.log'], self.second: [self.second / 'created.txt']},
            {directory: [path for path, _ in entries] for directory, entries in additions.items()},
        )
        for command in (
            'cd ../destination extra > trace.log && touch created.txt',
            'cd ../destination > trace.log | touch created.txt',
            'git status || cd ../destination > trace.log',
        ):
            with self.subTest(command=command), self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.module.action_targets(str(self.first), 'Bash', {'command': command})

    def test_write_after_conditional_directory_change_requires_determinate_directory(self):
        cd = 'git diff --quiet && cd ../destination > trace.log'
        for prefix in (cd, f'{cd} && git status && git diff'):
            for separator in ('; ', '\n'):
                with self.subTest(prefix=prefix, separator=separator):
                    with self.assertRaisesRegex(ValueError, '^Invalid action target'):
                        self.module.action_targets(
                            str(self.first), 'Bash', {'command': f'{prefix}{separator}touch created.txt'},
                        )
            with self.subTest(prefix=prefix):
                self.assertEqual(
                    ('write', (str(self.first), str(self.second)), None),
                    self.module.action_targets(
                        str(self.first), 'Bash', {'command': f'{prefix} && touch created.txt'},
                    ),
                )
        self.assertIsNone(self.module.action_targets(
            '', 'Bash', {'command': 'git diff --quiet && cd ../destination; git status'},
        ))

    def test_gh_create_tracks_source_of_possible_push_without_changing_targets(self):
        for command, expected_sources in (
            ('gh pr create -R team/target', {str(self.second)}),
            ('gh pr new -R team/target --body --head', {str(self.second)}),
            ('gh pr create -R team/target --title "-H"', {str(self.second)}),
            ('gh pr create -R team/target --head=', {str(self.second)}),
            ('gh pr create -R team/target --head --title', {str(self.second)}),
            ('gh pr create -R team/target --head feature --head=', {str(self.second)}),
            ('gh pr create -R team/target --head="$branch"', {str(self.second)}),
            ('gh pr create -R team/target --head my-org:topic/branch', set()),
            ('gh pr new -R team/target -Htopic', set()),
            ('gh pr create -R team/target -dH topic', set()),
            ('gh pr create -R team/target --head=topic', set()),
            ('gh pr create -R team/target --help', set()),
            ('gh pr view -R team/target', set()),
            ('gh pr merge -R team/target 1', set()),
        ):
            with self.subTest(command=command):
                command = f'cd ../destination > trace.log && {command}'
                current = self.module.action_targets(str(self.first), 'Bash', {'command': command})
                push_sources = set()
                actual = self.module.action_targets(
                    str(self.first), 'Bash', {'command': command}, push_sources=push_sources,
                )
                self.assertEqual(current, actual)
                self.assertEqual(expected_sources, push_sources)

    def test_pure_gh_reads_leave_possible_push_sources_empty(self):
        for command in ('gh pr list', 'gh pr create --help', 'gh pr new --help'):
            with self.subTest(command=command):
                push_sources = set()
                self.assertIsNone(self.module.action_targets(
                    '', 'Bash', {'command': command}, push_sources=push_sources,
                ))
                self.assertFalse(push_sources)

    def test_shell_reads_ignore_unusable_cwd(self):
        for cwd in (None, '', 'not absolute', r'\\private.invalid\share'):
            with self.subTest(cwd=cwd):
                self.assertIsNone(self.module.action_targets(cwd, 'Bash', {'command': 'git status'}))
                with self.assertRaisesRegex(ValueError, '^Invalid action target'):
                    self.module.action_targets(cwd, 'Bash', {'command': 'git commit'})

    @unittest.skipUnless(os.name == 'nt', 'Windows extended path syntax')
    def test_windows_extended_local_drive_is_normalized_only_when_unambiguous(self):
        extended = '\\\\?\\' + str(self.cwd)
        self.assertEqual(
            ('write', (str(self.first),), None),
            self.module.action_targets(extended, 'Bash', {'command': "touch 'source dir/item'"}),
        )
        self.assertEqual(
            ('commit', (str(self.cwd),), None),
            self.targets('git commit', workdir=extended),
        )
        for path in (extended + r'\.\destination', extended + r'\..\destination',
                     extended + '/destination', r'\\?\UNC\private.invalid\share',
                     r'\\?\GLOBALROOT\Device\HarddiskVolume1', r'\\.\PhysicalDrive0'):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.targets('git commit', workdir=path)

    def test_patch_update_accepts_empty_context_line(self):
        command = (
            '*** Begin Patch\n*** Update File: source dir/item\n'
            '@@\n-before\n+after\n\n another context line\n*** End Patch\n'
        )
        self.assertEqual(
            ('write', (str(self.first),), None),
            self.module.action_targets(str(self.cwd), 'apply_patch', {'command': command}),
        )

    def test_squash_merge_preserves_explicit_repository(self):
        self.assertEqual(('merge', (str(self.cwd),), 'owner/project'),
                         self.targets('gh pr merge -s --repo owner/project 3'))

    def test_connector_mutations_use_the_repository_field_from_their_schema(self):
        for name, repo_field in (
            ('add_issue_labels', 'repository_full_name'),
            ('label_pr', 'repository_full_name'),
            ('request_pull_request_reviewers', 'repository_full_name'),
            ('add_reaction_to_pr', 'repo_full_name'),
            ('rerun_workflow_job', 'repo_full_name'),
        ):
            tool = 'mcp__codex_apps__github_' + name
            with self.subTest(tool=tool):
                targets = self.module.action_targets(str(self.cwd), tool, {repo_field: 'owner/project'})
                self.assertEqual(((str(self.cwd),), 'owner/project'), targets[1:])
                with self.assertRaisesRegex(ValueError, '^Invalid action target'):
                    self.module.action_targets(str(self.cwd), tool, {})

    def test_connector_node_id_only_operations_need_explicit_binding(self):
        for name, id_field in (
            ('resolve_review_thread', 'thread_id'),
            ('unresolve_review_thread', 'thread_id'),
            ('dismiss_pull_request_review', 'review_id'),
        ):
            tool = 'mcp__codex_apps__github_' + name
            with self.subTest(tool=tool):
                self.assertEqual(
                    ('write', (str(self.cwd),), '?'),
                    self.module.action_targets(str(self.cwd), tool, {id_field: 'opaque-id'}),
                )
                with self.assertRaisesRegex(ValueError, '^Invalid action target'):
                    self.module.action_targets(str(self.cwd), tool, {id_field: ''})

    def test_push_resolver_uses_actual_directory_and_remote_after_option_values(self):
        resolve = mock.Mock(return_value='owner/project')
        for command, remote in (
            ('git -C destination push --receive-pack special -o option upstream main', 'upstream'),
            ('git -C destination push --repo=origin', 'origin'),
            ('git -C destination push --repo=origin upstream main', 'upstream'),
            ('git -C destination push --force-with-lease', None),
        ):
            with self.subTest(command=command):
                self.assertEqual(
                    ('push', (str(self.second),), 'owner/project'),
                    self.module.action_targets(str(self.cwd), 'Bash', {'command': command}, resolve_push=resolve),
                )
                resolve.assert_called_with(str(self.second), remote)
        self.assertEqual(4, resolve.call_count)

    def test_push_explicit_urls_and_config_override_never_use_named_resolver(self):
        resolve = mock.Mock(return_value='owner/other')
        for url, repository in (
            ('ssh://git@github.com/owner/project.git', 'owner/project'),
            ('https://other.invalid/owner/project', None),
        ):
            with self.subTest(url=url):
                self.assertEqual(
                    ('push', (str(self.cwd),), repository),
                    self.module.action_targets(str(self.cwd), 'Bash', {'command': 'git push ' + url},
                                               resolve_push=resolve),
                )
        with self.assertRaisesRegex(ValueError, '^Invalid action target'):
            self.module.action_targets(str(self.cwd), 'Bash', {'command': 'git -c remote.origin.url=other push'},
                                       resolve_push=resolve)
        resolve.assert_not_called()

    def test_github_push_addresses_allow_standard_ports_only(self):
        for address, expected in (
            ('https://github.com:443/team/project.git', 'team/project'),
            ('ssh://git@github.com:22/team/project.git', 'team/project'),
            ('https://github.com:444/team/project.git', None),
            ('ssh://git@github.com:2222/team/project.git', None),
            ('https://github.com.evil:443/team/project.git', None),
            ('ssh://git@other.invalid:22/team/project.git', None),
        ):
            with self.subTest(address=address):
                self.assertEqual(expected, self.module._github_url(address))

    def test_git_push_recursion_options_follow_last_flag_and_operand_boundaries(self):
        for flags in ('--recurse-submodules=on-demand', '--recurse-submodules only',
                      '--no-recurse-submodules --recurse-submodules on-demand',
                      '--recurse-submodules=no --recurse-submodules=only',
                      '--recurse-submodule=on-demand', '--recurse-submodules'):
            with self.subTest(flags=flags), self.assertRaises(ValueError):
                self.targets(f'git push {flags}')
        for flags in ('--recurse-submodules=no', '--recurse-submodules check',
                      '--recurse-submodules=only --no-recurse-submodules'):
            with self.subTest(flags=flags):
                check = mock.Mock()
                self.assertEqual(
                    ('push', (str(self.second),), None),
                    self.module.action_targets(str(self.cwd), 'Bash',
                        {'command': f'git -C destination push {flags} origin'}, check_push=check),
                )
                check.assert_not_called()
        for suffix in ('origin', '-- origin --recurse-submodules=only',
                       '-o --recurse-submodules=only origin'):
            with self.subTest(suffix=suffix):
                check = mock.Mock()
                self.module.action_targets(
                    str(self.cwd), 'Bash', {'command': f'git -C destination push {suffix}'}, check_push=check,
                )
                check.assert_called_once_with(str(self.second))

    def test_push_literal_destinations_use_the_url_resolver_when_supplied(self):
        named = mock.Mock(return_value='owner/named')
        resolve = mock.Mock(return_value='owner/actual')
        for remote in (
            'https://github.com/team/stage.git', 'ssh://git@github.com/team/stage.git',
            'git@github.com:team/stage.git', 'other.invalid:stage.git',
            'https://other.invalid/team/stage.git', '../destination',
        ):
            with self.subTest(remote=remote):
                self.assertEqual(
                    ('push', (str(self.second),), 'owner/actual'),
                    self.module.action_targets(
                        str(self.cwd), 'Bash', {'command': f'git -C destination push {remote} HEAD'},
                        resolve_push=named, resolve_push_url=resolve,
                    ),
                )
                resolve.assert_called_with(str(self.second), remote)
        named.assert_not_called()
        for remote, name in (('', None), ('team/origin', 'team/origin')):
            with self.subTest(remote=remote):
                self.assertEqual(
                    ('push', (str(self.second),), 'owner/named'),
                    self.module.action_targets(
                        str(self.cwd), 'Bash', {'command': f'git -C destination push {remote}'},
                        resolve_push=named, resolve_push_url=resolve,
                    ),
                )
                named.assert_called_with(str(self.second), name)
        self.assertEqual(6, resolve.call_count)
        command = {'command': 'git push https://github.com/team/stage.git HEAD'}
        resolve.return_value = None
        self.assertEqual(('push', (str(self.cwd),), None),
                         self.module.action_targets(str(self.cwd), 'Bash', command, resolve_push_url=resolve))
        resolve.side_effect = ValueError('Invalid action target')
        with self.assertRaisesRegex(ValueError, '^Invalid action target'):
            self.module.action_targets(str(self.cwd), 'Bash', command, resolve_push_url=resolve)
        resolve.reset_mock()
        for remote in ('https://github.com/team/stage.git', 'origin'):
            command = {'command': f'git -c remote.origin.url=other push {remote} HEAD'}
            with self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.module.action_targets(str(self.cwd), 'Bash', command, resolve_push_url=resolve)
        resolve.assert_not_called()

    def test_other_mcp_tools_are_ignored(self):
        for name in ('mcp__codex_apps__github_get_pull_request', 'mcp__feedback__write_feedback',
                     'mcp__other__merge_pull_request'):
            self.assertIsNone(self.module.action_targets(str(self.cwd), name, {}))

    def test_unsafe_targets_are_rejected_without_disclosing_arguments(self):
        for command in ("touch '//private.invalid/share/key'", 'Set-Content -LiteralPath $key -Value test',
                        "echo test > ", "git -C missing commit", "git -C 'unterminated commit"):
            with self.subTest(command=command), self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.targets(command)

    def test_recognized_malformed_patch_fails(self):
        for command in ('*** Begin Patch\n*** Move to: stray\n*** End Patch',
                        '*** Begin Patch\n*** Add File: item\nmissing content prefix\n*** End Patch'):
            with self.subTest(command=command), self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.module.action_targets(str(self.cwd), 'apply_patch', {'command': command})

    def test_network_path_is_rejected_before_path_metadata_access(self):
        with mock.patch.object(Path, 'lstat', side_effect=AssertionError('unexpected path metadata access')):
            with self.assertRaisesRegex(ValueError, '^Invalid action target'):
                self.targets(r"touch '\\private.invalid\share\name'")


if __name__ == '__main__':
    unittest.main()
