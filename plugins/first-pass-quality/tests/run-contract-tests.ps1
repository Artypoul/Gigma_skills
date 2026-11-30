[CmdletBinding()]
param()

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$pluginRoot = Split-Path -Parent $PSScriptRoot
$control = Join-Path $pluginRoot 'skills/first-pass-quality-gate/scripts/quality-control.ps1'
$artifactValidator = Join-Path $pluginRoot 'skills/first-pass-quality-gate/scripts/artifact-validator.ps1'
$pwsh = (Get-Command pwsh -ErrorAction Stop).Source
$tempRoot = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
$testRoot = Join-Path $tempRoot ('first-pass-quality-contract-' + [guid]::NewGuid().ToString('N'))
$workspace = Join-Path $testRoot 'workspace'
$script:Assertions = 0

function Assert-True {
    param([bool]$Condition, [string]$Message)
    $script:Assertions++
    if (-not $Condition) { throw "Assertion failed: $Message" }
}

function Invoke-HookCase {
    param([hashtable]$Event)
    $json = $Event | ConvertTo-Json -Depth 16 -Compress
    $psi = [Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $pwsh
    foreach ($arg in @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $control, '-Action', 'Hook')) {
        [void]$psi.ArgumentList.Add($arg)
    }
    $psi.RedirectStandardInput = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardInputEncoding = [Text.UTF8Encoding]::new($false)
    $psi.StandardOutputEncoding = [Text.UTF8Encoding]::new($false)
    $psi.StandardErrorEncoding = [Text.UTF8Encoding]::new($false)
    $process = [Diagnostics.Process]::Start($psi)
    $process.StandardInput.Write($json)
    $process.StandardInput.Close()
    $text = $process.StandardOutput.ReadToEnd().Trim()
    $errorText = $process.StandardError.ReadToEnd().Trim()
    $process.WaitForExit()
    if ($process.ExitCode -ne 0) { throw "Hook process failed for $($Event.hook_event_name): $errorText" }
    if (-not $text) { return $null }
    $text | ConvertFrom-Json -AsHashtable
}

function Invoke-StateCase {
    param([string]$Session, [string[]]$Arguments, [switch]$ExpectFailure)
    $previousThread = $env:CODEX_THREAD_ID
    $env:CODEX_THREAD_ID = $Session
    try {
        $output = @(& $pwsh -NoProfile -ExecutionPolicy Bypass -File $control @Arguments 2>&1)
        $code = $LASTEXITCODE
        if ($ExpectFailure) {
            Assert-True ($code -ne 0) "State action should fail: $($Arguments -join ' ')"
            return $null
        }
        if ($code -ne 0) { throw "State action failed: $($output -join [Environment]::NewLine)" }
        $text = ($output -join [Environment]::NewLine).Trim()
        if ($text) { return ($text | ConvertFrom-Json -AsHashtable) }
        $null
    } finally {
        if ($null -eq $previousThread) { Remove-Item Env:CODEX_THREAD_ID -ErrorAction SilentlyContinue } else { $env:CODEX_THREAD_ID = $previousThread }
    }
}

function Invoke-ArtifactCase {
    param([Parameter(Mandatory)][string]$Path)
    $psi = [Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $pwsh
    foreach ($arg in @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $artifactValidator, '-Path', $Path, '-Kind', 'image')) {
        [void]$psi.ArgumentList.Add($arg)
    }
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [Text.UTF8Encoding]::new($false)
    $psi.StandardErrorEncoding = [Text.UTF8Encoding]::new($false)
    $process = [Diagnostics.Process]::Start($psi)
    $text = $process.StandardOutput.ReadToEnd().Trim()
    $errorText = $process.StandardError.ReadToEnd().Trim()
    $process.WaitForExit()
    if (-not $text) { throw "Artifact validator returned no JSON: $errorText" }
    @{ exitCode = $process.ExitCode; result = ($text | ConvertFrom-Json -AsHashtable) }
}

function New-BaseEvent {
    param([string]$Session, [string]$Turn, [string]$Event)
    @{
        session_id = $Session
        turn_id = $Turn
        transcript_path = $null
        cwd = $workspace
        hook_event_name = $Event
        model = 'contract-model'
        permission_mode = 'default'
    }
}

function Write-DelegationActivity {
    param([string]$Path, [string]$Session, [string]$Task, [string]$Child, [string]$EventId, [string]$Kind, [string]$Timestamp)
    @{
        timestamp = $Timestamp
        type = 'event_msg'
        payload = @{
            type = 'item_completed'
            thread_id = $Session
            item = @{ type = 'SubAgentActivity'; id = $EventId; kind = $Kind; agent_thread_id = $Child; agent_path = "/root/$Task" }
        }
    } | ConvertTo-Json -Depth 6 -Compress | Add-Content -LiteralPath $Path
}

function Start-DelegationCheck {
    param([hashtable]$Result)
    $start = $Result.Clone()
    $start.hook_event_name = 'PreToolUse'
    $start.Remove('tool_response')
    Assert-True ($null -eq (Invoke-HookCase $start)) 'The parent must be allowed to start its verification read.'
}

function Invoke-DelegationCheck {
    param([hashtable]$Result)
    Start-DelegationCheck $Result
    $null = Invoke-HookCase $Result
}

function Initialize-ClarifiedSession {
    param([string]$Session)
    $start = New-BaseEvent $Session 't0' 'SessionStart'
    $start.Remove('turn_id')
    $start.source = 'startup'
    $result = Invoke-HookCase $start
    Assert-True ($result.hookSpecificOutput.hookEventName -eq 'SessionStart') 'SessionStart must return typed context.'

    $prompt = New-BaseEvent $Session 't1' 'UserPromptSubmit'
    $prompt.prompt = 'Сделай проверяемое изменение.'
    $null = Invoke-HookCase $prompt

    $pre = New-BaseEvent $Session 't1' 'PreToolUse'
    $pre.tool_name = 'Bash'
    $pre.tool_input = @{ command = 'Get-Content README.md'; workdir = $workspace }
    $pre.tool_use_id = 'pre-clarification-read'
    $warned = Invoke-HookCase $pre
    Assert-True ($warned.hookSpecificOutput.PSObject.Properties.Name -notcontains 'permissionDecision') 'Advisory mode must not inject a permission decision.'
    Assert-True ([string]$warned.hookSpecificOutput.additionalContext -match 'advisory') 'Pre-clarification advisory must warn via additional context.'

    $stop = New-BaseEvent $Session 't1' 'Stop'
    $stop.stop_hook_active = $false
    $stop.last_assistant_message = 'Какой итог должен считаться готовым?'
    $allowedQuestion = Invoke-HookCase $stop
    Assert-True ($null -eq $allowedQuestion) 'A single clarification question must be allowed to finish.'

    $answer = New-BaseEvent $Session 't2' 'UserPromptSubmit'
    $answer.prompt = 'Готово, когда файл изменён и тесты прошли.'
    $clarified = Invoke-HookCase $answer
    Assert-True ($clarified.hookSpecificOutput.additionalContext -match 'Task Lock') 'Clarification answer must request Task Lock.'
}

try {
    New-Item -ItemType Directory -Path $workspace -Force | Out-Null
    $env:FIRST_PASS_QUALITY_TEST_DATA = $testRoot
    Assert-True ((Get-Content -LiteralPath $control -Raw) -match '--diff-filter=ACDMRTUXB') 'Staged-index discovery must include deleted files.'
    $skillText = Get-Content -LiteralPath (Join-Path $pluginRoot 'skills/first-pass-quality-gate/SKILL.md') -Raw
    Assert-True ($skillText.Contains('standalone `.codex/skills` mirror')) 'Skill instructions must document standalone Codex mirror mode.'
    Assert-True ($skillText.Contains('<absolute loaded skill directory>/scripts/quality-control.ps1')) 'Mirror mode must invoke the controller through the loaded skill absolute path.'

    $directAnswer = 'contract-direct-answer'
    $directStart = New-BaseEvent $directAnswer 't0' 'SessionStart'
    $directStart.Remove('turn_id')
    $directStart.source = 'startup'
    $null = Invoke-HookCase $directStart
    $directPrompt = New-BaseEvent $directAnswer 't1' 'UserPromptSubmit'
    $directPrompt.prompt = 'Сколько будет 2 + 2?'
    $directContext = Invoke-HookCase $directPrompt
    Assert-True ($directContext.hookSpecificOutput.additionalContext -match 'Answer directly') 'A stable trivial prompt must receive the no-tool direct-answer context.'
    $directStop = New-BaseEvent $directAnswer 't1' 'Stop'
    $directStop.stop_hook_active = $false
    $directStop.last_assistant_message = '4'
    Assert-True ($null -eq (Invoke-HookCase $directStop)) 'A substantive direct answer to a trivial no-tool prompt must not require clarification or a Task Lock.'
    $unstablePrompt = New-BaseEvent $directAnswer 't2' 'UserPromptSubmit'
    $unstablePrompt.prompt = 'Кто президент этой страны?'
    $unstableContext = Invoke-HookCase $unstablePrompt
    Assert-True ($unstableContext.hookSpecificOutput.additionalContext -notmatch 'Answer directly') 'A potentially time-sensitive role question must not use the trivial direct-answer exemption.'

    $management = 'contract-management-bootstrap'
    Initialize-ClarifiedSession $management
    $managementCall = New-BaseEvent $management 't2' 'PreToolUse'
    $managementCall.tool_name = 'Bash'
    $managementCall.tool_input = @{
        command = '& "$($env:PLUGIN_ROOT ?? $env:CLAUDE_PLUGIN_ROOT)/skills/first-pass-quality-gate/scripts/quality-control.ps1" -Action StartTask -Outcome test'
        workdir = $workspace
    }
    $managementCall.tool_use_id = 'management-start-task'
    Assert-True ($null -eq (Invoke-HookCase $managementCall)) 'The documented one-line StartTask command must bypass the missing-lock gate as management.'
    $managementCall.tool_input.command = 'pwsh -NoProfile -File "$PLUGIN_ROOT/skills/first-pass-quality-gate/scripts/quality-control.ps1" -Action StartTask -Outcome test'
    $managementCall.tool_use_id = 'management-posix-start-task'
    Assert-True ($null -eq (Invoke-HookCase $managementCall)) 'The documented POSIX pwsh StartTask command must bypass the missing-lock gate as management.'
    $null = Invoke-StateCase $management @(
        '-Action', 'StartTask', '-Outcome', 'Management bypass under strict lock', '-Scope', $workspace,
        '-Mode', 'local-change', '-Risk', 'low', '-CompletionPolicy', 'deliver-current-state',
        '-Workflow', 'none', '-DoneWhen', 'management bypass proven', '-AllowedActions', 'read~~validate', '-AllowDirty'
    )
    $managementCall.tool_input.command = '& "$($env:PLUGIN_ROOT ?? $env:CLAUDE_PLUGIN_ROOT)/skills/first-pass-quality-gate/scripts/quality-control.ps1" -Action ShowStatus'
    $managementCall.tool_use_id = 'management-under-lock'
    Assert-True ($null -eq (Invoke-HookCase $managementCall)) 'Management must bypass AllowedActions under a strict lock.'
    $managementCall.tool_input.command = "& '$control' -Action ShowStatus"
    $managementCall.tool_use_id = 'management-literal-amp'
    Assert-True ($null -eq (Invoke-HookCase $managementCall)) 'A literal path to the real controller must count as management.'
    $managementCall.tool_input.command = "pwsh -NoProfile -File '$control' -Action ShowStatus"
    $managementCall.tool_use_id = 'management-literal-posix'
    Assert-True ($null -eq (Invoke-HookCase $managementCall)) 'A literal pwsh -File call to the real controller must count as management.'
    $managementCall.tool_input.command = "& '$control' -Action ShowStatus"
    $managementCall.tool_use_id = 'management-literal-amp'
    Assert-True ($null -eq (Invoke-HookCase $managementCall)) 'A literal path to the real controller must count as management.'
    $managementCall.tool_input.command = "pwsh -NoProfile -File '$control' -Action ShowStatus"
    $managementCall.tool_use_id = 'management-literal-posix'
    Assert-True ($null -eq (Invoke-HookCase $managementCall)) 'A literal pwsh -File call to the real controller must count as management.'
    $managementCall.tool_input.command = "& '$control' -Action ShowStatus"
    $managementCall.tool_use_id = 'management-literal-amp'
    Assert-True ($null -eq (Invoke-HookCase $managementCall)) 'A literal path to the real controller must count as management.'
    $managementCall.tool_input.command = "pwsh -NoProfile -File '$control' -Action ShowStatus"
    $managementCall.tool_use_id = 'management-literal-posix'
    Assert-True ($null -eq (Invoke-HookCase $managementCall)) 'A literal pwsh -File call to the real controller must count as management.'
    $managementCall.tool_input.command = '& "$($env:PLUGIN_ROOT ?? $env:CLAUDE_PLUGIN_ROOT)/skills/first-pass-quality-gate/scripts/quality-control.ps1" -Action StartTask -Outcome test'
    $managementCall.tool_input.command += '; Remove-Item outside.txt'
    $managementCall.tool_use_id = 'management-chained-command'
    Assert-True ((Invoke-HookCase $managementCall).hookSpecificOutput.permissionDecision -eq 'deny') 'A chained command must not inherit management bypass.'
    $managementCall.tool_input.command = '& "skills/first-pass-quality-gate/scripts/quality-control.ps1" -Action StartTask -Outcome test'
    $managementCall.tool_use_id = 'management-relative-lookalike'
    Assert-True ((Invoke-HookCase $managementCall).hookSpecificOutput.permissionDecision -eq 'deny') 'A relative look-alike controller path must not receive management bypass.'
    $managementLookalike = Join-Path $testRoot 'first-pass-quality/skills/first-pass-quality-gate/scripts/quality-control.ps1'
    $managementCall.tool_input.command = "& `"$managementLookalike`" -Action StartTask -Outcome test"
    $managementCall.tool_use_id = 'management-absolute-lookalike'
    Assert-True ((Invoke-HookCase $managementCall).hookSpecificOutput.permissionDecision -eq 'deny') 'An absolute look-alike controller path outside the plugin root must not receive management bypass.'
    $managementCall.tool_input.command = '& "$($env:PLUGIN_ROOT ?? $env:CLAUDE_PLUGIN_ROOT)/skills/first-pass-quality-gate/scripts/quality-control.ps1.evil" -Action StartTask -Outcome test'
    $managementCall.tool_use_id = 'management-powershell-suffix-lookalike'
    Assert-True ((Invoke-HookCase $managementCall).hookSpecificOutput.permissionDecision -eq 'deny') 'A suffixed PowerShell controller look-alike must not receive management bypass.'
    $managementCall.tool_input.command = 'pwsh -NoProfile -File "$PLUGIN_ROOT/skills/first-pass-quality-gate/scripts/quality-control.ps1.evil" -Action StartTask -Outcome test'
    $managementCall.tool_use_id = 'management-posix-suffix-lookalike'
    Assert-True ((Invoke-HookCase $managementCall).hookSpecificOutput.permissionDecision -eq 'deny') 'A suffixed POSIX controller look-alike must not receive management bypass.'

    $fullySpecifiedSession = 'contract-fully-specified'
    $fullySpecifiedStart = New-BaseEvent $fullySpecifiedSession 't0' 'SessionStart'
    $fullySpecifiedStart.Remove('turn_id')
    $fullySpecifiedStart.source = 'startup'
    $null = Invoke-HookCase $fullySpecifiedStart
    $fullySpecifiedPrompt = New-BaseEvent $fullySpecifiedSession 't1' 'UserPromptSubmit'
    $fullySpecifiedPrompt.prompt = 'Create one local report in the workspace; done when the file exists and its validator passes.'
    $null = Invoke-HookCase $fullySpecifiedPrompt
    $fullySpecifiedArgs = @(
        '-Action', 'StartTask', '-Outcome', 'Create one validated local report', '-Scope', $workspace,
        '-Mode', 'local-change', '-Risk', 'low', '-CompletionPolicy', 'deliver-current-state',
        '-Workflow', 'none', '-DoneWhen', 'report exists~~validator passes', '-AllowDirty'
    )
    $null = Invoke-StateCase $fullySpecifiedSession $fullySpecifiedArgs -ExpectFailure
    $fullySpecifiedResult = Invoke-StateCase $fullySpecifiedSession @(
        $fullySpecifiedArgs + @(
            '-FullySpecified', '-SpecificationBasis',
            'The prompt fixes the outcome, workspace scope, and two completion criteria.'
        )
    )
    Assert-True ($fullySpecifiedResult.gates.clarification -eq 'passed') 'A fully specified request must be able to create a Task Lock without a redundant question.'
    Assert-True ($fullySpecifiedResult.clarificationSatisfiedBy -eq 'fully-specified') 'The audited clarification shortcut must record how the gate was satisfied.'
    $fullySpecifiedState = Invoke-StateCase $fullySpecifiedSession @('-Action', 'ShowStatus')
    Assert-True (-not [string]::IsNullOrWhiteSpace([string]$fullySpecifiedState.specificationBasisHash)) 'The fully specified basis must be stored as a non-empty hash.'

    $session = 'contract-local'
    Initialize-ClarifiedSession $session
    $startTask = Invoke-StateCase $session @(
        '-Action', 'StartTask', '-Outcome', 'Create a verified local file', '-Scope', $workspace,
        '-Mode', 'local-change', '-Risk', 'medium', '-CompletionPolicy', 'deliver-current-state',
        '-Workflow', 'none', '-DoneWhen', 'file changed~~tests pass', '-AllowDirty'
    )
    Assert-True ($startTask.gates.workflow -eq 'not_required') 'No-workflow task must use not_required.'

    $preWrite = New-BaseEvent $session 't2' 'PreToolUse'
    $preWrite.tool_name = 'apply_patch'
    $preWrite.tool_input = @{ patch = "*** Begin Patch`n*** Add File: result.txt`n+ok`n*** End Patch"; workdir = $workspace }
    $preWrite.tool_use_id = 'write-1'
    $preWriteDecision = Invoke-HookCase $preWrite
    Assert-True ($null -eq $preWriteDecision) ('In-scope patch must be allowed after Task Lock. Decision: ' + ($preWriteDecision | ConvertTo-Json -Depth 8 -Compress))

    $claudeEdit = New-BaseEvent $session 't2' 'PreToolUse'
    $claudeEdit.tool_name = 'Edit'; $claudeEdit.tool_input = @{ file_path = (Join-Path $workspace 'result.txt'); old_string = 'old'; new_string = 'new' }; $claudeEdit.tool_use_id = 'claude-edit'
    Assert-True ($null -eq (Invoke-HookCase $claudeEdit)) 'Claude Edit with an in-scope file_path must be allowed.'
    $claudeWrite = New-BaseEvent $session 't2' 'PreToolUse'
    $claudeWrite.tool_name = 'Write'; $claudeWrite.tool_input = @{ file_path = (Join-Path $workspace 'nested/result.txt'); content = 'new' }; $claudeWrite.tool_use_id = 'claude-write'
    Assert-True ($null -eq (Invoke-HookCase $claudeWrite)) 'Claude Write with an in-scope file_path must be allowed.'
    $claudeOutside = New-BaseEvent $session 't2' 'PreToolUse'
    $claudeOutside.tool_name = 'Edit'; $claudeOutside.tool_input = @{ file_path = (Join-Path $testRoot 'outside.txt'); old_string = 'old'; new_string = 'new' }; $claudeOutside.tool_use_id = 'claude-edit-outside'
    Assert-True ((Invoke-HookCase $claudeOutside).hookSpecificOutput.permissionDecision -eq 'deny') 'Claude Edit must not escape the locked write scope.'

    $moveGuard = 'contract-move-scope'
    Initialize-ClarifiedSession $moveGuard
    $docsScope = Join-Path $workspace 'docs'
    New-Item -ItemType Directory -Path $docsScope -Force | Out-Null
    $null = Invoke-StateCase $moveGuard @(
        '-Action', 'StartTask', '-Outcome', 'Move only inside docs', '-Scope', $workspace, '-WriteScope', $docsScope,
        '-Mode', 'local-change', '-Risk', 'medium', '-CompletionPolicy', 'deliver-current-state',
        '-Workflow', 'none', '-DoneWhen', 'plan moved', '-AllowDirty'
    )
    $moveOutside = New-BaseEvent $moveGuard 't2' 'PreToolUse'
    $moveOutside.tool_name = 'apply_patch'
    $moveOutsidePatch = @'
*** Begin Patch
*** Update File: docs/plan.md
*** Move to: outside.md
@@
-old
+new
*** End Patch
'@
    $moveOutside.tool_input = @{ patch = $moveOutsidePatch; workdir = $workspace }
    $moveOutside.tool_use_id = 'move-outside-write-scope'
    Assert-True ((Invoke-HookCase $moveOutside).hookSpecificOutput.permissionDecision -eq 'deny') 'apply_patch Move to destinations must remain inside WriteScope.'
    $moveInside = New-BaseEvent $moveGuard 't2' 'PreToolUse'
    $moveInside.tool_name = 'apply_patch'
    $moveInsidePatch = @'
*** Begin Patch
*** Update File: docs/plan.md
*** Move to: docs/renamed.md
@@
-old
+new
*** End Patch
'@
    $moveInside.tool_input = @{ patch = $moveInsidePatch; workdir = $workspace }
    $moveInside.tool_use_id = 'move-inside-write-scope'
    Assert-True ($null -eq (Invoke-HookCase $moveInside)) 'An in-scope apply_patch move must remain allowed.'

    $caseGuard = 'contract-case-sensitive-scope'
    Initialize-ClarifiedSession $caseGuard
    $caseScope = Join-Path $workspace 'case-scope'
    New-Item -ItemType Directory -Path $caseScope -Force | Out-Null
    $null = Invoke-StateCase $caseGuard @(
        '-Action', 'StartTask', '-Outcome', 'Respect exact path casing', '-Scope', $workspace, '-WriteScope', $caseScope,
        '-Mode', 'local-change', '-Risk', 'medium', '-CompletionPolicy', 'deliver-current-state',
        '-Workflow', 'none', '-DoneWhen', 'case boundary enforced', '-AllowDirty'
    )
    $casePatch = New-BaseEvent $caseGuard 't2' 'PreToolUse'
    $casePatch.tool_name = 'apply_patch'
    $casePatchText = @'
*** Begin Patch
*** Add File: CASE-SCOPE/result.txt
+wrong case
*** End Patch
'@
    $casePatch.tool_input = @{ patch = $casePatchText; workdir = $workspace }
    $casePatch.tool_use_id = 'case-sensitive-outside'
    $env:FIRST_PASS_QUALITY_FORCE_CASE_SENSITIVE = '1'
    try {
        Assert-True ((Invoke-HookCase $casePatch).hookSpecificOutput.permissionDecision -eq 'deny') 'Case-sensitive runtimes must not equate differently-cased scope paths.'
    } finally {
        Remove-Item Env:FIRST_PASS_QUALITY_FORCE_CASE_SENSITIVE -ErrorAction SilentlyContinue
    }

    $reparseGuard = 'contract-reparse-scope'
    Initialize-ClarifiedSession $reparseGuard
    $null = Invoke-StateCase $reparseGuard @(
        '-Action', 'StartTask', '-Outcome', 'Reject reparse escapes', '-Scope', $workspace, '-WriteScope', $workspace,
        '-Mode', 'local-change', '-Risk', 'medium', '-CompletionPolicy', 'deliver-current-state',
        '-Workflow', 'none', '-DoneWhen', 'reparse boundary enforced', '-AllowDirty'
    )
    $reparsePatch = New-BaseEvent $reparseGuard 't2' 'PreToolUse'
    $reparsePatch.tool_name = 'apply_patch'
    $reparsePatch.tool_input = @{ patch = "*** Begin Patch`n*** Add File: linked-out/escape.txt`n+outside`n*** End Patch"; workdir = $workspace }
    $reparsePatch.tool_use_id = 'reparse-component-outside'
    $env:FIRST_PASS_QUALITY_TEST_REPARSE_COMPONENT = Join-Path $workspace 'linked-out'
    try {
        Assert-True ((Invoke-HookCase $reparsePatch).hookSpecificOutput.permissionDecision -eq 'deny') 'A path through a symlink or junction component must not pass lexical WriteScope checks.'
    } finally {
        Remove-Item Env:FIRST_PASS_QUALITY_TEST_REPARSE_COMPONENT -ErrorAction SilentlyContinue
    }

    $postWrite = New-BaseEvent $session 't2' 'PostToolUse'
    $postWrite.tool_name = 'apply_patch'
    $postWrite.tool_input = $preWrite.tool_input
    $postWrite.tool_response = @{ success = $true }
    $postWrite.tool_use_id = 'write-1'
    $null = Invoke-HookCase $postWrite

    $null = Invoke-StateCase $session @('-Action', 'AddEvidence', '-CriterionId', 'C1', '-Validator', 'patch-result', '-EvidenceStatus', 'passed', '-Subject', 'result.txt', '-ExpectedToolName', 'apply_patch')
    $preTest = New-BaseEvent $session 't2' 'PreToolUse'
    $preTest.tool_name = 'Bash'; $preTest.tool_input = @{ command = '.\tests\run-contract-tests.ps1'; workdir = $workspace }; $preTest.tool_use_id = 'test-1'
    Assert-True ($null -eq (Invoke-HookCase $preTest)) 'Validator command must be allowed.'
    $postTest = New-BaseEvent $session 't2' 'PostToolUse'
    $postTest.tool_name = 'Bash'; $postTest.tool_input = $preTest.tool_input; $postTest.tool_response = @{ exit_code = 0 }; $postTest.tool_use_id = 'test-1'
    $null = Invoke-HookCase $postTest
    $null = Invoke-StateCase $session @('-Action', 'AddEvidence', '-CriterionId', 'C1', '-Validator', 'post-write-inspection', '-EvidenceStatus', 'passed', '-Subject', 'result.txt', '-ExpectedToolName', 'Bash')
    $null = Invoke-StateCase $session @('-Action', 'AddEvidence', '-CriterionId', 'C2', '-Validator', 'contract-test', '-EvidenceStatus', 'passed', '-Subject', 'contract', '-ExpectedToolName', 'Bash')
    $null = Invoke-StateCase $session @('-Action', 'SetGate', '-Gate', 'acceptance', '-GateStatus', 'passed')
    $null = Invoke-StateCase $session @('-Action', 'SetGate', '-Gate', 'selfReview', '-GateStatus', 'passed')
    $null = Invoke-StateCase $session @('-Action', 'SetStatus', '-FinalStatus', 'ready')

    $readyStop = New-BaseEvent $session 't2' 'Stop'
    $readyStop.stop_hook_active = $false
    $readyStop.last_assistant_message = 'Готово: критерии и проверки подтверждены.'
    Assert-True ($null -eq (Invoke-HookCase $readyStop)) 'Evidence-backed ready must be allowed.'
    Assert-True ($null -eq (Invoke-HookCase $preTest)) 'After a terminal status tools fall back to advisory mode.'
    $terminalProd = New-BaseEvent $session 't3' 'PreToolUse'; $terminalProd.tool_name = 'Bash'; $terminalProd.tool_input = @{ command = 'gh pr merge 7 --merge'; workdir = $workspace }; $terminalProd.tool_use_id = 'terminal-prod'
    Assert-True ((Invoke-HookCase $terminalProd).hookSpecificOutput.permissionDecision -eq 'deny') 'Production shell must stay blocked in advisory mode after terminal status.'
    $termWrite = New-BaseEvent $session 't3' 'PostToolUse'; $termWrite.tool_name = 'apply_patch'; $termWrite.tool_input = @{ patch = 'noop' }; $termWrite.tool_response = @{ exit_code = 0 }; $termWrite.tool_use_id = 'terminal-write'
    $null = Invoke-HookCase $termWrite
    $termStop = New-BaseEvent $session 't3' 'Stop'; $termStop.stop_hook_active = $false; $termStop.last_assistant_message = 'Дописал заметку после готовности.'
    Assert-True ($null -eq (Invoke-HookCase $termStop)) 'Post-terminal advisory writes must not re-trigger strict readiness blocks.'

    $incomplete = 'contract-incomplete'
    Initialize-ClarifiedSession $incomplete
    $null = Invoke-StateCase $incomplete @(
        '-Action', 'StartTask', '-Outcome', 'Incomplete task', '-Scope', $workspace,
        '-Mode', 'local-change', '-Risk', 'medium', '-CompletionPolicy', 'deliver-current-state',
        '-Workflow', 'none', '-DoneWhen', 'must pass', '-AllowDirty'
    )
    $null = Invoke-StateCase $incomplete @('-Action', 'SetStatus', '-FinalStatus', 'ready') -ExpectFailure
    $activeStop = New-BaseEvent $incomplete 't2' 'Stop'
    $activeStop.stop_hook_active = $false
    $activeStop.last_assistant_message = 'Готово.'
    $blockedReady = Invoke-HookCase $activeStop
    Assert-True ($blockedReady.decision -eq 'block') 'False-ready must be blocked.'
    $null = Invoke-StateCase $incomplete @('-Action', 'SetStatus', '-FinalStatus', 'partial', '-Reason', 'Validator unavailable', '-NextAction', 'Run visual validator') -ExpectFailure
    $null = Invoke-StateCase $incomplete @('-Action', 'SetStatus', '-FinalStatus', 'partial', '-Reason', 'Validator unavailable', '-Limitations', 'visual layer', '-NextAction', 'Run visual validator')
    Assert-True ($null -eq (Invoke-HookCase $activeStop)) 'Honest partial status must be allowed for deliver-current-state.'

    $compact = 'contract-compact'
    Initialize-ClarifiedSession $compact
    $null = Invoke-StateCase $compact @(
        '-Action', 'StartTask', '-Outcome', 'Compaction-safe task', '-Scope', $workspace,
        '-Mode', 'local-change', '-Risk', 'medium', '-CompletionPolicy', 'deliver-current-state',
        '-Workflow', 'none', '-DoneWhen', 'state restored', '-AllowDirty'
    )
    $preCompact = New-BaseEvent $compact 't2' 'PreCompact'; $preCompact.trigger = 'auto'
    $postCompact = New-BaseEvent $compact 't2' 'PostCompact'; $postCompact.trigger = 'auto'
    $null = Invoke-HookCase $preCompact
    $restore = Invoke-HookCase $postCompact
    Assert-True ($restore.systemMessage -match 'ConfirmContext') 'PostCompact must require context confirmation.'
    $compactWrite = New-BaseEvent $compact 't2' 'PreToolUse'
    $compactWrite.tool_name = 'apply_patch'; $compactWrite.tool_input = $preWrite.tool_input; $compactWrite.tool_use_id = 'compact-write'
    Assert-True ((Invoke-HookCase $compactWrite).hookSpecificOutput.permissionDecision -eq 'deny') 'Write must be blocked after compaction.'
    $null = Invoke-StateCase $compact @('-Action', 'ConfirmContext', '-ContextDisposition', 'unchanged', '-ContextNote', 'Task Lock survived compaction unchanged.')
    Assert-True ($null -eq (Invoke-HookCase $compactWrite)) 'Write must resume after ConfirmContext.'

    $production = 'contract-production'
    Initialize-ClarifiedSession $production
    $null = Invoke-StateCase $production @(
        '-Action', 'StartTask', '-Outcome', 'Typed production mutation', '-Scope', $workspace,
        '-Mode', 'production', '-Risk', 'high', '-CompletionPolicy', 'deliver-current-state',
        '-Workflow', 'none', '-DoneWhen', 'target changed'
    )
    $shellProd = New-BaseEvent $production 't2' 'PreToolUse'
    $shellProd.tool_name = 'Bash'; $shellProd.tool_input = @{ command = 'kubectl apply -f release.yaml'; workdir = $workspace }; $shellProd.tool_use_id = 'prod-shell'
    Assert-True ((Invoke-HookCase $shellProd).hookSpecificOutput.permissionDecision -eq 'deny') 'Direct production shell mutation must be blocked.'

    $typedProd = New-BaseEvent $production 't2' 'PreToolUse'
    $typedProd.tool_name = 'mcp__prod__write'; $typedProd.tool_input = @{ entity = '42'; project = '7'; value = 'new' }; $typedProd.tool_use_id = 'prod-typed'
    Assert-True ((Invoke-HookCase $typedProd).hookSpecificOutput.permissionDecision -eq 'deny') 'Production wrapper must be blocked before Entity Lock.'
    $null = Invoke-StateCase $production @(
        '-Action', 'SetEntityLock', '-EntityType', 'counterparty', '-StableId', '42', '-ProjectId', '7',
        '-Environment', 'production', '-Intent', 'write', '-WrapperToolName', 'mcp__prod__write',
        '-ExpectedBeforeHash', 'before', '-ChangeHash', 'change', '-StableIdField', 'entity', '-ProjectIdField', 'project',
        '-ExpectedToolInputJson', '{"entity":"42","project":"7","value":"new"}'
    )
    $wrongTyped = $typedProd.Clone(); $wrongTyped.tool_use_id = 'prod-wrong'; $wrongTyped.tool_input = @{ entity = '43'; project = '7'; value = 'new' }
    Assert-True ((Invoke-HookCase $wrongTyped).hookSpecificOutput.permissionDecision -eq 'deny') 'Entity Lock must reject a different stable id or input.'
    $negativeConfirm = New-BaseEvent $production 't3-negative' 'UserPromptSubmit'; $negativeConfirm.prompt = 'Не подтверждаю выполнение в production.'
    $null = Invoke-HookCase $negativeConfirm
    $negativeConfirmState = Invoke-StateCase $production @('-Action', 'ShowStatus')
    Assert-True (-not [bool]$negativeConfirmState.confirmationCandidate) 'A negated production confirmation must not create an authorization candidate.'
    $confirm = New-BaseEvent $production 't3' 'UserPromptSubmit'
    $confirm.prompt = 'Подтверждаю выполнение в production.'
    $null = Invoke-HookCase $confirm
    $statusPrompt = New-BaseEvent $production 't4' 'UserPromptSubmit'; $statusPrompt.prompt = 'Покажи статус без выполнения.'
    $null = Invoke-HookCase $statusPrompt
    $null = Invoke-StateCase $production @('-Action', 'ConfirmContext', '-ContextDisposition', 'status-only', '-ContextNote', 'Status request does not authorize production.')
    $null = Invoke-StateCase $production @('-Action', 'AuthorizeProduction') -ExpectFailure
    $confirm = New-BaseEvent $production 't5' 'UserPromptSubmit'; $confirm.prompt = 'Подтверждаю выполнение в production.'
    $null = Invoke-HookCase $confirm
    $null = Invoke-StateCase $production @('-Action', 'ConfirmContext', '-ContextDisposition', 'unchanged', '-ContextNote', 'Exact Entity Lock and production operation remain unchanged.')
    $null = Invoke-StateCase $production @('-Action', 'AuthorizeProduction')
    Assert-True ($null -eq (Invoke-HookCase $typedProd)) 'Matching typed production wrapper must be allowed after confirmation.'
    $repeatProd = $typedProd.Clone(); $repeatProd.tool_use_id = 'prod-repeat'
    Assert-True ((Invoke-HookCase $repeatProd).hookSpecificOutput.permissionDecision -eq 'deny') 'Production confirmation must be one-shot and reject replay.'

    $delegation = 'contract-delegation'
    Initialize-ClarifiedSession $delegation
    $null = Invoke-StateCase $delegation @(
        '-Action', 'StartTask', '-Outcome', 'Bounded delegation', '-Scope', $workspace,
        '-Mode', 'local-change', '-Risk', 'medium', '-CompletionPolicy', 'deliver-current-state',
        '-Workflow', 'none', '-DoneWhen', 'handoff verified', '-AllowedActions', 'read~~write~~execute~~validate~~delegate', '-AllowDirty'
    )
    $agentCall = New-BaseEvent $delegation 't2' 'PreToolUse'
    $agentCall.tool_name = 'Agent'; $agentCall.tool_input = @{ task = 'inspect' }; $agentCall.tool_use_id = 'agent-1'
    Assert-True ((Invoke-HookCase $agentCall).hookSpecificOutput.permissionDecision -eq 'deny') 'Unbounded delegation must be blocked.'
    $null = Invoke-StateCase $delegation @('-Action', 'AuthorizeDelegation', '-DelegationOutcome', 'Inspect one file', '-DelegationScope', $workspace) -ExpectFailure
    $delegatePrompt = New-BaseEvent $delegation 't3' 'UserPromptSubmit'; $delegatePrompt.prompt = 'Используй одного субагента только для проверки файла.'
    $null = Invoke-HookCase $delegatePrompt
    $null = Invoke-StateCase $delegation @('-Action', 'ConfirmContext', '-ContextDisposition', 'unchanged', '-ContextNote', 'Delegation was already included in the bounded task outcome.')
    $unrelatedPrompt = New-BaseEvent $delegation 't4' 'UserPromptSubmit'; $unrelatedPrompt.prompt = 'Покажи текущий статус без делегации.'
    $null = Invoke-HookCase $unrelatedPrompt
    $null = Invoke-StateCase $delegation @('-Action', 'ConfirmContext', '-ContextDisposition', 'status-only', '-ContextNote', 'Status request does not authorize delegation.')
    $staleDelegationState = Invoke-StateCase $delegation @('-Action', 'ShowStatus')
    Assert-True (-not [bool]$staleDelegationState.delegationCandidate -and -not $staleDelegationState.delegationCandidateTurnId) 'A later unrelated prompt must clear the previous delegation candidate.'
    $null = Invoke-StateCase $delegation @('-Action', 'AuthorizeDelegation', '-DelegationOutcome', 'Inspect one file', '-DelegationScope', $workspace) -ExpectFailure
    $delegatePrompt = New-BaseEvent $delegation 't5' 'UserPromptSubmit'; $delegatePrompt.prompt = 'Используй одного субагента только для проверки файла.'
    $null = Invoke-HookCase $delegatePrompt
    $null = Invoke-StateCase $delegation @('-Action', 'ConfirmContext', '-ContextDisposition', 'unchanged', '-ContextNote', 'The latest prompt explicitly renews bounded delegation authorization.')
    $null = Invoke-StateCase $delegation @('-Action', 'AuthorizeDelegation', '-DelegationOutcome', 'Inspect one file', '-DelegationScope', $workspace)
    $agentCall.turn_id = 't5'
    Assert-True ($null -eq (Invoke-HookCase $agentCall)) 'Bounded delegation must be allowed.'
    $postAgent = New-BaseEvent $delegation 't5' 'PostToolUse'; $postAgent.tool_name = 'Agent'; $postAgent.tool_input = $agentCall.tool_input; $postAgent.tool_response = @{ success = $true }; $postAgent.tool_use_id = 'agent-1'
    $null = Invoke-HookCase $postAgent
    $delegationWrite = New-BaseEvent $delegation 't5' 'PreToolUse'; $delegationWrite.tool_name = 'apply_patch'; $delegationWrite.tool_input = $preWrite.tool_input; $delegationWrite.tool_use_id = 'delegation-write'
    Assert-True ((Invoke-HookCase $delegationWrite).hookSpecificOutput.permissionDecision -eq 'deny') 'Mutation must wait for parent verification after delegation.'
    $parentRead = New-BaseEvent $delegation 't5' 'PostToolUse'; $parentRead.tool_name = 'Bash'; $parentRead.tool_input = @{ command = 'Get-Content result.txt'; workdir = $workspace }; $parentRead.tool_response = @{ exit_code = 0 }; $parentRead.tool_use_id = 'parent-read'
    $null = Invoke-HookCase $parentRead
    $null = Invoke-StateCase $delegation @('-Action', 'VerifyDelegation', '-DelegationEvidence', 'Parent inspected the delegated result.')
    Assert-True ($null -eq (Invoke-HookCase $delegationWrite)) 'Mutation may resume only after parent verification.'

    $badHandoff = New-BaseEvent $delegation 't3' 'SubagentStop'; $badHandoff.last_assistant_message = 'Done.'
    Assert-True ((Invoke-HookCase $badHandoff).decision -eq 'block') 'Subagent handoff must use the required structure.'
    $goodHandoff = New-BaseEvent $delegation 't3' 'SubagentStop'; $goodHandoff.last_assistant_message = "OUTCOME:`nchecked`nEVIDENCE:`nfile`nCHANGED_FILES:`nnone`nLIMITATIONS:`nnone`nPARENT_VERIFY:`nfile"
    Assert-True ($null -eq (Invoke-HookCase $goodHandoff)) 'Structured subagent handoff must be allowed.'

    $asyncSingleton = 'contract-async-singleton'
    Initialize-ClarifiedSession $asyncSingleton
    $null = Invoke-StateCase $asyncSingleton @(
        '-Action', 'StartTask', '-Outcome', 'One async handoff', '-Scope', $workspace,
        '-Mode', 'local-change', '-Risk', 'medium', '-CompletionPolicy', 'deliver-current-state',
        '-Workflow', 'none', '-DoneWhen', 'handoff verified', '-AllowedActions', 'read~~write~~execute~~validate~~delegate', '-AllowDirty'
    )
    $singletonPrompt = New-BaseEvent $asyncSingleton 't3' 'UserPromptSubmit'
    $singletonPrompt.prompt = 'Use one subagent to inspect the file.'
    $null = Invoke-HookCase $singletonPrompt
    $null = Invoke-StateCase $asyncSingleton @('-Action', 'ConfirmContext', '-ContextDisposition', 'unchanged', '-ContextNote', 'The user approved one assignment.')
    $null = Invoke-StateCase $asyncSingleton @('-Action', 'AuthorizeDelegation', '-DelegationOutcome', 'Inspect one file', '-DelegationScope', $workspace)
    $singletonRollout = Join-Path $testRoot 'singleton-rollout.jsonl'
    @{ type = 'session_meta'; payload = @{ id = $asyncSingleton } } | ConvertTo-Json -Compress | Set-Content -LiteralPath $singletonRollout
    $singletonStart = New-BaseEvent $asyncSingleton 't3' 'PreToolUse'
    $singletonStart.transcript_path = $singletonRollout
    $singletonStart.tool_name = 'spawn_agent'; $singletonStart.tool_input = @{ task_name = 'single' }; $singletonStart.tool_use_id = 'call-single'
    Assert-True ($null -eq (Invoke-HookCase $singletonStart)) 'The old singleton interface must also allow a bounded native launch.'
    Write-DelegationActivity $singletonRollout $asyncSingleton 'single' 'child-single' 'call-single' 'started' ([DateTimeOffset]::UtcNow.ToString('o'))
    $singletonAck = $singletonStart.Clone()
    $singletonAck.hook_event_name = 'PostToolUse'; $singletonAck.tool_response = '{"task_name":"/root/single"}'
    $null = Invoke-HookCase $singletonAck
    $singletonRead = New-BaseEvent $asyncSingleton 't3' 'PostToolUse'
    $singletonRead.transcript_path = $singletonRollout; $singletonRead.tool_use_id = 'read-after-single-ack'
    $singletonRead.tool_name = 'Bash'; $singletonRead.tool_input = @{ command = 'Get-Content result.txt'; workdir = $workspace }; $singletonRead.tool_response = @{ exit_code = 0 }
    Invoke-DelegationCheck $singletonRead
    $verifySingle = @('-Action', 'VerifyDelegation', '-DelegationEvidence', 'Parent inspected the result.')
    $null = Invoke-StateCase $asyncSingleton $verifySingle -ExpectFailure
    $null = Invoke-StateCase $asyncSingleton @('-Action', 'SetStatus', '-FinalStatus', 'partial', '-Reason', 'The child is still running.', '-Limitations', 'Pending handoff', '-NextAction', 'Wait for the child.')
    $null = Invoke-StateCase $asyncSingleton @('-Action', 'ResetTask') -ExpectFailure
    $singletonWrite = $delegationWrite.Clone()
    $singletonWrite.session_id = $asyncSingleton; $singletonWrite.turn_id = 't3'; $singletonWrite.transcript_path = $singletonRollout
    Assert-True ((Invoke-HookCase $singletonWrite).hookSpecificOutput.permissionDecision -eq 'deny') 'A partial status must preserve the parent mutation gate while the child is still running.'
    $singletonPrompt.turn_id = 't4'; $singletonPrompt.prompt = 'Show the progress of the current task.'
    $null = Invoke-HookCase $singletonPrompt
    $retained = Invoke-StateCase $asyncSingleton @('-Action', 'ShowStatus')
    Assert-True ($retained.delegations.Count -eq 1 -and $retained.delegations[0].toolUseId -eq 'call-single') 'A new prompt must retain the pending native launch after a partial status.'
    $null = Invoke-StateCase $asyncSingleton @('-Action', 'ConfirmContext', '-ContextDisposition', 'status-only', '-ContextNote', 'Continue tracking the active child.')
    $null = Invoke-StateCase $asyncSingleton @(
        '-Action', 'StartTask', '-Continuation', '-Outcome', 'Replace the task', '-Scope', $workspace,
        '-Mode', 'local-change', '-Risk', 'medium', '-CompletionPolicy', 'deliver-current-state',
        '-Workflow', 'none', '-DoneWhen', 'replacement verified', '-AllowedActions', 'read~~write~~execute~~validate~~delegate', '-AllowDirty'
    ) -ExpectFailure
    Write-DelegationActivity $singletonRollout $asyncSingleton 'single' 'child-single' 'completed-single' 'completed' ([DateTimeOffset]::UtcNow.ToString('o'))
    $singletonRead.turn_id = 't4'; $singletonRead.tool_use_id = 'read-after-single-completion'
    Invoke-DelegationCheck $singletonRead
    $null = Invoke-StateCase $asyncSingleton $verifySingle
    $null = Invoke-StateCase $asyncSingleton @('-Action', 'AddEvidence', '-CriterionId', 'C1', '-Validator', 'parent-read', '-EvidenceStatus', 'passed', '-Subject', 'result.txt', '-ExpectedToolName', 'Bash')
    $null = Invoke-StateCase $asyncSingleton @('-Action', 'SetGate', '-Gate', 'acceptance', '-GateStatus', 'passed')
    $null = Invoke-StateCase $asyncSingleton @('-Action', 'SetGate', '-Gate', 'selfReview', '-GateStatus', 'passed')
    $null = Invoke-StateCase $asyncSingleton @('-Action', 'SetStatus', '-FinalStatus', 'ready')
    $advisoryWrite = $singletonWrite.Clone()
    $advisoryWrite.turn_id = 't4'; $advisoryWrite.hook_event_name = 'PostToolUse'
    $advisoryWrite.tool_use_id = 'advisory-write-after-ready'; $advisoryWrite.tool_response = @{ success = $true }
    $null = Invoke-HookCase $advisoryWrite
    $singletonStop = New-BaseEvent $asyncSingleton 't4' 'Stop'
    $singletonStop.transcript_path = $singletonRollout; $singletonStop.stop_hook_active = $false
    $singletonStop.last_assistant_message = 'The work is ready.'
    Assert-True ($null -eq (Invoke-HookCase $singletonStop)) 'Unrelated advisory activity does not reopen a finished Task Lock.'
    Write-DelegationActivity $singletonRollout $asyncSingleton 'single' 'child-single' 'interacted-single-after-ready' 'interacted' ([DateTimeOffset]::UtcNow.ToString('o'))
    $blockedStop = Invoke-HookCase $singletonStop
    Assert-True ($blockedStop -and $blockedStop.decision -eq 'block') 'Stop must block stale readiness after a verified native child is re-interacted.'

    $batch = 'contract-async-delegation'
    Initialize-ClarifiedSession $batch
    $null = Invoke-StateCase $batch @(
        '-Action', 'StartTask', '-Outcome', 'Two independently checked handoffs', '-Scope', $workspace,
        '-Mode', 'local-change', '-Risk', 'medium', '-CompletionPolicy', 'deliver-current-state',
        '-Workflow', 'none', '-DoneWhen', 'handoffs verified', '-AllowedActions', 'read~~write~~execute~~validate~~delegate', '-AllowDirty'
    )
    $batchPrompt = New-BaseEvent $batch 't3' 'UserPromptSubmit'
    $batchPrompt.prompt = 'Use subagents alpha and beta for the two named assignments.'
    $null = Invoke-HookCase $batchPrompt
    $null = Invoke-StateCase $batch @('-Action', 'ConfirmContext', '-ContextDisposition', 'unchanged', '-ContextNote', 'The user approved these two assignments.')
    $assignments = @(
        @{ taskName = 'alpha'; scope = 'alpha.txt'; outcome = 'Inspect alpha' }
        @{ taskName = 'beta'; scope = 'beta.txt'; outcome = 'Inspect beta' }
    ) | ConvertTo-Json -Compress
    $null = Invoke-StateCase $batch @('-Action', 'AuthorizeDelegation', '-DelegationAssignmentsJson', $assignments)
    $rollout = Join-Path $testRoot 'delegation-rollout.jsonl'
    @{ type = 'session_meta'; payload = @{ id = $batch } } | ConvertTo-Json -Compress | Set-Content -LiteralPath $rollout
    foreach ($name in @('alpha', 'beta')) {
        $startAgent = New-BaseEvent $batch 't3' 'PreToolUse'
        $startAgent.transcript_path = $rollout
        $startAgent.tool_name = if ($name -eq 'alpha') { 'spawn_agent' } else { 'Agent' }
        $startAgent.tool_input = @{ task_name = $name }
        $startAgent.tool_use_id = "call-$name"
        Assert-True ($null -eq (Invoke-HookCase $startAgent)) "Approved assignment $name must start while other assignments are pending."
        Write-DelegationActivity $rollout $batch $name "child-$name" "call-$name" 'started' ([DateTimeOffset]::UtcNow.ToString('o'))
        $ack = $startAgent.Clone()
        $ack.hook_event_name = 'PostToolUse'
        $ack.tool_response = (@{ task_name = "/root/$name" } | ConvertTo-Json -Compress)
        $null = Invoke-HookCase $ack
    }
    $steer = $startAgent.Clone()
    $steer.tool_name = 'send_message'; $steer.tool_input = @{ target = 'alpha'; message = 'Check the existing fixture first.' }; $steer.tool_use_id = 'steer-alpha'
    Assert-True ($null -eq (Invoke-HookCase $steer)) 'The parent may steer an approved native child while both assignments are pending.'
    $contain = $startAgent.Clone()
    $contain.tool_name = 'interrupt_agent'; $contain.tool_input = @{ target = '/root/beta' }; $contain.tool_use_id = 'contain-beta'
    Assert-True ($null -eq (Invoke-HookCase $contain)) 'The parent may contain an approved native child by its exact recorded path.'
    $outside = $contain.Clone()
    $outside.tool_input = @{ target = '/another-parent/beta' }; $outside.tool_use_id = 'contain-outside'
    Assert-True ((Invoke-HookCase $outside).hookSpecificOutput.permissionDecision -eq 'deny') 'A child path with the same basename cannot resolve outside the approved launch.'
    $childSteer = $steer.Clone()
    $childSteer.agent_id = 'child-beta'; $childSteer.tool_use_id = 'child-steer'
    Assert-True ((Invoke-HookCase $childSteer).hookSpecificOutput.permissionDecision -eq 'deny') 'A child cannot use parent coordination authority for another assignment.'
    $followup = $steer.Clone()
    $followup.tool_name = 'followup_task'; $followup.tool_use_id = 'followup-before-verification'
    Assert-True ((Invoke-HookCase $followup).hookSpecificOutput.permissionDecision -eq 'deny') 'Followup keeps the existing pending handoff gate.'
    $extraAgent = $startAgent.Clone()
    $extraAgent.tool_input = @{ task_name = 'gamma' }; $extraAgent.tool_use_id = 'call-gamma'
    Assert-True ((Invoke-HookCase $extraAgent).hookSpecificOutput.permissionDecision -eq 'deny') 'An unapproved name must be denied after both approved assignments start.'
    $extraAgent.tool_input = @{ task_name = 'beta' }; $extraAgent.tool_use_id = 'call-beta-again'
    Assert-True ((Invoke-HookCase $extraAgent).hookSpecificOutput.permissionDecision -eq 'deny') 'A named approval authorizes one launch.'
    $batchRead = $parentRead.Clone()
    $batchRead.session_id = $batch; $batchRead.turn_id = 't3'; $batchRead.transcript_path = $rollout; $batchRead.tool_use_id = 'read-before-completion'
    $batchWrite = $delegationWrite.Clone()
    $batchWrite.session_id = $batch; $batchWrite.turn_id = 't3'; $batchWrite.transcript_path = $rollout
    $verifyAlpha = @('-Action', 'VerifyDelegation', '-DelegationTaskName', 'alpha', '-DelegationEvidence', 'Parent inspected alpha.')
    $verifyBeta = @('-Action', 'VerifyDelegation', '-DelegationTaskName', 'beta', '-DelegationEvidence', 'Parent inspected beta.')
    Invoke-DelegationCheck $batchRead
    $null = Invoke-StateCase $batch $verifyAlpha -ExpectFailure
    $null = Invoke-StateCase $batch $verifyBeta -ExpectFailure
    $delayedRead = $batchRead.Clone()
    $delayedRead.tool_use_id = 'read-started-before-completion'
    Start-DelegationCheck $delayedRead
    $candidateTime = [DateTimeOffset]::UtcNow.ToString('o')
    Write-DelegationActivity $rollout 'another-parent' 'alpha' 'child-alpha' 'wrong-parent' 'completed' $candidateTime
    Write-DelegationActivity $rollout $batch 'unrelated' 'child-unrelated' 'wrong-child' 'completed' $candidateTime
    Write-DelegationActivity $rollout $batch 'alpha' 'child-alpha' 'failed-alpha' 'failed' $candidateTime
    Write-DelegationActivity $rollout $batch 'beta' 'child-beta' 'completed-beta' 'completed' $candidateTime
    $null = Invoke-StateCase $batch $verifyBeta -ExpectFailure
    $null = Invoke-HookCase $batchRead
    $null = Invoke-StateCase $batch $verifyBeta -ExpectFailure
    $null = Invoke-HookCase $delayedRead
    $null = Invoke-StateCase $batch $verifyBeta -ExpectFailure
    $childRead = $batchRead.Clone()
    $childRead.agent_id = 'child-beta'; $childRead.tool_use_id = 'read-from-child'
    Invoke-DelegationCheck $childRead
    $null = Invoke-StateCase $batch $verifyBeta -ExpectFailure
    $batchRead.tool_use_id = 'read-after-beta'
    Invoke-DelegationCheck $batchRead
    $null = Invoke-StateCase $batch $verifyAlpha -ExpectFailure
    $null = Invoke-StateCase $batch $verifyBeta
    Assert-True ((Invoke-HookCase $batchWrite).hookSpecificOutput.permissionDecision -eq 'deny') 'One verified assignment cannot unlock parent mutation while alpha is pending.'
    Write-DelegationActivity $rollout $batch 'alpha' 'child-alpha' 'completed-alpha' 'completed' ([DateTimeOffset]::UtcNow.ToString('o'))
    $batchRead.tool_use_id = 'read-after-alpha'
    Invoke-DelegationCheck $batchRead
    $null = Invoke-StateCase $batch $verifyAlpha
    Write-DelegationActivity $rollout $batch 'beta' 'child-beta' 'completed-beta' 'completed' $candidateTime
    Assert-True ($null -eq (Invoke-HookCase $batchWrite)) 'All assignments were verified, and an exact duplicate must preserve verification.'
    Write-DelegationActivity $rollout $batch 'beta' 'child-beta' 'interacted-beta' 'interacted' ([DateTimeOffset]::UtcNow.ToString('o'))
    Write-DelegationActivity $rollout $batch 'beta' 'child-beta' 'completed-beta' 'completed' $candidateTime
    Assert-True ((Invoke-HookCase $batchWrite).hookSpecificOutput.permissionDecision -eq 'deny') 'An interaction invalidates the previous handoff despite a replay of its completion.'
    $null = Invoke-StateCase $batch $verifyBeta -ExpectFailure
    Write-DelegationActivity $rollout $batch 'beta' 'child-beta' 'completed-beta-followup' 'completed' ([DateTimeOffset]::UtcNow.ToString('o'))
    $null = Invoke-StateCase $batch $verifyBeta -ExpectFailure
    $foreignRead = $batchRead.Clone()
    $foreignRead.transcript_path = $singletonRollout; $foreignRead.tool_use_id = 'read-with-wrong-rollout'
    Invoke-DelegationCheck $foreignRead
    $null = Invoke-StateCase $batch $verifyBeta -ExpectFailure
    $batchRead.tool_use_id = 'read-after-followup'
    Invoke-DelegationCheck $batchRead
    $soundRollout = Get-Content -LiteralPath $rollout -Raw
    '{"type":"event_msg","item":"SubAgentActivity",' | Add-Content -LiteralPath $rollout
    $null = Invoke-StateCase $batch $verifyBeta -ExpectFailure
    $soundRollout | Set-Content -LiteralPath $rollout -NoNewline
    $null = Invoke-StateCase $batch $verifyBeta
    Assert-True ($null -eq (Invoke-HookCase $batchWrite)) 'The latest handoff and a new parent check unlock mutation.'

    $batchPrompt.turn_id = 't4'; $batchPrompt.prompt = 'Use subagent gamma for a new bounded review.'
    $null = Invoke-HookCase $batchPrompt
    $null = Invoke-StateCase $batch @('-Action', 'ConfirmContext', '-ContextDisposition', 'unchanged', '-ContextNote', 'The user approved a fresh named assignment.')
    $null = Invoke-StateCase $batch @('-Action', 'AuthorizeDelegation', '-DelegationAssignmentsJson', '[{"taskName":"beta","scope":"other.txt","outcome":"Reuse the name"}]') -ExpectFailure
    $null = Invoke-StateCase $batch @('-Action', 'AuthorizeDelegation', '-DelegationAssignmentsJson', '[{"taskName":"gamma","scope":"gamma.txt","outcome":"Inspect gamma"}]')
    $startGamma = $startAgent.Clone()
    $startGamma.turn_id = 't4'; $startGamma.tool_input = @{ task_name = 'gamma' }
    Assert-True ((Invoke-HookCase $startGamma).hookSpecificOutput.permissionDecision -eq 'deny') 'A new assignment cannot reuse an existing launch ID.'
    $batchWrite.turn_id = 't4'
    Write-DelegationActivity $rollout $batch 'beta' 'child-beta' 'interacted-beta-again' 'interacted' ([DateTimeOffset]::UtcNow.ToString('o'))
    Assert-True ((Invoke-HookCase $batchWrite).hookSpecificOutput.permissionDecision -eq 'deny') 'A new grant preserves the verification requirements of retained children.'
    $null = Invoke-StateCase $batch $verifyBeta -ExpectFailure
    Write-DelegationActivity $rollout $batch 'beta' 'child-beta' 'completed-beta-retained' 'completed' ([DateTimeOffset]::UtcNow.ToString('o'))
    $batchRead.turn_id = 't4'; $batchRead.tool_use_id = 'read-after-retained-child'
    Invoke-DelegationCheck $batchRead
    $null = Invoke-StateCase $batch $verifyBeta
    $batchPrompt.turn_id = 't5'; $batchPrompt.prompt = 'Show status. Do not use subagents.'
    $null = Invoke-HookCase $batchPrompt
    $null = Invoke-StateCase $batch @('-Action', 'ConfirmContext', '-ContextDisposition', 'status-only', '-ContextNote', 'This prompt explicitly withholds delegation.')
    $startGamma.turn_id = 't5'; $startGamma.tool_use_id = 'call-gamma-after-user-prompt'
    Assert-True ((Invoke-HookCase $startGamma).hookSpecificOutput.permissionDecision -eq 'deny') 'An unrelated prompt revokes unused launch grants.'
    $null = Invoke-StateCase $batch @('-Action', 'AuthorizeDelegation', '-DelegationOutcome', 'Inspect another file', '-DelegationScope', $workspace) -ExpectFailure

    $dirtyGuard = 'contract-dirty-guard'
    Initialize-ClarifiedSession $dirtyGuard
    $null = Invoke-StateCase $dirtyGuard @(
        '-Action', 'StartTask', '-Outcome', 'Safe non-Git edit', '-Scope', $workspace,
        '-Mode', 'local-change', '-Risk', 'medium', '-CompletionPolicy', 'deliver-current-state',
        '-Workflow', 'none', '-DoneWhen', 'file changed'
    )
    $dirtyWrite = New-BaseEvent $dirtyGuard 't2' 'PreToolUse'; $dirtyWrite.tool_name = 'apply_patch'; $dirtyWrite.tool_input = $preWrite.tool_input; $dirtyWrite.tool_use_id = 'dirty-write'
    Assert-True ((Invoke-HookCase $dirtyWrite).hookSpecificOutput.permissionDecision -eq 'deny') 'Non-Git writes must fail closed without explicit AllowDirty.'

    $actionGuard = 'contract-actions'
    Initialize-ClarifiedSession $actionGuard
    $null = Invoke-StateCase $actionGuard @(
        '-Action', 'StartTask', '-Outcome', 'Read and validate only', '-Scope', $workspace,
        '-Mode', 'local-change', '-Risk', 'medium', '-CompletionPolicy', 'deliver-current-state',
        '-Workflow', 'none', '-DoneWhen', 'report produced', '-AllowedActions', 'read~~validate', '-AllowDirty'
    )
    $actionWrite = New-BaseEvent $actionGuard 't2' 'PreToolUse'; $actionWrite.tool_name = 'apply_patch'; $actionWrite.tool_input = $preWrite.tool_input; $actionWrite.tool_use_id = 'action-write'
    Assert-True ((Invoke-HookCase $actionWrite).hookSpecificOutput.permissionDecision -eq 'deny') 'AllowedActions must mechanically block an unauthorized write.'
    $getOrCreate = New-BaseEvent $actionGuard 't2' 'PreToolUse'; $getOrCreate.tool_name = 'mcp__crm__get_or_create_customer'; $getOrCreate.tool_input = @{ id = '42' }; $getOrCreate.tool_use_id = 'get-or-create'
    Assert-True ((Invoke-HookCase $getOrCreate).hookSpecificOutput.permissionDecision -eq 'deny') 'get_or_create must be classified as an external write, not a read.'
    $ghApiRead = New-BaseEvent $actionGuard 't2' 'PreToolUse'; $ghApiRead.tool_name = 'Bash'; $ghApiRead.tool_input = @{ command = 'gh api repos/o/r/pulls/1'; workdir = $workspace }; $ghApiRead.tool_use_id = 'gh-api-read'
    Assert-True ($null -eq (Invoke-HookCase $ghApiRead)) 'Default GET gh api calls must remain readable.'
    $ghApiWrite = New-BaseEvent $actionGuard 't2' 'PreToolUse'; $ghApiWrite.tool_name = 'Bash'; $ghApiWrite.tool_input = @{ command = 'gh api repos/o/r/issues/1 -X PATCH -f title=changed'; workdir = $workspace }; $ghApiWrite.tool_use_id = 'gh-api-write'
    Assert-True ((Invoke-HookCase $ghApiWrite).hookSpecificOutput.permissionDecision -eq 'deny') 'Mutating gh api calls must not be misclassified as reads.'

    $shellGuard = 'contract-shell-classification'
    Initialize-ClarifiedSession $shellGuard
    $null = Invoke-StateCase $shellGuard @(
        '-Action', 'StartTask', '-Outcome', 'Allow execution but block unscoped mutations', '-Scope', $workspace,
        '-Mode', 'local-change', '-Risk', 'medium', '-CompletionPolicy', 'deliver-current-state',
        '-Workflow', 'none', '-DoneWhen', 'classification enforced', '-AllowedActions', 'read~~write~~execute~~validate', '-AllowDirty'
    )
    $unknownShell = New-BaseEvent $shellGuard 't2' 'PreToolUse'; $unknownShell.tool_name = 'Bash'; $unknownShell.tool_input = @{ command = 'python3 -c ''open("/tmp/out", "w").write("escaped")'''; workdir = $workspace }; $unknownShell.tool_use_id = 'unknown-python-write'
    $unknownDecision = Invoke-HookCase $unknownShell
    Assert-True ($unknownDecision.hookSpecificOutput.permissionDecisionReason -match 'unscoped-shell') 'An unclassified shell command must fail closed instead of inheriting scoped execute authority.'
    $unscopedGuard = 'contract-explicit-unscoped-shell'
    Initialize-ClarifiedSession $unscopedGuard
    $unscopedArgs = @(
        '-Action', 'StartTask', '-Outcome', 'Run one explicitly authorized specialist CLI', '-Scope', $workspace,
        '-Mode', 'local-change', '-Risk', 'medium', '-CompletionPolicy', 'deliver-current-state',
        '-Workflow', 'none', '-DoneWhen', 'CLI inspected', '-AllowedActions', 'read~~unscoped-shell', '-AllowDirty'
    )
    $null = Invoke-StateCase $unscopedGuard $unscopedArgs -ExpectFailure
    $null = Invoke-StateCase $unscopedGuard @($unscopedArgs | ForEach-Object { if ($_ -eq 'medium') { 'high' } else { $_ } })
    $explicitUnscoped = New-BaseEvent $unscopedGuard 't2' 'PreToolUse'; $explicitUnscoped.tool_name = 'Bash'; $explicitUnscoped.tool_input = @{ command = 'specialist-cli --version'; workdir = $workspace }; $explicitUnscoped.tool_use_id = 'explicit-unscoped-shell'
    Assert-True ($null -eq (Invoke-HookCase $explicitUnscoped)) 'A high-risk Task Lock may explicitly authorize a necessary unclassified specialist CLI.'
    $explicitUnscopedPost = New-BaseEvent $unscopedGuard 't2' 'PostToolUse'; $explicitUnscopedPost.tool_name = 'Bash'; $explicitUnscopedPost.tool_input = $explicitUnscoped.tool_input; $explicitUnscopedPost.tool_response = @{ exit_code = 0 }; $explicitUnscopedPost.tool_use_id = 'explicit-unscoped-shell'
    $null = Invoke-HookCase $explicitUnscopedPost
    $unscopedState = Invoke-StateCase $unscopedGuard @('-Action', 'ShowStatus')
    Assert-True ([int]$unscopedState.tools.writes -eq 1 -and $unscopedState.lastWriteToolUseId -eq 'explicit-unscoped-shell') 'Every unscoped shell execution must conservatively invalidate content gates as a potential write.'
    foreach ($case in @(
        @{ id = 'rm'; command = 'rm result.txt' },
        @{ id = 'mv'; command = 'mv old.txt new.txt' },
        @{ id = 'cp'; command = 'cp source.txt copy.txt' },
        @{ id = 'mkdir'; command = 'mkdir output' },
        @{ id = 'touch'; command = 'touch created.txt' },
        @{ id = 'sed'; command = 'sed -i.bak s/old/new/ result.txt' }
    )) {
        $event = New-BaseEvent $shellGuard 't2' 'PreToolUse'
        $event.tool_name = 'Bash'; $event.tool_input = @{ command = $case.command; workdir = $workspace }; $event.tool_use_id = "posix-$($case.id)"
        Assert-True ((Invoke-HookCase $event).hookSpecificOutput.permissionDecision -eq 'deny') "POSIX mutation '$($case.command)' must not fall through as execute."
    }
    $curlData = New-BaseEvent $shellGuard 't2' 'PreToolUse'; $curlData.tool_name = 'Bash'; $curlData.tool_input = @{ command = "curl -d '{}' https://api.example/items"; workdir = $workspace }; $curlData.tool_use_id = 'curl-data'
    Assert-True ((Invoke-HookCase $curlData).hookSpecificOutput.permissionDecision -eq 'deny') 'curl -d must be classified as an external write.'
    $curlJson = New-BaseEvent $shellGuard 't2' 'PreToolUse'; $curlJson.tool_name = 'Bash'; $curlJson.tool_input = @{ command = 'curl --json @body.json https://api.example/items'; workdir = $workspace }; $curlJson.tool_use_id = 'curl-json'
    Assert-True ((Invoke-HookCase $curlJson).hookSpecificOutput.permissionDecision -eq 'deny') 'curl --json must be classified as an external write.'
    $curlAttachedMethod = New-BaseEvent $shellGuard 't2' 'PreToolUse'; $curlAttachedMethod.tool_name = 'Bash'; $curlAttachedMethod.tool_input = @{ command = 'curl -XPOST https://api.example/items'; workdir = $workspace }; $curlAttachedMethod.tool_use_id = 'curl-attached-method'
    Assert-True ((Invoke-HookCase $curlAttachedMethod).hookSpecificOutput.permissionDecision -eq 'deny') 'curl -XPOST must be classified as an external write.'
    $curlHead = New-BaseEvent $shellGuard 't2' 'PreToolUse'; $curlHead.tool_name = 'Bash'; $curlHead.tool_input = @{ command = 'curl -I https://api.example/items'; workdir = $workspace }; $curlHead.tool_use_id = 'curl-head'
    Assert-True ($null -eq (Invoke-HookCase $curlHead)) 'A curl header read without data or a mutating method must remain executable.'
    $ghFieldWrite = New-BaseEvent $shellGuard 't2' 'PreToolUse'; $ghFieldWrite.tool_name = 'Bash'; $ghFieldWrite.tool_input = @{ command = 'gh api repos/o/r/issues/1/comments -f body=hello'; workdir = $workspace }; $ghFieldWrite.tool_use_id = 'gh-field-write'
    Assert-True ((Invoke-HookCase $ghFieldWrite).hookSpecificOutput.permissionDecision -eq 'deny') 'gh api fields without explicit GET must be classified as an external write.'
    $ghFieldRead = New-BaseEvent $shellGuard 't2' 'PreToolUse'; $ghFieldRead.tool_name = 'Bash'; $ghFieldRead.tool_input = @{ command = 'gh api repos/o/r/issues/1 --method GET -f per_page=1'; workdir = $workspace }; $ghFieldRead.tool_use_id = 'gh-field-get'
    Assert-True ($null -eq (Invoke-HookCase $ghFieldRead)) 'gh api fields with explicit GET must remain readable.'
    foreach ($case in @(
        @{ id = 'irm-post'; command = 'irm https://api.example/items -Method POST' },
        @{ id = 'iwr-patch'; command = 'iwr https://api.example/items/1 -Method PATCH' }
    )) {
        $event = New-BaseEvent $shellGuard 't2' 'PreToolUse'; $event.tool_name = 'Bash'; $event.tool_input = @{ command = $case.command; workdir = $workspace }; $event.tool_use_id = $case.id
        Assert-True ((Invoke-HookCase $event).hookSpecificOutput.permissionDecision -eq 'deny') "PowerShell REST alias mutation '$($case.command)' must require a typed production wrapper."
    }
    foreach ($case in @(
        @{ id = 'kubectl-create'; command = 'kubectl -n prod create -f deployment.yaml' },
        @{ id = 'kubectl-scale'; command = 'kubectl --context prod scale deployment/app --replicas=0' }
    )) {
        $event = New-BaseEvent $shellGuard 't2' 'PreToolUse'; $event.tool_name = 'Bash'; $event.tool_input = @{ command = $case.command; workdir = $workspace }; $event.tool_use_id = $case.id
        Assert-True ((Invoke-HookCase $event).hookSpecificOutput.permissionDecision -eq 'deny') "Mutating Kubernetes command '$($case.command)' must be classified as production shell."
    }
    $kubectlRead = New-BaseEvent $shellGuard 't2' 'PreToolUse'; $kubectlRead.tool_name = 'Bash'; $kubectlRead.tool_input = @{ command = 'kubectl --context=prod get pods'; workdir = $workspace }; $kubectlRead.tool_use_id = 'kubectl-get'
    Assert-True ($null -eq (Invoke-HookCase $kubectlRead)) 'A recognized read-only kubectl command must remain executable.'
    foreach ($case in @(
        @{ id = 'reset-hard'; command = 'git reset --hard HEAD' },
        @{ id = 'clean-force'; command = 'git clean -fd' }
    )) {
        $event = New-BaseEvent $shellGuard 't2' 'PreToolUse'; $event.tool_name = 'Bash'; $event.tool_input = @{ command = $case.command; workdir = $workspace }; $event.tool_use_id = $case.id
        Assert-True ((Invoke-HookCase $event).hookSpecificOutput.permissionDecision -eq 'deny') "Destructive Git command '$($case.command)' must be denied."
    }
    foreach ($case in @(
        @{ id = 'gh-release-create'; command = 'gh release create v1.2.3' },
        @{ id = 'gh-workflow-run'; command = 'gh workflow run deploy.yml' },
        @{ id = 'gh-secret-set'; command = 'gh secret set TOKEN' }
    )) {
        $event = New-BaseEvent $shellGuard 't2' 'PreToolUse'; $event.tool_name = 'Bash'; $event.tool_input = @{ command = $case.command; workdir = $workspace }; $event.tool_use_id = $case.id
        Assert-True ((Invoke-HookCase $event).hookSpecificOutput.permissionDecision -eq 'deny') "Non-PR GitHub mutation '$($case.command)' must require production authorization."
    }
    $updateBranchOutsidePr = New-BaseEvent $shellGuard 't2' 'PreToolUse'; $updateBranchOutsidePr.tool_name = 'Bash'; $updateBranchOutsidePr.tool_input = @{ command = 'gh pr update-branch 23'; workdir = $workspace }; $updateBranchOutsidePr.tool_use_id = 'gh-pr-update-branch-outside-pr'
    Assert-True ((Invoke-HookCase $updateBranchOutsidePr).hookSpecificOutput.permissionDecision -eq 'deny') 'gh pr update-branch must not run outside a PR Task Lock.'
    $readThenWrite = New-BaseEvent $shellGuard 't2' 'PreToolUse'; $readThenWrite.tool_name = 'Bash'; $readThenWrite.tool_input = @{ command = 'Get-Content result.txt; gh release create v1.2.3'; workdir = $workspace }; $readThenWrite.tool_use_id = 'read-then-write-chain'
    Assert-True ((Invoke-HookCase $readThenWrite).hookSpecificOutput.permissionDecision -eq 'deny') 'A command starting as a read must not hide a chained mutation.'

    $freshness = 'contract-freshness'
    Initialize-ClarifiedSession $freshness
    $null = Invoke-StateCase $freshness @(
        '-Action', 'StartTask', '-Outcome', 'Fresh evidence after final write', '-Scope', $workspace,
        '-Mode', 'local-change', '-Risk', 'medium', '-CompletionPolicy', 'deliver-current-state',
        '-Workflow', 'none', '-DoneWhen', 'file changed~~tests pass', '-AllowDirty'
    )
    $freshWrite = New-BaseEvent $freshness 't2' 'PostToolUse'; $freshWrite.tool_name = 'apply_patch'; $freshWrite.tool_input = $preWrite.tool_input; $freshWrite.tool_response = @{ success = $true }; $freshWrite.tool_use_id = 'fresh-write-1'
    $null = Invoke-HookCase $freshWrite
    $freshWriteState = Invoke-StateCase $freshness @('-Action', 'ShowStatus')
    Assert-True ($freshWriteState.lastTool.observedAt -eq $freshWriteState.lastWriteAt) 'One write event must use one timestamp for tool evidence and freshness.'
    Assert-True ($freshWriteState.lastTool.toolSequence -eq $freshWriteState.lastWriteToolSequence) 'One write event must use one monotonic tool sequence for evidence ordering.'
    $null = Invoke-StateCase $freshness @('-Action', 'AddEvidence', '-CriterionId', 'C1', '-Validator', 'patch', '-EvidenceStatus', 'passed', '-Subject', 'file', '-ExpectedToolName', 'apply_patch')
    $null = Invoke-StateCase $freshness @('-Action', 'AddEvidence', '-CriterionId', 'C2', '-Validator', 'write-is-not-validation', '-EvidenceStatus', 'passed', '-Subject', 'suite', '-ExpectedToolName', 'apply_patch')
    $null = Invoke-StateCase $freshness @('-Action', 'SetGate', '-Gate', 'acceptance', '-GateStatus', 'passed') -ExpectFailure
    $freshTest = New-BaseEvent $freshness 't2' 'PostToolUse'; $freshTest.tool_name = 'Bash'; $freshTest.tool_input = @{ command = '.\tests\run-contract-tests.ps1'; workdir = $workspace }; $freshTest.tool_response = @{ exit_code = 0 }; $freshTest.tool_use_id = 'fresh-test-1'
    $null = Invoke-HookCase $freshTest
    $freshValidationState = Invoke-StateCase $freshness @('-Action', 'ShowStatus')
    Assert-True ($freshValidationState.lastTool.toolSequence -gt $freshValidationState.lastWriteToolSequence) 'A post-write validator must have a later monotonic tool sequence.'
    $null = Invoke-StateCase $freshness @('-Action', 'AddEvidence', '-CriterionId', 'C1', '-Validator', 'post-write-inspection', '-EvidenceStatus', 'passed', '-Subject', 'file', '-ExpectedToolName', 'Bash')
    $null = Invoke-StateCase $freshness @('-Action', 'AddEvidence', '-CriterionId', 'C2', '-Validator', 'test', '-EvidenceStatus', 'passed', '-Subject', 'suite', '-ExpectedToolName', 'Bash')
    $null = Invoke-StateCase $freshness @('-Action', 'SetGate', '-Gate', 'acceptance', '-GateStatus', 'passed')
    $freshWrite.tool_use_id = 'fresh-write-2'; $null = Invoke-HookCase $freshWrite
    $null = Invoke-StateCase $freshness @('-Action', 'SetGate', '-Gate', 'acceptance', '-GateStatus', 'passed') -ExpectFailure

    $recovery = 'contract-write-recovery'
    Initialize-ClarifiedSession $recovery
    $null = Invoke-StateCase $recovery @(
        '-Action', 'StartTask', '-Outcome', 'Recover from failed write', '-Scope', $workspace,
        '-Mode', 'local-change', '-Risk', 'medium', '-CompletionPolicy', 'deliver-current-state',
        '-Workflow', 'none', '-DoneWhen', 'write recovered', '-AllowDirty'
    )
    $failedWrite = New-BaseEvent $recovery 't2' 'PostToolUse'; $failedWrite.tool_name = 'apply_patch'; $failedWrite.tool_input = $preWrite.tool_input; $failedWrite.tool_response = @{ success = $false }; $failedWrite.tool_use_id = 'failed-write'
    $null = Invoke-HookCase $failedWrite
    $retryWrite = New-BaseEvent $recovery 't2' 'PreToolUse'; $retryWrite.tool_name = 'apply_patch'; $retryWrite.tool_input = $preWrite.tool_input; $retryWrite.tool_use_id = 'retry-write'
    Assert-True ((Invoke-HookCase $retryWrite).hookSpecificOutput.permissionDecision -eq 'deny') 'A failed write must block another mutation.'
    $recoveryRead = New-BaseEvent $recovery 't2' 'PostToolUse'; $recoveryRead.tool_name = 'Bash'; $recoveryRead.tool_input = @{ command = 'Get-Content result.txt'; workdir = $workspace }; $recoveryRead.tool_response = @{ exit_code = 0 }; $recoveryRead.tool_use_id = 'recovery-read'
    $null = Invoke-HookCase $recoveryRead
    $null = Invoke-StateCase $recovery @('-Action', 'AcknowledgeWriteRecovery', '-Reason', 'Parent inspected the current file state after failure.')
    Assert-True ($null -eq (Invoke-HookCase $retryWrite)) 'Mutation may resume after explicit recovery evidence.'

    $prFlow = 'contract-feature-pr'
    Initialize-ClarifiedSession $prFlow
    $null = Invoke-StateCase $prFlow @(
        '-Action', 'StartTask', '-Outcome', 'Invalid feature task without a stage', '-Scope', $workspace,
        '-Mode', 'pr', '-Risk', 'medium', '-CompletionPolicy', 'wait-for-required-gates',
        '-Workflow', 'feature', '-DoneWhen', 'must fail', '-AllowDirty'
    ) -ExpectFailure
    $planFile = Join-Path $workspace 'docs/plan-feature.md'
    $prTask = Invoke-StateCase $prFlow @(
        '-Action', 'StartTask', '-Outcome', 'Publish and review a planning-only feature PR', '-Scope', $workspace,
        '-WriteScope', $planFile, '-Mode', 'pr', '-Risk', 'medium', '-CompletionPolicy', 'wait-for-required-gates',
        '-Workflow', 'feature', '-WorkflowStage', 'planning', '-PrePublishWhen', 'plan validated',
        '-DoneWhen', 'planning PR published and reviewed', '-AllowDirty'
    )
    Assert-True ($prTask.task.workflowId -eq 'feature') 'Feature Task Lock must preserve the selected project workflow.'
    Assert-True ($prTask.task.workflowStage -eq 'planning') 'Feature Task Lock must record its workflow stage.'
    Assert-True ($prTask.gates.publish -eq 'pending') 'PR Task Lock must start with a pending publish gate.'
    $null = Invoke-StateCase $prFlow @('-Action', 'SetGate', '-Gate', 'workflow', '-GateStatus', 'passed')

    $wrongPlanWrite = New-BaseEvent $prFlow 't2' 'PreToolUse'; $wrongPlanWrite.tool_name = 'apply_patch'; $wrongPlanWrite.tool_input = $preWrite.tool_input; $wrongPlanWrite.tool_use_id = 'wrong-plan-write'
    Assert-True ((Invoke-HookCase $wrongPlanWrite).hookSpecificOutput.permissionDecision -eq 'deny') 'Planning write scope must block production-code or unrelated file edits.'
    $planPatch = New-BaseEvent $prFlow 't2' 'PreToolUse'; $planPatch.tool_name = 'apply_patch'; $planPatch.tool_input = @{ patch = "*** Begin Patch`n*** Add File: docs/plan-feature.md`n+# Plan`n*** End Patch"; workdir = $workspace }; $planPatch.tool_use_id = 'plan-write'
    Assert-True ($null -eq (Invoke-HookCase $planPatch)) 'Planning write scope must allow the exact plan document.'
    $planPost = New-BaseEvent $prFlow 't2' 'PostToolUse'; $planPost.tool_name = 'apply_patch'; $planPost.tool_input = $planPatch.tool_input; $planPost.tool_response = @{ success = $true }; $planPost.tool_use_id = 'plan-write'
    $null = Invoke-HookCase $planPost
    $null = Invoke-StateCase $prFlow @('-Action', 'AddEvidence', '-CriterionId', 'P1', '-Validator', 'plan-review', '-EvidenceStatus', 'passed', '-Subject', $planFile, '-ExpectedToolName', 'apply_patch')
    $planReview = New-BaseEvent $prFlow 't2' 'PostToolUse'; $planReview.tool_name = 'Bash'; $planReview.tool_input = @{ command = 'Get-Content docs/plan-feature.md'; workdir = $workspace }; $planReview.tool_response = @{ exit_code = 0 }; $planReview.tool_use_id = 'plan-review'
    $null = Invoke-HookCase $planReview
    $null = Invoke-StateCase $prFlow @('-Action', 'AddEvidence', '-CriterionId', 'P1', '-Validator', 'plan-review', '-EvidenceStatus', 'passed', '-Subject', $planFile, '-ExpectedToolName', 'Bash')
    $null = Invoke-StateCase $prFlow @('-Action', 'SetGate', '-Gate', 'publish', '-GateStatus', 'passed')
    $null = Invoke-StateCase $prFlow @('-Action', 'SetGate', '-Gate', 'selfReview', '-GateStatus', 'passed')

    $gitAdd = New-BaseEvent $prFlow 't2' 'PreToolUse'; $gitAdd.tool_name = 'Bash'; $gitAdd.tool_input = @{ command = 'git add docs/plan-feature.md'; workdir = $workspace }; $gitAdd.tool_use_id = 'git-add'
    Assert-True ($null -eq (Invoke-HookCase $gitAdd)) 'git add must be allowed after pre-publish gates.'
    $gitAddChmod = New-BaseEvent $prFlow 't2' 'PreToolUse'; $gitAddChmod.tool_name = 'Bash'; $gitAddChmod.tool_input = @{ command = 'git add --chmod=+x -- docs/plan-feature.md'; workdir = $workspace }; $gitAddChmod.tool_use_id = 'git-add-chmod'
    Assert-True ($null -eq (Invoke-HookCase $gitAddChmod)) 'Explicit git add may safely set an executable bit on an exact in-scope file.'
    foreach ($case in @(
        @{ id = 'git-add-dot'; command = 'git add .' },
        @{ id = 'git-add-directory'; command = 'git add docs' },
        @{ id = 'git-add-outside'; command = 'git add ../outside.txt' },
        @{ id = 'git-add-chain'; command = 'git add docs/plan-feature.md; git add ../outside.txt' }
    )) {
        $event = New-BaseEvent $prFlow 't2' 'PreToolUse'; $event.tool_name = 'Bash'; $event.tool_input = @{ command = $case.command; workdir = $workspace }; $event.tool_use_id = $case.id
        Assert-True ((Invoke-HookCase $event).hookSpecificOutput.permissionDecision -eq 'deny') "Unscoped staging command '$($case.command)' must be denied."
    }
    $directoryStage = New-BaseEvent $prFlow 't2' 'PreToolUse'; $directoryStage.tool_name = 'Bash'; $directoryStage.tool_input = @{ command = 'git add docs'; workdir = $workspace }; $directoryStage.tool_use_id = 'git-add-directory-reason'
    Assert-True ((Invoke-HookCase $directoryStage).hookSpecificOutput.permissionDecisionReason -match 'explicit, non-glob') 'An existing directory pathspec must fail parsing instead of being accepted under a broad write scope.'
    $gitAddPost = New-BaseEvent $prFlow 't2' 'PostToolUse'; $gitAddPost.tool_name = 'Bash'; $gitAddPost.tool_input = $gitAdd.tool_input; $gitAddPost.tool_response = @{ exit_code = 0 }; $gitAddPost.tool_use_id = 'git-add'
    $null = Invoke-HookCase $gitAddPost
    $commit = New-BaseEvent $prFlow 't2' 'PreToolUse'; $commit.tool_name = 'Bash'; $commit.tool_input = @{ command = 'git commit -m plan'; workdir = $workspace }; $commit.tool_use_id = 'git-commit'
    foreach ($case in @(
        @{ id = 'commit-all'; command = 'git commit -a -m plan' },
        @{ id = 'commit-amend'; command = 'git commit --amend -m plan' },
        @{ id = 'commit-pathspec'; command = 'git commit -m plan ../outside.txt' }
    )) {
        $event = New-BaseEvent $prFlow 't2' 'PreToolUse'; $event.tool_name = 'Bash'; $event.tool_input = @{ command = $case.command; workdir = $workspace }; $event.tool_use_id = $case.id
        Assert-True ((Invoke-HookCase $event).hookSpecificOutput.permissionDecision -eq 'deny') "Unscoped commit form '$($case.command)' must be denied."
    }
    $env:FIRST_PASS_QUALITY_TEST_STAGED_FILES = Join-Path $workspace 'unrelated.txt'
    Assert-True ((Invoke-HookCase $commit).hookSpecificOutput.permissionDecision -eq 'deny') 'Commit must reject a staged file outside WriteScope.'
    $env:FIRST_PASS_QUALITY_TEST_STAGED_FILES = $planFile
    try {
        Assert-True ($null -eq (Invoke-HookCase $commit)) 'A successful scoped git add must not invalidate publish evidence before commit.'
    } finally {
        Remove-Item Env:FIRST_PASS_QUALITY_TEST_STAGED_FILES -ErrorAction SilentlyContinue
    }
    $commitPost = New-BaseEvent $prFlow 't2' 'PostToolUse'; $commitPost.tool_name = 'Bash'; $commitPost.tool_input = $commit.tool_input; $commitPost.tool_response = @{ exit_code = 0 }; $commitPost.tool_use_id = 'git-commit'
    $null = Invoke-HookCase $commitPost
    $push = New-BaseEvent $prFlow 't2' 'PreToolUse'; $push.tool_name = 'Bash'; $push.tool_input = @{ command = 'git push -u origin feature/example'; workdir = $workspace }; $push.tool_use_id = 'git-push'
    $env:FIRST_PASS_QUALITY_TEST_BRANCH = 'feature/example'
    try {
        Assert-True ($null -eq (Invoke-HookCase $push)) 'A successful commit must not invalidate publish evidence before a same-branch push.'
        foreach ($case in @(
            @{ id = 'head-only-push'; command = 'git push origin HEAD' },
            @{ id = 'head-full-current-push'; command = 'git push origin HEAD:refs/heads/feature/example' }
        )) {
            $event = New-BaseEvent $prFlow 't2' 'PreToolUse'; $event.tool_name = 'Bash'; $event.tool_input = @{ command = $case.command; workdir = $workspace }; $event.tool_use_id = $case.id
            Assert-True ($null -eq (Invoke-HookCase $event)) "Safe current-branch push '$($case.command)' must be allowed."
        }
        foreach ($case in @(
            @{ id = 'cross-branch-push'; command = 'git push origin HEAD:main' },
            @{ id = 'other-branch-push'; command = 'git push origin other-branch' }
        )) {
            $event = New-BaseEvent $prFlow 't2' 'PreToolUse'; $event.tool_name = 'Bash'; $event.tool_input = @{ command = $case.command; workdir = $workspace }; $event.tool_use_id = $case.id
            Assert-True ((Invoke-HookCase $event).hookSpecificOutput.permissionDecision -eq 'deny') "Cross-branch push '$($case.command)' must be denied."
        }
    } finally {
        Remove-Item Env:FIRST_PASS_QUALITY_TEST_BRANCH -ErrorAction SilentlyContinue
    }
    $pushPost = New-BaseEvent $prFlow 't2' 'PostToolUse'; $pushPost.tool_name = 'Bash'; $pushPost.tool_input = $push.tool_input; $pushPost.tool_response = @{ exit_code = 0 }; $pushPost.tool_use_id = 'git-push'
    $null = Invoke-HookCase $pushPost
    $afterPush = Invoke-StateCase $prFlow @('-Action', 'ShowStatus')
    Assert-True ($afterPush.gates.publish -eq 'passed' -and $afterPush.gates.selfReview -eq 'passed') 'Normal push must preserve content validation gates.'
    Assert-True ($afterPush.gates.review -eq 'pending') 'Every successful push must reopen required review.'

    $createPr = New-BaseEvent $prFlow 't2' 'PreToolUse'; $createPr.tool_name = 'Bash'; $createPr.tool_input = @{ command = 'gh pr create --title plan --body planning-only'; workdir = $workspace }; $createPr.tool_use_id = 'gh-pr-create'
    Assert-True ($null -eq (Invoke-HookCase $createPr)) 'gh pr create must be a PR action, not a production external write.'
    $typedCreatePr = New-BaseEvent $prFlow 't2' 'PreToolUse'; $typedCreatePr.tool_name = 'mcp__codex_apps__github_create_pull_request'; $typedCreatePr.tool_input = @{ owner = 'o'; repo = 'r'; head = 'feature/example'; base = 'main' }; $typedCreatePr.tool_use_id = 'typed-pr-create'
    Assert-True ($null -eq (Invoke-HookCase $typedCreatePr)) 'Typed GitHub create_pull_request must be allowed by PR mode.'
    $typedMerge = New-BaseEvent $prFlow 't2' 'PreToolUse'; $typedMerge.tool_name = 'mcp__codex_apps__github_merge_pull_request'; $typedMerge.tool_input = @{ owner = 'o'; repo = 'r'; number = 1 }; $typedMerge.tool_use_id = 'typed-pr-merge'
    Assert-True ((Invoke-HookCase $typedMerge).hookSpecificOutput.permissionDecision -eq 'deny') 'PR mode must not authorize merge.'
    $forcePush = New-BaseEvent $prFlow 't2' 'PreToolUse'; $forcePush.tool_name = 'Bash'; $forcePush.tool_input = @{ command = 'git push --force origin feature/example'; workdir = $workspace }; $forcePush.tool_use_id = 'force-push'
    Assert-True ((Invoke-HookCase $forcePush).hookSpecificOutput.permissionDecision -eq 'deny') 'PR mode must not authorize force-push.'
    $plusForcePush = New-BaseEvent $prFlow 't2' 'PreToolUse'; $plusForcePush.tool_name = 'Bash'; $plusForcePush.tool_input = @{ command = 'git push origin +HEAD:main'; workdir = $workspace }; $plusForcePush.tool_use_id = 'plus-force-push'
    Assert-True ((Invoke-HookCase $plusForcePush).hookSpecificOutput.permissionDecision -eq 'deny') 'PR mode must not authorize a plus-prefixed force-push refspec.'
    foreach ($case in @(
        @{ id = 'delete-push'; command = 'git push --delete origin main' },
        @{ id = 'mirror-push'; command = 'git push --mirror origin' },
        @{ id = 'prune-push'; command = 'git push --prune origin' },
        @{ id = 'empty-source-push'; command = 'git push origin :main' }
    )) {
        $event = New-BaseEvent $prFlow 't2' 'PreToolUse'; $event.tool_name = 'Bash'; $event.tool_input = @{ command = $case.command; workdir = $workspace }; $event.tool_use_id = $case.id
        Assert-True ((Invoke-HookCase $event).hookSpecificOutput.permissionDecision -eq 'deny') "Destructive push '$($case.command)' must not be authorized by PR mode."
    }
    $updateBranch = New-BaseEvent $prFlow 't2' 'PreToolUse'; $updateBranch.tool_name = 'Bash'; $updateBranch.tool_input = @{ command = 'gh pr update-branch --rebase'; workdir = $workspace }; $updateBranch.tool_use_id = 'gh-pr-update-branch'
    Assert-True ($null -eq (Invoke-HookCase $updateBranch)) 'Selector-free gh pr update-branch must infer the current PR and honor publish gates as a push-equivalent action.'
    foreach ($case in @(
        @{ id = 'update-other-number'; command = 'gh pr update-branch 23' },
        @{ id = 'update-other-url'; command = 'gh pr update-branch https://github.test/o/r/pull/23' },
        @{ id = 'update-other-branch'; command = 'gh pr update-branch feature/other' }
    )) {
        $event = New-BaseEvent $prFlow 't2' 'PreToolUse'; $event.tool_name = 'Bash'; $event.tool_input = @{ command = $case.command; workdir = $workspace }; $event.tool_use_id = $case.id
        Assert-True ((Invoke-HookCase $event).hookSpecificOutput.permissionDecision -eq 'deny') "gh pr update-branch selector '$($case.command)' must not escape the current locked PR."
    }
    $createPrPost = New-BaseEvent $prFlow 't2' 'PostToolUse'; $createPrPost.tool_name = 'Bash'; $createPrPost.tool_input = $createPr.tool_input; $createPrPost.tool_response = @{ exit_code = 0 }; $createPrPost.tool_use_id = 'gh-pr-create'
    $null = Invoke-HookCase $createPrPost
    $null = Invoke-StateCase $prFlow @('-Action', 'AddEvidence', '-CriterionId', 'C1', '-Validator', 'pr-created', '-EvidenceStatus', 'passed', '-Subject', 'https://github.test/o/r/pull/1', '-ExpectedToolName', 'Bash')
    $null = Invoke-StateCase $prFlow @('-Action', 'SetGate', '-Gate', 'acceptance', '-GateStatus', 'passed')
    $null = Invoke-StateCase $prFlow @('-Action', 'SetStatus', '-FinalStatus', 'ready') -ExpectFailure
    $null = Invoke-StateCase $prFlow @('-Action', 'SetGate', '-Gate', 'review', '-GateStatus', 'not_required') -ExpectFailure
    $null = Invoke-StateCase $prFlow @('-Action', 'SetGate', '-Gate', 'review', '-GateStatus', 'passed')
    $failedPushPost = New-BaseEvent $prFlow 't2' 'PostToolUse'; $failedPushPost.tool_name = 'Bash'; $failedPushPost.tool_input = $push.tool_input; $failedPushPost.tool_response = @{ exit_code = 1 }; $failedPushPost.tool_use_id = 'git-push-failed'
    $null = Invoke-HookCase $failedPushPost
    $afterFailedPush = Invoke-StateCase $prFlow @('-Action', 'ShowStatus')
    Assert-True ($afterFailedPush.gates.review -eq 'passed') 'A failed push must not reopen review because the remote diff did not change.'
    Assert-True ([bool]$afterFailedPush.failedWritePending) 'A failed push must pause later mutations until recovery is acknowledged.'
    $pushRecoveryRead = New-BaseEvent $prFlow 't2' 'PostToolUse'; $pushRecoveryRead.tool_name = 'Bash'; $pushRecoveryRead.tool_input = @{ command = 'git status --short'; workdir = $workspace }; $pushRecoveryRead.tool_response = @{ exit_code = 0 }; $pushRecoveryRead.tool_use_id = 'push-recovery-read'
    $null = Invoke-HookCase $pushRecoveryRead
    $null = Invoke-StateCase $prFlow @('-Action', 'AcknowledgeWriteRecovery', '-Reason', 'Parent verified the branch state after the failed push.')
    $afterPushRecovery = Invoke-StateCase $prFlow @('-Action', 'ShowStatus')
    Assert-True (-not [bool]$afterPushRecovery.failedWritePending) 'Verified recovery must clear the failed-write mutation pause.'
    $null = Invoke-StateCase $prFlow @('-Action', 'SetStatus', '-FinalStatus', 'ready')

    $stagedDeletion = 'contract-staged-deletion'
    $gitWorkspace = Join-Path $testRoot 'git-workspace'
    New-Item -ItemType Directory -Path $gitWorkspace -Force | Out-Null
    & git -C $gitWorkspace init --quiet
    & git -C $gitWorkspace config user.name 'Contract Test'
    & git -C $gitWorkspace config user.email 'contract@example.invalid'
    [IO.File]::WriteAllText((Join-Path $gitWorkspace 'allowed.txt'), "baseline`n", [Text.UTF8Encoding]::new($false))
    [IO.File]::WriteAllText((Join-Path $gitWorkspace 'outside.txt'), "baseline`n", [Text.UTF8Encoding]::new($false))
    & git -C $gitWorkspace add allowed.txt outside.txt
    & git -C $gitWorkspace commit --quiet -m baseline
    [IO.File]::AppendAllText((Join-Path $gitWorkspace 'allowed.txt'), "changed`n", [Text.UTF8Encoding]::new($false))
    Remove-Item -LiteralPath (Join-Path $gitWorkspace 'outside.txt') -Force
    & git -C $gitWorkspace add -- allowed.txt outside.txt
    $actualStaged = @(& git -C $gitWorkspace diff --cached --name-only --no-renames --diff-filter=ACDMRTUXB)
    if ($actualStaged.Count -ne 2 -or 'outside.txt' -notin $actualStaged) { throw 'Temporary Git index did not contain the expected modified file and staged deletion.' }
    Initialize-ClarifiedSession $stagedDeletion
    $null = Invoke-StateCase $stagedDeletion @(
        '-Action', 'StartTask', '-Outcome', 'Reject an out-of-scope staged deletion', '-Scope', $gitWorkspace,
        '-WriteScope', (Join-Path $gitWorkspace 'allowed.txt'), '-Mode', 'pr', '-Risk', 'medium',
        '-CompletionPolicy', 'wait-for-required-gates', '-Workflow', 'none', '-PrePublishWhen', 'staged index reviewed',
        '-DoneWhen', 'unsafe commit rejected', '-AllowDirty'
    )
    $stagedValidation = New-BaseEvent $stagedDeletion 't2' 'PostToolUse'; $stagedValidation.cwd = $gitWorkspace; $stagedValidation.tool_name = 'Bash'; $stagedValidation.tool_input = @{ command = 'git diff --cached --check'; workdir = $gitWorkspace }; $stagedValidation.tool_response = @{ exit_code = 0 }; $stagedValidation.tool_use_id = 'staged-deletion-validation'
    $null = Invoke-HookCase $stagedValidation
    $null = Invoke-StateCase $stagedDeletion @('-Action', 'AddEvidence', '-CriterionId', 'P1', '-Validator', 'staged diff', '-EvidenceStatus', 'passed', '-Subject', $gitWorkspace, '-ExpectedToolName', 'Bash')
    $null = Invoke-StateCase $stagedDeletion @('-Action', 'SetGate', '-Gate', 'publish', '-GateStatus', 'passed')
    $null = Invoke-StateCase $stagedDeletion @('-Action', 'SetGate', '-Gate', 'selfReview', '-GateStatus', 'passed')
    $unsafeCommit = New-BaseEvent $stagedDeletion 't2' 'PreToolUse'; $unsafeCommit.cwd = $gitWorkspace; $unsafeCommit.tool_name = 'Bash'; $unsafeCommit.tool_input = @{ command = 'git commit -m unsafe'; workdir = $gitWorkspace }; $unsafeCommit.tool_use_id = 'staged-deletion-commit'
    $env:FIRST_PASS_QUALITY_TEST_STAGED_FILES = @($actualStaged | ForEach-Object { Join-Path $gitWorkspace $_ }) -join '~~'
    try {
        $unsafeCommitDecision = Invoke-HookCase $unsafeCommit
        Assert-True ($unsafeCommitDecision.hookSpecificOutput.permissionDecisionReason -match 'outside the Task Lock write scope') ('Commit scope-checking must include staged deletions alongside allowed staged files. Decision: ' + ($unsafeCommitDecision | ConvertTo-Json -Depth 8 -Compress))
    } finally {
        Remove-Item Env:FIRST_PASS_QUALITY_TEST_STAGED_FILES -ErrorAction SilentlyContinue
    }

    $truncatedPngPath = Join-Path $workspace 'truncated.png'
    [byte[]]$truncatedPng = 137,80,78,71,13,10,26,10,0,0,0,13,73,72,68,82,0,0,0,1,0,0,0,1
    [IO.File]::WriteAllBytes($truncatedPngPath, $truncatedPng)
    $truncatedPngResult = Invoke-ArtifactCase -Path $truncatedPngPath
    Assert-True ($truncatedPngResult.exitCode -ne 0 -and $truncatedPngResult.result.status -eq 'failed') 'A PNG truncated after its dimensions must fail validation.'
    Assert-True (@($truncatedPngResult.result.checks | Where-Object { $_.name -eq 'image-signature' -and $_.status -eq 'failed' }).Count -eq 1) 'A PNG without complete CRC-checked chunks and terminal IEND must fail its container check.'

    $validPngPath = Join-Path $workspace 'valid.png'
    [IO.File]::WriteAllBytes($validPngPath, [Convert]::FromBase64String('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='))
    $validPngResult = Invoke-ArtifactCase -Path $validPngPath
    Assert-True ($validPngResult.exitCode -eq 0 -and $validPngResult.result.status -eq 'passed') 'A complete CRC-valid PNG with IDAT and terminal IEND must pass validation.'
    Assert-True (@($validPngResult.result.checks | Where-Object { $_.name -eq 'image-dimensions' -and $_.status -eq 'passed' -and $_.detail -eq '1x1' }).Count -eq 1) 'PNG dimensions must come from the validated IHDR chunk.'

    $truncatedWebpPath = Join-Path $workspace 'truncated.webp'
    [byte[]]$truncatedWebp = 82,73,70,70,4,0,0,0,87,69,66,80
    [IO.File]::WriteAllBytes($truncatedWebpPath, $truncatedWebp)
    $truncatedWebpResult = Invoke-ArtifactCase -Path $truncatedWebpPath
    Assert-True ($truncatedWebpResult.exitCode -ne 0 -and $truncatedWebpResult.result.status -eq 'failed') 'A header-only WebP artifact must fail validation.'
    Assert-True (@($truncatedWebpResult.result.checks | Where-Object { $_.name -eq 'image-signature' -and $_.status -eq 'failed' }).Count -eq 1) 'A truncated WebP must fail the image signature/container check.'

    $validWebpPath = Join-Path $workspace 'valid-vp8x.webp'
    [byte[]]$validWebp = 82,73,70,70,22,0,0,0,87,69,66,80,86,80,56,88,10,0,0,0,0,0,0,0,1,0,0,2,0,0
    [IO.File]::WriteAllBytes($validWebpPath, $validWebp)
    $validWebpResult = Invoke-ArtifactCase -Path $validWebpPath
    Assert-True ($validWebpResult.exitCode -eq 0 -and $validWebpResult.result.status -eq 'passed') 'A structurally valid VP8X WebP artifact must pass validation.'
    Assert-True (@($validWebpResult.result.checks | Where-Object { $_.name -eq 'image-dimensions' -and $_.status -eq 'passed' -and $_.detail -eq '2x3' }).Count -eq 1) 'VP8X canvas dimensions must be parsed from the WebP header.'

    $badTailWebpPath = Join-Path $workspace 'vp8x-bad-tail.webp'
    [byte[]]$badTailWebp = 82,73,70,70,30,0,0,0,87,69,66,80,86,80,56,88,10,0,0,0,0,0,0,0,1,0,0,2,0,0,74,85,78,75,4,0,0,0
    [IO.File]::WriteAllBytes($badTailWebpPath, $badTailWebp)
    $badTailWebpResult = Invoke-ArtifactCase -Path $badTailWebpPath
    Assert-True ($badTailWebpResult.exitCode -ne 0 -and $badTailWebpResult.result.status -eq 'failed') 'A WebP with valid VP8X dimensions but a truncated later chunk must fail validation.'
    Assert-True (@($badTailWebpResult.result.checks | Where-Object { $_.name -eq 'image-signature' -and $_.status -eq 'failed' }).Count -eq 1) 'WebP validation must scan chunk boundaries through the declared end of the RIFF container.'

    $stopSession = 'contract-stop'
    Initialize-ClarifiedSession $stopSession
    $nonStopPrompt = New-BaseEvent $stopSession 't2' 'UserPromptSubmit'; $nonStopPrompt.prompt = 'Это стопка документов, продолжай.'
    $null = Invoke-HookCase $nonStopPrompt
    $nonStopState = Invoke-StateCase $stopSession @('-Action', 'ShowStatus')
    Assert-True (-not [bool]$nonStopState.stopOverride) 'A word containing стоп must not trigger the stop override.'
    $negatedStopPrompt = New-BaseEvent $stopSession 't2' 'UserPromptSubmit'; $negatedStopPrompt.prompt = "don't stop until the tests pass"
    $null = Invoke-HookCase $negatedStopPrompt
    $negatedStopState = Invoke-StateCase $stopSession @('-Action', 'ShowStatus')
    Assert-True (-not [bool]$negatedStopState.stopOverride) 'A negated stop phrase must request continuation, not activate stopOverride.'
    $stopPrompt = New-BaseEvent $stopSession 't2' 'UserPromptSubmit'; $stopPrompt.prompt = 'стоп'
    $null = Invoke-HookCase $stopPrompt
    $stopState = Invoke-StateCase $stopSession @('-Action', 'ShowStatus')
    Assert-True ([bool]$stopState.stopOverride) 'An explicit stop phrase must trigger the stop override.'
    $stopTool = New-BaseEvent $stopSession 't2' 'PreToolUse'; $stopTool.tool_name = 'Bash'; $stopTool.tool_input = @{ command = 'Get-Content README.md'; workdir = $workspace }; $stopTool.tool_use_id = 'after-stop'
    Assert-True ((Invoke-HookCase $stopTool).hookSpecificOutput.permissionDecision -eq 'deny') 'All tools must be blocked after stop.'

    $advisory = 'contract-advisory-nostate'
    $advisoryRead = New-BaseEvent $advisory 't1' 'PreToolUse'; $advisoryRead.tool_name = 'Bash'; $advisoryRead.tool_input = @{ command = 'Get-Content README.md'; workdir = $workspace }; $advisoryRead.tool_use_id = 'advisory-read-1'
    $advisoryFirst = Invoke-HookCase $advisoryRead
    Assert-True ($advisoryFirst.hookSpecificOutput.PSObject.Properties.Name -notcontains 'permissionDecision') 'Missing state must not inject a permission decision.'
    Assert-True ([string]$advisoryFirst.hookSpecificOutput.additionalContext -match 'advisory') 'Missing-state advisory must warn via additional context.'
    $advisoryRead.tool_use_id = 'advisory-read-2'
    Assert-True ($null -eq (Invoke-HookCase $advisoryRead)) 'Advisory warning must fire only once per session.'
    $advisoryProd = New-BaseEvent $advisory 't1' 'PreToolUse'; $advisoryProd.tool_name = 'Bash'; $advisoryProd.tool_input = @{ command = 'terraform apply -auto-approve'; workdir = $workspace }; $advisoryProd.tool_use_id = 'advisory-prod'
    Assert-True ((Invoke-HookCase $advisoryProd).hookSpecificOutput.permissionDecision -eq 'deny') 'Production shell must stay denied without state.'
    $advisoryExternal = New-BaseEvent $advisory 't1' 'PreToolUse'; $advisoryExternal.tool_name = 'Bash'; $advisoryExternal.tool_input = @{ command = 'ssh deploy@host systemctl restart app'; workdir = $workspace }; $advisoryExternal.tool_use_id = 'advisory-external'
    Assert-True ((Invoke-HookCase $advisoryExternal).hookSpecificOutput.permissionDecision -eq 'deny') 'External writes must stay denied without state.'
    $advisoryUnknown = New-BaseEvent $advisory 't1' 'PreToolUse'; $advisoryUnknown.tool_name = 'Bash'; $advisoryUnknown.tool_input = @{ command = 'python -c "import urllib.request"'; workdir = $workspace }; $advisoryUnknown.tool_use_id = 'advisory-unknown'
    Assert-True ((Invoke-HookCase $advisoryUnknown).hookSpecificOutput.permissionDecision -eq 'ask') 'Unclassified shell must escalate to ask in advisory mode.'
    $corruptDir = Join-Path $testRoot 'sessions'
    New-Item -ItemType Directory -Force -Path $corruptDir | Out-Null
    Set-Content -LiteralPath (Join-Path $corruptDir 'contract-corrupt-state.json') -Value '{ this is not json' -Encoding UTF8
    $corruptPre = New-BaseEvent 'contract-corrupt-state' 't1' 'PreToolUse'; $corruptPre.tool_name = 'Bash'; $corruptPre.tool_input = @{ command = 'Get-Content README.md'; workdir = $workspace }; $corruptPre.tool_use_id = 'corrupt-read'
    Assert-True ((Invoke-HookCase $corruptPre).hookSpecificOutput.permissionDecision -eq 'deny') 'Corrupt state must fail closed, not fall back to advisory.'
    $corruptStop = New-BaseEvent 'contract-corrupt-state' 't1' 'Stop'; $corruptStop.stop_hook_active = $false; $corruptStop.last_assistant_message = 'Готово.'
    Assert-True ((Invoke-HookCase $corruptStop).decision -eq 'block') 'Stop must also fail closed on a corrupt state file.'
    $corruptPrompt = New-BaseEvent 'contract-corrupt-state' 't2' 'UserPromptSubmit'; $corruptPrompt.prompt = 'Продолжи работу.'
    $corruptUps = Invoke-HookCase $corruptPrompt
    Assert-True ([string]$corruptUps.systemMessage -match 'cannot be read') 'UserPromptSubmit must not recreate state over a corrupt file.'
    $corruptPre2 = New-BaseEvent 'contract-corrupt-state' 't2' 'PreToolUse'; $corruptPre2.tool_name = 'Bash'; $corruptPre2.tool_input = @{ command = 'Get-Content README.md'; workdir = $workspace }; $corruptPre2.tool_use_id = 'corrupt-read-2'
    Assert-True ((Invoke-HookCase $corruptPre2).hookSpecificOutput.permissionDecision -eq 'deny') 'Tools must stay denied after a prompt on a corrupt state.'
    $advisoryChained = New-BaseEvent $advisory 't1' 'PreToolUse'; $advisoryChained.tool_name = 'Bash'; $advisoryChained.tool_input = @{ command = 'git status; python -c "import urllib.request"'; workdir = $workspace }; $advisoryChained.tool_use_id = 'advisory-chained'
    Assert-True ((Invoke-HookCase $advisoryChained).hookSpecificOutput.permissionDecision -eq 'ask') 'A read-prefixed chained command must escalate to ask in advisory mode.'
    $advisoryMerge = New-BaseEvent $advisory 't1' 'PreToolUse'; $advisoryMerge.tool_name = 'Bash'; $advisoryMerge.tool_input = @{ command = 'git merge feature-x'; workdir = $workspace }; $advisoryMerge.tool_use_id = 'advisory-merge'
    Assert-True ((Invoke-HookCase $advisoryMerge).hookSpecificOutput.permissionDecision -eq 'deny') 'git merge must stay denied in advisory mode.'
    $advisoryRmrf = New-BaseEvent $advisory 't1' 'PreToolUse'; $advisoryRmrf.tool_name = 'Bash'; $advisoryRmrf.tool_input = @{ command = 'rm -rf build'; workdir = $workspace }; $advisoryRmrf.tool_use_id = 'advisory-rmrf'
    Assert-True ((Invoke-HookCase $advisoryRmrf).hookSpecificOutput.permissionDecision -eq 'deny') 'Recursive delete must stay denied in advisory mode.'
    $advisoryStop = New-BaseEvent $advisory 't1' 'Stop'; $advisoryStop.stop_hook_active = $false; $advisoryStop.last_assistant_message = 'Готово.'
    Assert-True ($null -eq (Invoke-HookCase $advisoryStop)) 'Stop must not block when state is missing.'

    $nag = 'contract-clarification-nag'
    $nagStart = New-BaseEvent $nag 't0' 'SessionStart'; $nagStart.Remove('turn_id'); $nagStart.source = 'startup'
    $null = Invoke-HookCase $nagStart
    $nagPrompt = New-BaseEvent $nag 't1' 'UserPromptSubmit'; $nagPrompt.prompt = 'Поменяй конфиг сервиса как обсуждали.'
    $null = Invoke-HookCase $nagPrompt
    $nagPre = New-BaseEvent $nag 't1' 'PreToolUse'; $nagPre.tool_name = 'Bash'; $nagPre.tool_input = @{ command = 'Get-Content README.md'; workdir = $workspace }; $nagPre.tool_use_id = 'nag-read'
    $null = Invoke-HookCase $nagPre
    $nagPost = New-BaseEvent $nag 't1' 'PostToolUse'; $nagPost.tool_name = 'Bash'; $nagPost.tool_input = $nagPre.tool_input; $nagPost.tool_response = @{ exit_code = 0 }; $nagPost.tool_use_id = 'nag-read'
    $null = Invoke-HookCase $nagPost
    $nagStop = New-BaseEvent $nag 't1' 'Stop'; $nagStop.stop_hook_active = $false; $nagStop.last_assistant_message = 'Сделал часть работы.'
    Assert-True ((Invoke-HookCase $nagStop).decision -eq 'block') 'Tools without clarification must trigger one soft stop-block.'
    Assert-True ($null -eq (Invoke-HookCase $nagStop)) 'The clarification stop-block must fire only once.'

    $failedLaunch = 'contract-failed-launch'
    Initialize-ClarifiedSession $failedLaunch
    $null = Invoke-StateCase $failedLaunch @(
        '-Action', 'StartTask', '-Outcome', 'Recover a failed native launch', '-Scope', $workspace,
        '-Mode', 'local-change', '-Risk', 'medium', '-CompletionPolicy', 'deliver-current-state',
        '-Workflow', 'none', '-DoneWhen', 'recovered', '-AllowedActions', 'read~~write~~execute~~validate~~delegate', '-AllowDirty'
    )
    $failedPrompt = New-BaseEvent $failedLaunch 't3' 'UserPromptSubmit'
    $failedPrompt.prompt = 'Use one subagent to inspect the file.'
    $null = Invoke-HookCase $failedPrompt
    $null = Invoke-StateCase $failedLaunch @('-Action', 'ConfirmContext', '-ContextDisposition', 'unchanged', '-ContextNote', 'The user approved one assignment.')
    $null = Invoke-StateCase $failedLaunch @('-Action', 'AuthorizeDelegation', '-DelegationOutcome', 'Inspect one file', '-DelegationScope', $workspace)
    $failedRollout = Join-Path $testRoot 'failed-launch-rollout.jsonl'
    @{ type = 'session_meta'; payload = @{ id = $failedLaunch } } | ConvertTo-Json -Compress | Set-Content -LiteralPath $failedRollout
    $failedStart = New-BaseEvent $failedLaunch 't3' 'PreToolUse'
    $failedStart.transcript_path = $failedRollout
    $failedStart.tool_name = 'spawn_agent'; $failedStart.tool_input = @{ task_name = 'probe' }; $failedStart.tool_use_id = 'call-probe'
    Assert-True ($null -eq (Invoke-HookCase $failedStart)) 'A bounded native launch must be allowed to start.'
    $failedAck = $failedStart.Clone()
    $failedAck.hook_event_name = 'PostToolUse'
    $failedAck.tool_response = @{ exit_code = 1 }
    $null = Invoke-HookCase $failedAck
    $failedState = Invoke-StateCase $failedLaunch @('-Action', 'ShowStatus')
    Assert-True ([bool]$failedState.delegations[0].launchInvalid) 'A failed native launch must be recorded as launchInvalid.'
    $null = Invoke-StateCase $failedLaunch @('-Action', 'SetStatus', '-FinalStatus', 'blocked', '-Reason', 'The native launch failed.', '-Limitations', 'No child was created', '-NextAction', 'Retry or reset.')
    $resetResult = Invoke-StateCase $failedLaunch @('-Action', 'ResetTask')
    Assert-True ($resetResult.action -eq 'ResetTask') 'A failed native launch must not wedge Task Lock reset.'

    [pscustomobject]@{
        status = 'passed'
        assertions = $script:Assertions
        policyVersion = '0.4.1'
        codexContract = '0.144.3'
    } | ConvertTo-Json
} finally {
    Remove-Item Env:FIRST_PASS_QUALITY_TEST_DATA -ErrorAction SilentlyContinue
    Remove-Item Env:FIRST_PASS_QUALITY_POINTER -ErrorAction SilentlyContinue
    $resolvedTest = [IO.Path]::GetFullPath($testRoot)
    $relativeToTemp = [IO.Path]::GetRelativePath($tempRoot, $resolvedTest)
    if ((Test-Path -LiteralPath $resolvedTest) -and -not [IO.Path]::IsPathRooted($relativeToTemp) -and -not $relativeToTemp.StartsWith('..')) {
        Remove-Item -LiteralPath $resolvedTest -Recurse -Force
    }
}
