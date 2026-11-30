[CmdletBinding()]
param(
    [ValidateSet('Hook', 'StartTask', 'ConfirmContext', 'SetGate', 'SetEntityLock', 'AuthorizeProduction', 'AddEvidence', 'SetStatus', 'AuthorizeDelegation', 'VerifyDelegation', 'AcknowledgeWriteRecovery', 'ShowStatus', 'ResetTask', 'Version')]
    [string]$Action = 'Hook',
    [string]$SessionId,
    [string]$Outcome,
    [string]$Scope,
    [string]$OutOfScope,
    [string]$Mode,
    [string]$Risk,
    [string]$CompletionPolicy,
    [string]$Workflow,
    [string]$WorkflowStage,
    [string]$WriteScope,
    [string]$PrePublishWhen,
    [string]$DoneWhen,
    [string]$AllowedActions,
    [switch]$AllowDirty,
    [switch]$Continuation,
    [switch]$FullySpecified,
    [string]$SpecificationBasis,
    [string]$ContextDisposition,
    [string]$ContextNote,
    [string]$Gate,
    [string]$GateStatus,
    [string]$EntityType,
    [string]$StableId,
    [string]$ProjectId,
    [string]$Environment,
    [string]$Intent,
    [string]$WrapperToolName,
    [string]$ExpectedBeforeHash,
    [string]$ChangeHash,
    [string]$StableIdField,
    [string]$ProjectIdField,
    [string]$ExpectedToolInputJson,
    [string]$CriterionId,
    [string]$Validator,
    [string]$EvidenceStatus,
    [string]$Subject,
    [string]$ExpectedToolName,
    [string]$FinalStatus,
    [string]$Reason,
    [string]$Limitations,
    [string]$NextAction,
    [switch]$HardBlocker,
    [string]$DelegationOutcome,
    [string]$DelegationScope,
    [string]$DelegationAssignmentsJson,
    [string]$DelegationTaskName,
    [string]$DelegationEvidence
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$script:SchemaVersion = 5
$script:PolicyVersion = '0.4.1'
$script:ListSeparator = '~~'

function Get-UtcNow {
    [DateTime]::UtcNow.ToString('o')
}

function Get-Hash {
    param([AllowNull()][string]$Value)
    if ($null -eq $Value) { $Value = '' }
    $bytes = [Text.Encoding]::UTF8.GetBytes($Value)
    $hash = [Security.Cryptography.SHA256]::HashData($bytes)
    ([Convert]::ToHexString($hash)).ToLowerInvariant()
}

function Get-SafeId {
    param([Parameter(Mandatory)][string]$Value)
    [regex]::Replace($Value, '[^A-Za-z0-9._-]', '_')
}

function Split-Values {
    param([AllowNull()][string]$Value)
    if ([string]::IsNullOrWhiteSpace($Value)) { return @() }
    @($Value.Split($script:ListSeparator, [StringSplitOptions]::RemoveEmptyEntries) | ForEach-Object { $_.Trim() } | Where-Object { $_ })
}

function Get-NormalizedText {
    param([AllowNull()][string]$Value, [int]$MaxLength = 600)
    if ([string]::IsNullOrWhiteSpace($Value)) { return '' }
    $normalized = [regex]::Replace($Value, '[\r\n\t]+', ' ').Trim()
    if ($normalized.Length -gt $MaxLength) { return $normalized.Substring(0, $MaxLength) }
    $normalized
}

function ConvertTo-CanonicalValue {
    param([AllowNull()]$Value)
    if ($null -eq $Value) { return $null }
    if ($Value -is [Collections.IDictionary]) {
        $result = [ordered]@{}
        foreach ($key in @($Value.Keys | ForEach-Object { [string]$_ } | Sort-Object)) {
            $result[$key] = ConvertTo-CanonicalValue $Value[$key]
        }
        return $result
    }
    if ($Value -is [Collections.IEnumerable] -and $Value -isnot [string]) {
        $items = @()
        foreach ($item in $Value) { $items += ,(ConvertTo-CanonicalValue $item) }
        return $items
    }
    $Value
}

function ConvertTo-CanonicalJson {
    param([AllowNull()]$Value)
    ConvertTo-CanonicalValue $Value | ConvertTo-Json -Depth 32 -Compress
}

function Get-NestedValue {
    param([AllowNull()]$Value, [Parameter(Mandatory)][string]$Path)
    $current = $Value
    foreach ($segment in @($Path.Split('.', [StringSplitOptions]::RemoveEmptyEntries))) {
        if ($current -is [Collections.IDictionary] -and $current.Contains($segment)) {
            $current = $current[$segment]
            continue
        }
        if ($null -ne $current) {
            $property = $current.PSObject.Properties[$segment]
            if ($property) { $current = $property.Value; continue }
        }
        return $null
    }
    $current
}

function Get-ToolInputHash {
    param([AllowNull()]$ToolInput)
    Get-Hash (ConvertTo-CanonicalJson $ToolInput)
}

function Test-IsConciseClarification {
    param([AllowNull()][string]$Message)
    if ([string]::IsNullOrWhiteSpace($Message)) { return $false }
    $text = $Message.Trim()
    if ($text.Length -gt 500) { return $false }
    if (@([regex]::Matches($text, '\?')).Count -ne 1) { return $false }
    $text -match '\?\s*$'
}

function Test-IsDirectAnswerPrompt {
    param([AllowNull()][string]$Prompt)
    if ([string]::IsNullOrWhiteSpace($Prompt)) { return $false }
    $text = $Prompt.Trim()
    if ($text.Length -gt 240 -or $text -match '[\r\n]' -or $text -match '(?i)https?://|[A-Z]:\\|(?:^|\s)[./~][\w.-]+|\.(?:ps1|py|js|ts|json|ya?ml|md)\b') { return $false }
    if ($text -match '(?i)\b(today|current|latest|recent|price|weather|news|schedule|version|сегодня|сейчас|текущ|последн|новост|погод|цен|расписан|верси)\w*\b') { return $false }
    if ($text -match '(?i)\b(create|write|edit|change|delete|remove|run|execute|open|search|browse|check|verify|review|analy[sz]e|fix|implement|send|commit|push|создай|напиши|измени|удали|запусти|выполни|открой|найди|проверь|ревью|проанализ|исправ|реализ|отправ|закоммит|запуш)\w*\b') { return $false }
    if ($text -match '(?i)^\s*(?:what\s+is\s+|сколько\s+будет\s+)?[-+*/().\d\s]+\??\s*$') { return $true }
    if ($text -match '(?i)^\s*(hello|hi|hey|привет|здравствуй(?:те)?)[!?.\s]*$') { return $true }
    $text -match '(?i)^\s*(?:what\s+(?:does\s+.{1,120}\s+mean|is\s+(?:a|an)\s+.{1,120})|что\s+(?:такое|означает)\s+.{1,120})[?]?\s*$'
}

function Get-GitRoot {
    param([Parameter(Mandatory)][string]$Cwd)
    try {
        $root = (& git -C $Cwd rev-parse --show-toplevel 2>$null | Select-Object -First 1)
        if ($LASTEXITCODE -eq 0 -and $root) { return [IO.Path]::GetFullPath([string]$root) }
    } catch { }
    $null
}

function Get-AgentDataNamespace {
    if ($env:CLAUDE_PLUGIN_ROOT -and -not $env:PLUGIN_ROOT) { return '.claude' }
    '.codex'
}

function Get-PointerPath {
    if ($env:FIRST_PASS_QUALITY_POINTER) { return [IO.Path]::GetFullPath($env:FIRST_PASS_QUALITY_POINTER) }
    Join-Path $HOME ((Get-AgentDataNamespace) + '/first-pass-quality-pointer.json')
}

function Set-DataRootPointer {
    param([Parameter(Mandatory)][string]$Root)
    if ($env:FIRST_PASS_QUALITY_TEST_DATA) { return }
    $path = Get-PointerPath
    $parent = Split-Path -Parent $path
    if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
    $payload = @{ schemaVersion = 1; dataRoot = $Root; updatedAt = Get-UtcNow } | ConvertTo-Json -Compress
    [IO.File]::WriteAllText($path, $payload, [Text.UTF8Encoding]::new($false))
}

function Get-DataRoot {
    if ($env:FIRST_PASS_QUALITY_TEST_DATA) {
        return [IO.Path]::GetFullPath($env:FIRST_PASS_QUALITY_TEST_DATA)
    }
    $pluginData = if ($env:PLUGIN_DATA) { $env:PLUGIN_DATA } elseif ($env:CLAUDE_PLUGIN_DATA) { $env:CLAUDE_PLUGIN_DATA } else { $null }
    if ($pluginData) {
        $root = Join-Path $pluginData 'first-pass-quality'
        Set-DataRootPointer -Root $root
        return [IO.Path]::GetFullPath($root)
    }
    $pointer = Get-PointerPath
    if (Test-Path -LiteralPath $pointer) {
        try {
            $saved = Get-Content -LiteralPath $pointer -Raw | ConvertFrom-Json -AsHashtable
            if ($saved.dataRoot) { return [IO.Path]::GetFullPath([string]$saved.dataRoot) }
        } catch { }
    }
    [IO.Path]::GetFullPath((Join-Path $HOME ((Get-AgentDataNamespace) + '/first-pass-quality-data')))
}

function Initialize-DataRoot {
    param([Parameter(Mandatory)][string]$Root)
    foreach ($relative in @('sessions', 'telemetry', 'current')) {
        $path = Join-Path $Root $relative
        if (-not (Test-Path -LiteralPath $path)) { New-Item -ItemType Directory -Path $path -Force | Out-Null }
    }
}

function Get-StatePath {
    param([Parameter(Mandatory)][string]$Root, [Parameter(Mandatory)][string]$Id)
    Join-Path (Join-Path $Root 'sessions') ((Get-SafeId $Id) + '.json')
}

function Read-State {
    param([Parameter(Mandatory)][string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) { return $null }
    try {
        $state = Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json -AsHashtable
        if ($state -and $state.gates -and -not $state.gates.ContainsKey('publish')) {
            $state.gates.publish = if ($state.task -and $state.task.mode -eq 'pr') { 'pending' } else { 'not_required' }
        }
        if ($state -and -not $state.ContainsKey('clarificationNagged')) { $state.clarificationNagged = $false }
        if ($state -and -not $state.ContainsKey('postTerminalActivity')) { $state.postTerminalActivity = $false }
        if ($state -and $state.task) {
            if (-not $state.task.ContainsKey('writeScopePaths')) { $state.task.writeScopePaths = @($state.task.scopePaths) }
            if (-not $state.task.ContainsKey('workflowStage')) { $state.task.workflowStage = 'none' }
            if (-not $state.task.ContainsKey('prePublishWhen')) { $state.task.prePublishWhen = @($state.task.doneWhen) }
            if (-not $state.task.ContainsKey('createdToolSequence')) { $state.task.createdToolSequence = [int]$state.tools.count }
        }
        if ($state -and -not $state.ContainsKey('delegationCandidateTurnId')) { $state.delegationCandidateTurnId = $null }
        if ($state -and -not $state.ContainsKey('clarificationSatisfiedBy')) { $state.clarificationSatisfiedBy = $null }
        if ($state -and -not $state.ContainsKey('specificationBasisHash')) { $state.specificationBasisHash = $null }
        if ($state -and -not $state.ContainsKey('directAnswerEligible')) { $state.directAnswerEligible = $false }
        if ($state -and $state.lastTool -and -not $state.lastTool.ContainsKey('toolSequence')) { $state.lastTool.toolSequence = [int]$state.tools.count }
        if ($state -and -not $state.ContainsKey('lastWriteToolSequence')) {
            $state.lastWriteToolSequence = if ($state.lastWriteToolUseId) { [int]$state.tools.count } else { $null }
        }
        if ($state) {
            if (-not $state.ContainsKey('lastDelegationCheck')) { $state.lastDelegationCheck = $null }
            if (-not $state.ContainsKey('observedDelegationCheckIds')) { $state.observedDelegationCheckIds = @() }
            if (-not $state.ContainsKey('pendingDelegationChecks')) { $state.pendingDelegationChecks = @{} }
            if (-not $state.ContainsKey('delegations')) {
                $state.delegations = @()
                if ($state['delegation']) {
                    $legacy = New-DelegationAssignment -Outcome $state.delegation.outcome -Scope $state.delegation.scope -TurnId $state.turnId
                    $legacy.authorityTurnIdHash = $state.delegation.authorityTurnIdHash
                    $legacy.started = $state.delegation.started
                    $legacy.toolUseId = $state.delegation.toolUseId
                    # Old records did not distinguish synchronous results from asynchronous launch acknowledgments.
                    if ($legacy.started) { $legacy.launchInvalid = $true }
                    $state.delegations = @($legacy)
                }
                [void]$state.Remove('delegation')
            }
            foreach ($entry in @($state.evidence)) {
                if ($entry -and -not $entry.ContainsKey('toolSequence')) { $entry.toolSequence = 0 }
            }
            $state.schemaVersion = $script:SchemaVersion
        }
        $state
    } catch { $null }
}

function Write-State {
    param([Parameter(Mandatory)][string]$Path, [Parameter(Mandatory)][hashtable]$State)
    $State.updatedAt = Get-UtcNow
    $State.revision = [int]$State.revision + 1
    $json = $State | ConvertTo-Json -Depth 24
    $temp = "$Path.$PID.tmp"
    [IO.File]::WriteAllText($temp, $json, [Text.UTF8Encoding]::new($false))
    Move-Item -LiteralPath $temp -Destination $Path -Force
}

function Invoke-WithSessionLock {
    param([Parameter(Mandatory)][string]$Id, [Parameter(Mandatory)][scriptblock]$Operation)
    $name = 'Local\FirstPassQuality_' + (Get-Hash $Id).Substring(0, 24)
    $mutex = [Threading.Mutex]::new($false, $name)
    $acquired = $false
    try {
        $acquired = $mutex.WaitOne([TimeSpan]::FromSeconds(15))
        if (-not $acquired) { throw 'Timed out waiting for quality state lock.' }
        & $Operation
    } finally {
        if ($acquired) { $mutex.ReleaseMutex() }
        $mutex.Dispose()
    }
}

function New-State {
    param([Parameter(Mandatory)][hashtable]$HookData)
    @{
        schemaVersion = $script:SchemaVersion
        policyVersion = $script:PolicyVersion
        sessionId = [string]$HookData.session_id
        turnId = if ($HookData.ContainsKey('turn_id')) { [string]$HookData.turn_id } else { '' }
        revision = 0
        createdAt = Get-UtcNow
        updatedAt = Get-UtcNow
        model = [string]$HookData.model
        cwd = [string]$HookData.cwd
        phase = 'awaiting_clarification'
        promptCount = 0
        clarificationAsked = $false
        clarificationNagged = $false
        postTerminalActivity = $false
        clarified = $false
        clarificationSatisfiedBy = $null
        specificationBasisHash = $null
        autoReview = $false
        directAnswerEligible = $false
        stopOverride = $false
        contextConfirmed = $false
        confirmationCandidate = $false
        confirmationTurnId = $null
        delegationCandidate = $false
        delegationCandidateTurnId = $null
        lastPromptHash = $null
        lastPromptAt = $null
        task = $null
        entityLocks = @()
        evidence = @()
        gates = @{
            clarification = 'pending'
            context = 'pending'
            workflow = 'missing'
            risk = 'pending'
            publish = 'not_required'
            acceptance = 'pending'
            selfReview = 'pending'
            review = 'not_required'
        }
        delegations = @()
        tools = @{ count = 0; writes = 0; failures = 0 }
        lastTool = $null
        lastDelegationCheck = $null
        observedDelegationCheckIds = @()
        pendingDelegationChecks = @{}
        lastWriteToolUseId = $null
        lastWriteToolSequence = $null
        lastWriteAt = $null
        failedWritePending = $false
        pendingProduction = $null
        lastProduction = $null
        agentChangedFiles = @()
        contextHistory = @()
        compaction = @{ count = 0; snapshotAt = $null; snapshotHash = $null; restoredAt = $null }
        status = 'active'
        terminal = @{ reason = $null; limitations = @(); nextAction = $null; hardBlocker = $false }
    }
}

function Set-CurrentSessionIndex {
    param([Parameter(Mandatory)][string]$Root, [Parameter(Mandatory)][hashtable]$State)
    $key = (Get-Hash ([string]$State.cwd)).Substring(0, 32)
    $path = Join-Path (Join-Path $Root 'current') ($key + '.json')
    $json = @{ sessionId = $State.sessionId; cwdHash = Get-Hash ([string]$State.cwd); updatedAt = Get-UtcNow } | ConvertTo-Json -Compress
    [IO.File]::WriteAllText($path, $json, [Text.UTF8Encoding]::new($false))
}

function Get-SessionIdForAction {
    param([Parameter(Mandatory)][string]$Root)
    if ($SessionId) { return $SessionId }
    if ($env:CODEX_THREAD_ID) { return $env:CODEX_THREAD_ID }
    $cwdHash = (Get-Hash ((Get-Location).Path)).Substring(0, 32)
    $index = Join-Path (Join-Path $Root 'current') ($cwdHash + '.json')
    if (Test-Path -LiteralPath $index) {
        $saved = Get-Content -LiteralPath $index -Raw | ConvertFrom-Json -AsHashtable
        if ($saved.sessionId) { return [string]$saved.sessionId }
    }
    throw 'No agent session id found. Start a new task so SessionStart can initialize quality state.'
}

function Write-Telemetry {
    param([Parameter(Mandatory)][string]$Root, [Parameter(Mandatory)][hashtable]$Record)
    $payload = @{
        timestamp = Get-UtcNow
        sessionIdHash = (Get-Hash ([string]$Record.sessionId)).Substring(0, 24)
        turnIdHash = (Get-Hash ([string]$Record.turnId)).Substring(0, 24)
        model = [string]$Record.model
        cwdHash = (Get-Hash ([string]$Record.cwd)).Substring(0, 24)
        event = [string]$Record.event
        action = [string]$Record.action
        result = [string]$Record.result
        toolNameHash = if ($Record.toolName) { (Get-Hash ([string]$Record.toolName)).Substring(0, 24) } else { '' }
        phase = [string]$Record.phase
        status = [string]$Record.status
        risk = [string]$Record.risk
        userCorrectionDetected = [bool]$Record.userCorrectionDetected
    } | ConvertTo-Json -Compress
    $path = Join-Path (Join-Path $Root 'telemetry') 'quality.jsonl'
    $mutex = [Threading.Mutex]::new($false, 'Local\FirstPassQuality_Telemetry')
    $acquired = $false
    try {
        $acquired = $mutex.WaitOne([TimeSpan]::FromSeconds(10))
        if (-not $acquired) { return }
        [IO.File]::AppendAllText($path, $payload + [Environment]::NewLine, [Text.UTF8Encoding]::new($false))
    } finally {
        if ($acquired) { $mutex.ReleaseMutex() }
        $mutex.Dispose()
    }
}

function Write-HookOutput {
    param([AllowNull()][hashtable]$Output)
    if ($null -eq $Output -or $Output.Count -eq 0) { return }
    $Output | ConvertTo-Json -Depth 12 -Compress | Write-Output
}

function New-PreToolDeny {
    param([Parameter(Mandatory)][string]$Message)
    @{
        hookSpecificOutput = @{
            hookEventName = 'PreToolUse'
            permissionDecision = 'deny'
            permissionDecisionReason = $Message
        }
    }
}

function New-PermissionDeny {
    param([Parameter(Mandatory)][string]$Message)
    @{
        hookSpecificOutput = @{
            hookEventName = 'PermissionRequest'
            decision = @{ behavior = 'deny'; message = $Message }
        }
    }
}

function New-StopBlock {
    param([Parameter(Mandatory)][string]$Message)
    @{ decision = 'block'; reason = $Message }
}

function New-PreToolWarn {
    # Advisory-режим: НЕ выдаём permissionDecision, чтобы не подменять родной approve-механизм хоста;
    # агент получает только предупреждение (additionalContext + systemMessage).
    param([Parameter(Mandatory)][string]$Message)
    @{
        hookSpecificOutput = @{
            hookEventName = 'PreToolUse'
            additionalContext = $Message
        }
        systemMessage = $Message
    }
}

function New-PreToolAsk {
    # Advisory-режим: неклассифицируемая команда эскалируется на подтверждение пользователю.
    param([Parameter(Mandatory)][string]$Message)
    @{
        hookSpecificOutput = @{
            hookEventName = 'PreToolUse'
            permissionDecision = 'ask'
            permissionDecisionReason = $Message
        }
    }
}

function Test-IsDestructiveWriteCommand {
    # Рекурсивные удаления и переписывание истории Git — деструктивны даже как «локальный write».
    param([AllowNull()][string]$Command)
    if ([string]::IsNullOrWhiteSpace($Command)) { return $false }
    $gitHistory = '(?i)\bgit\s+(merge|rebase)\b'
    $posixRecursive = '(?i)(?:^|[;&|]\s*|\s)rm(?:\.exe)?\s+[^\r\n]*-[a-z]*r'
    $psRecursive = '(?i)\bRemove-Item\b[^\r\n]*(-Recurse|-Force)'
    $winRecursive = '(?i)\b(rmdir|rd)\b[^\r\n]*/s|\bdel\b[^\r\n]*/[sq]'
    $Command -match ($gitHistory + '|' + $posixRecursive + '|' + $psRecursive + '|' + $winRecursive)
}

function Get-AdvisoryHardDeny {
    # Даже без Task Lock производственные/деструктивные действия остаются заблокированными.
    param([Parameter(Mandatory)][hashtable]$Classification)
    if ($Classification.kind -eq 'production-shell') {
        return New-PreToolDeny 'Advisory mode: destructive/production/merge/deploy shell is still blocked without a production Task Lock. Create a Task Lock and Entity Lock with fresh confirmation first.'
    }
    if ($Classification.kind -eq 'external-write') {
        return New-PreToolDeny 'Advisory mode: external writes are still blocked without a production Task Lock, exact Entity Lock, and fresh confirmation.'
    }
    if ($Classification.kind -eq 'write' -and (Test-IsDestructiveWriteCommand ([string]$Classification.command))) {
        return New-PreToolDeny 'Advisory mode: destructive shell mutations (git merge/rebase, recursive/forced deletes) are blocked without a Task Lock. Use scoped file tools or create a Task Lock first.'
    }
    $null
}


function Get-AdvisoryDecision {
    # Общий advisory-путь: production/external — жёсткий deny; неклассифицируемый shell — ask;
    # остальное — одно предупреждение на сессию без permissionDecision.
    param([Parameter(Mandatory)][hashtable]$Classification, [Parameter(Mandatory)][string]$Root,
          [Parameter(Mandatory)][string]$Id, [switch]$DryRun, [Parameter(Mandatory)][string]$WarnMessage,
          [string]$ToolName = '')
    $hard = Get-AdvisoryHardDeny -Classification $Classification
    if ($hard) { return $hard }
    if ($ToolName -eq 'Bash' -and (Test-HasShellCommandChaining ([string]$Classification.command))) {
        # Цепочка с безобидным префиксом может скрывать мутацию — эскалируем на подтверждение.
        return New-PreToolAsk 'Advisory mode: chained/piped shell commands cannot be classified safely; confirm manually or run one command per call. External/production writes still require a production Task Lock.'
    }
    if ($Classification.kind -eq 'unclassified-shell') {
        return New-PreToolAsk 'Advisory mode: this shell command cannot be classified safely, so it needs manual confirmation. External/production writes still require a production Task Lock.'
    }
    if ($Classification.kind -ne 'management' -and -not (Test-AdvisoryAlreadyWarned -Root $Root -Id $Id -DryRun:$DryRun)) {
        return New-PreToolWarn $WarnMessage
    }
    $null
}

function Test-AdvisoryAlreadyWarned {
    # Одно предупреждение на сессию, чтобы advisory-режим не спамил на каждый инструмент.
    param([Parameter(Mandatory)][string]$Root, [Parameter(Mandatory)][string]$Id, [switch]$DryRun)
    $dir = Join-Path $Root 'advisory'
    $flag = Join-Path $dir (($Id -replace '[^A-Za-z0-9._-]', '_') + '.flag')
    if (Test-Path -LiteralPath $flag) { return $true }
    if (-not $DryRun) {
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
        New-Item -ItemType File -Force -Path $flag | Out-Null
    }
    $false
}

function Get-CommandText {
    param([AllowNull()]$ToolInput)
    if ($ToolInput -is [hashtable]) {
        foreach ($key in @('command', 'cmd', 'script')) {
            if ($ToolInput.ContainsKey($key) -and $ToolInput[$key]) { return [string]$ToolInput[$key] }
        }
    }
    ''
}

function Test-IsQualityControlCommand {
    param([AllowNull()][string]$Command)
    if ([string]::IsNullOrWhiteSpace($Command)) { return $false }
    $allowedRoot = '\$\(\s*\$env:PLUGIN_ROOT\s*\?\?\s*\$env:CLAUDE_PLUGIN_ROOT\s*\)'
    $posixRoot = '\$(?:\{)?(?:PLUGIN_ROOT|CLAUDE_PLUGIN_ROOT)(?:\})?'
    $controllerRelative = 'skills[\\/]first-pass-quality-gate[\\/]scripts[\\/]quality-control\.ps1'
    $canonicalPath = ('^\s*&\s*["'']?{0}[\\/]{1}["'']?(?=\s+-Action\b)' -f $allowedRoot, $controllerRelative)
    $posixPath = ('^\s*pwsh(?:\.exe)?\s+-NoProfile\s+-File\s+["'']?{0}[\\/]{1}["'']?(?=\s+-Action\b)' -f $posixRoot, $controllerRelative)
    # Literal-путь разрешён ТОЛЬКО если он посимвольно указывает на настоящий контроллер этого плагина:
    # в шелле агента переменных PLUGIN_ROOT нет, и это единственная форма, которую он может построить сам.
    $selfPath = [regex]::Escape($PSCommandPath) -replace '\\\\', '[\\/]'
    $literalCall = ('^\s*&\s*["'']{0}["''](?=\s+-Action\b)' -f $selfPath)
    $literalPosix = ('^\s*pwsh(?:\.exe)?\s+-NoProfile\s+(?:-ExecutionPolicy\s+Bypass\s+)?-File\s+["'']{0}["''](?=\s+-Action\b)' -f $selfPath)
    $isPowerShellCall = $Command -match $canonicalPath -or $Command -match $literalCall
    $isPosixCall = $Command -match $posixPath -or $Command -match $literalPosix
    if (-not $isPowerShellCall -and -not $isPosixCall) { return $false }
    if ($Command -notmatch '(?i)-Action\s+(StartTask|ConfirmContext|SetGate|SetEntityLock|AuthorizeProduction|AddEvidence|SetStatus|AuthorizeDelegation|VerifyDelegation|AcknowledgeWriteRecovery|ShowStatus|ResetTask|Version)\b') { return $false }
    if ($isPowerShellCall -and $Command -notmatch '^\s*&\s*') { return $false }
    if ($isPosixCall -and $Command -notmatch '^\s*pwsh(?:\.exe)?\s+') { return $false }
    if ($Command -match '[\r\n;|><`]|&&|\|\|') { return $false }
    $withoutAllowedRoot = [regex]::Replace($Command, $allowedRoot, '')
    if ($withoutAllowedRoot -match '\$\(') { return $false }
    $withoutLeadingCall = [regex]::Replace($withoutAllowedRoot, '^\s*&\s*', '')
    if ($withoutLeadingCall -match '&') { return $false }
    $true
}

function Test-IsGhApiExternalWrite {
    param([AllowNull()][string]$Command)
    if ([string]::IsNullOrWhiteSpace($Command) -or $Command -notmatch '(?i)\bgh\s+api\b') { return $false }
    if ($Command -match '(?i)(?:--method|-X)(?:\s+|=)(POST|PUT|PATCH|DELETE)\b') { return $true }
    if ($Command -match '(?i)(?:--method|-X)(?:\s+|=)GET\b') { return $false }
    $Command -match '(?:^|\s)(?:(?-i:-f|-F)(?=\s|=)|(?-i:--raw-field|--field|--input)(?=\s|=))'
}

function Test-IsCurlExternalWrite {
    param([AllowNull()][string]$Command)
    if ([string]::IsNullOrWhiteSpace($Command) -or $Command -notmatch '(?i:\bcurl(?:\.exe)?\b)') { return $false }
    $Command -match '(?:\s(?-i:-d|-F|-T)|\s(?-i:--data(?:-[a-z-]+)?|--json|--form(?:-string)?|--upload-file)(?=\s|=)|\s(?-i:-X)(?:\s*|=)(?i:POST|PUT|PATCH|DELETE)\b|\s(?-i:--request)(?:\s+|=)(?i:POST|PUT|PATCH|DELETE)\b)'
}

function Test-IsDangerousGitPush {
    param([AllowNull()][string]$Command)
    if ([string]::IsNullOrWhiteSpace($Command) -or $Command -notmatch '(?i)\bgit\s+push\b') { return $false }
    if ($Command -match '(?i)(?:^|\s)(?:--force(?:-with-lease|-if-includes)?|-f|--delete|-d|--mirror|--prune|--all|--tags|--follow-tags)(?=\s|=|$)') { return $true }
    $Command -match '(?i)\bgit\s+push\b[^\r\n]*(?:\s\+\S+|\s:\S+|\s\S*[?*\[]\S*)'
}

function Test-IsSafeGitCommitCommand {
    param([AllowNull()][string]$Command)
    if ([string]::IsNullOrWhiteSpace($Command)) { return $false }
    $match = [regex]::Match($Command, '(?is)^\s*git(?:\.exe)?\s+commit\s+(?<tail>.+?)\s*$')
    if (-not $match.Success) { return $false }
    $tokens = @(Get-ShellCommandTokens $match.Groups['tail'].Value)
    $hasMessage = $false
    for ($index = 0; $index -lt $tokens.Count; $index++) {
        $token = [string]$tokens[$index]
        if ($token -in @('-m', '--message')) {
            $index++
            if ($index -ge $tokens.Count) { return $false }
            $hasMessage = $true
            continue
        }
        if ($token -match '^(?:-m.+|--message=.+)$') { $hasMessage = $true; continue }
        if ($token -in @('--no-verify', '--signoff', '-s', '--quiet', '-q') -or $token -match '^(?:-S.*|--gpg-sign(?:=.*)?)$') { continue }
        return $false
    }
    $hasMessage
}

function Get-CurrentGitBranch {
    param([Parameter(Mandatory)][string]$Cwd)
    if ($env:FIRST_PASS_QUALITY_TEST_DATA -and $env:FIRST_PASS_QUALITY_TEST_BRANCH) { return $env:FIRST_PASS_QUALITY_TEST_BRANCH }
    try {
        $branch = (& git -C $Cwd branch --show-current 2>$null | Select-Object -First 1)
        if ($LASTEXITCODE -eq 0 -and $branch) { return ([string]$branch).Trim() }
    } catch { }
    $null
}

function Test-IsSafeGitPushCommand {
    param([AllowNull()][string]$Command, [Parameter(Mandatory)][string]$Cwd)
    if ([string]::IsNullOrWhiteSpace($Command)) { return $false }
    $match = [regex]::Match($Command, '(?is)^\s*git(?:\.exe)?\s+push\s+(?<tail>.+?)\s*$')
    if (-not $match.Success) { return $false }
    $tokens = @(Get-ShellCommandTokens $match.Groups['tail'].Value)
    $positionals = @()
    foreach ($token in $tokens) {
        if ($token -in @('-u', '--set-upstream', '--porcelain', '--quiet', '-q', '--verbose', '-v')) { continue }
        if ($token.StartsWith('-')) { return $false }
        $positionals += $token
    }
    if ($positionals.Count -ne 2) { return $false }
    $branch = Get-CurrentGitBranch -Cwd $Cwd
    if (-not $branch) { return $false }
    $refspec = [string]$positionals[1]
    $refspec -in @('HEAD', $branch, "HEAD:$branch", "HEAD:refs/heads/$branch", "$branch`:$branch", "refs/heads/$branch`:refs/heads/$branch")
}

function Test-IsSafeGhPrUpdateBranchCommand {
    param([AllowNull()][string]$Command)
    if ([string]::IsNullOrWhiteSpace($Command)) { return $false }
    $match = [regex]::Match($Command, '(?is)^\s*gh(?:\.exe)?\s+pr\s+update-branch(?<tail>.*?)\s*$')
    if (-not $match.Success) { return $false }
    $tokens = @(Get-ShellCommandTokens $match.Groups['tail'].Value)
    foreach ($token in $tokens) {
        if ($token -eq '--rebase') { continue }
        return $false
    }
    $true
}

function Get-KubectlCommandKind {
    param([AllowNull()][string]$Command)
    if ([string]::IsNullOrWhiteSpace($Command)) { return $null }
    $match = [regex]::Match($Command, '(?is)^\s*kubectl(?:\.exe)?\s+(?<tail>.+?)\s*$')
    if (-not $match.Success) { return $null }
    $tokens = @(Get-ShellCommandTokens $match.Groups['tail'].Value)
    $valueOptions = @(
        '--as', '--as-group', '--cache-dir', '--certificate-authority', '--client-certificate', '--client-key',
        '--cluster', '--context', '--kubeconfig', '--namespace', '-n', '--request-timeout', '--server',
        '--tls-server-name', '--token', '--user', '--v'
    )
    $verbIndex = -1
    for ($index = 0; $index -lt $tokens.Count; $index++) {
        $token = [string]$tokens[$index]
        if ($token -in $valueOptions) { $index++; continue }
        if ($token.StartsWith('-')) { continue }
        $verbIndex = $index
        break
    }
    if ($verbIndex -lt 0) { return 'production-shell' }
    $verb = ([string]$tokens[$verbIndex]).ToLowerInvariant()
    $subcommand = if ($verbIndex + 1 -lt $tokens.Count) { ([string]$tokens[$verbIndex + 1]).ToLowerInvariant() } else { '' }
    if ($verb -eq 'config') { return $(if ($subcommand -in @('current-context', 'get-contexts', 'view')) { 'read' } else { 'production-shell' }) }
    if ($verb -eq 'auth') { return $(if ($subcommand -in @('can-i', 'whoami')) { 'read' } else { 'production-shell' }) }
    if ($verb -in @(
        'api-resources', 'api-versions', 'cluster-info', 'completion', 'describe', 'diff', 'explain',
        'get', 'help', 'logs', 'options', 'top', 'version', 'wait'
    )) { return 'read' }
    'production-shell'
}

function Test-IsRawFileMutationCommand {
    param([AllowNull()][string]$Command)
    if ([string]::IsNullOrWhiteSpace($Command)) { return $false }
    $powerShell = '(?i)\b(Set-Content|Add-Content|Out-File|Remove-Item|Move-Item|Copy-Item|New-Item)\b'
    $posix = '(?i)(?:^|[;&|]\s*|\s)(rm|mv|cp|mkdir|touch)(?:\.exe)?(?=\s|$)|\bsed(?:\.exe)?\b[^\r\n;|&]*\s-i(?:[^\s]*)?(?=\s|$)'
    $redirection = '(^|\s)(>>?|2>)\s*[^&]'
    $Command -match "$powerShell|$posix|$redirection"
}

function Get-ToolClassification {
    param([Parameter(Mandatory)][string]$ToolName, [AllowNull()]$ToolInput)
    $command = Get-CommandText $ToolInput
    if ($ToolName -eq 'Bash' -and (Test-IsQualityControlCommand $command)) { return @{ kind = 'management'; command = $command } }
    if ($ToolName -match '^(Agent|spawn_agent)$') { return @{ kind = 'delegation'; command = $command } }
    if ($ToolName -match '^(send_message|interrupt_agent)$') { return @{ kind = 'delegation-control'; command = $command } }
    if ($ToolName -match '^(apply_patch|Edit|Write)$') { return @{ kind = 'write'; command = $command } }
    if ($ToolName -eq 'Bash') {
        $readPattern = '(?i)^\s*(rg\b|git\s+(status|diff|log|show|rev-parse|branch\s+--show-current|remote\s+(-v|get-url)|ls-files|ls-tree|cat-file)\b|gh\s+pr\s+(view|status|checks|diff|list)\b|gh\s+(issue|repo|run|workflow)\s+(view|list|status|watch)\b|gh\s+search\b|gh\s+auth\s+status\b|gh\s+(--version|version)\b|Get-Content\b|Get-ChildItem\b|Get-Item\b|Test-Path\b|Resolve-Path\b|Get-FileHash\b|Select-String\b|where\.exe\b|codex\s+(--version|features\s+list|plugin\s+list|doctor)\b)'
        $validatePattern = '(?i)(run-contract-tests\.ps1|artifact-validator\.ps1|quick_validate\.py|validate_plugin\.py|\bpytest\b|\bPester\b|\bnpm\s+(run\s+)?test\b|\bpnpm\s+(run\s+)?test\b|\bdotnet\s+test\b|\bcargo\s+test\b|\bgit\s+diff\s+--check\b)'
        $productionPattern = '(?i)\b(terraform\s+apply|ansible-playbook|gh\s+pr\s+merge|deploy|release\s+promote)\b'
        $externalWritePattern = '(?i)\b(Invoke-RestMethod|Invoke-WebRequest|irm|iwr)\b.*\b(POST|PUT|PATCH|DELETE)\b|\b(ssh|scp|rsync)\b'
        $writePattern = '(?i)\b(git\s+(merge|rebase|reset|clean)|npm\s+(install|uninstall)|pnpm\s+(add|remove|install)|yarn\s+(add|remove|install)|pip\s+install)\b'
        $kubectlKind = Get-KubectlCommandKind $command
        if ((Test-IsDangerousGitPush $command) -or $kubectlKind -eq 'production-shell' -or $command -match '(?i)^\s*git\s+(reset|clean|checkout|restore|switch)\b' -or $command -match $productionPattern) { return @{ kind = 'production-shell'; command = $command } }
        if ($command -match '(?i)\bgit\s+commit\b') {
            if (-not (Test-IsSafeGitCommitCommand $command)) { return @{ kind = 'production-shell'; command = $command } }
            return @{ kind = 'commit'; command = $command }
        }
        if ($command -match '(?i)\bgit\s+push\b') { return @{ kind = 'push'; command = $command } }
        if ($command -match '(?i)\bgit\s+add\b') { return @{ kind = 'vcs-stage'; command = $command } }
        if ($command -match '(?i)^\s*gh\s+pr\s+update-branch\b') { return @{ kind = 'push'; command = $command } }
        if ($command -match '(?i)^\s*gh\s+pr\s+(create|edit|comment|review|ready|close|reopen)\b') { return @{ kind = 'pr-write'; command = $command } }
        if ((Test-IsCurlExternalWrite $command) -or (Test-IsGhApiExternalWrite $command) -or $command -match $externalWritePattern) { return @{ kind = 'external-write'; command = $command } }
        if ($command -match $validatePattern) { return @{ kind = 'validate'; command = $command } }
        if ((Test-IsRawFileMutationCommand $command) -or $command -match $writePattern) { return @{ kind = 'write'; command = $command } }
        if ($kubectlKind -eq 'read') { return @{ kind = 'read'; command = $command } }
        if ($command -match '(?i)^\s*curl(?:\.exe)?\b' -and $command -notmatch '(?i)(?:^|\s)(?:-o|--output|-O|--remote-name|-T|--upload-file)(?:\s|=|$)') { return @{ kind = 'read'; command = $command } }
        if ($command -match $readPattern) { return @{ kind = 'read'; command = $command } }
        if ($command -match '(?i)^\s*gh\s+api\b') { return @{ kind = 'read'; command = $command } }
        if ($command -match '(?i)^\s*gh\b') { return @{ kind = 'external-write'; command = $command } }
        if ($command -match '(?i)^\s*git\b') { return @{ kind = 'production-shell'; command = $command } }
        return @{ kind = 'unclassified-shell'; command = $command }
    }
    if ($ToolName -match '^(view_image|get_goal|list_mcp_resources|list_mcp_resource_templates|read_mcp_resource|codex_app__read_thread_terminal)$') {
        return @{ kind = 'read'; command = $command }
    }
    if ($ToolName -match '^mcp__' -or $ToolName -match '__') {
        if ($ToolName -match '(?i)(merge_pull_request|enable_auto_merge|deploy|release|promote)') { return @{ kind = 'external-write'; command = $command } }
        if ($ToolName -match '(?i)(create|update|edit)_pull_request|pull_request_(create|update|edit|comment|review)|create_pull_request_review|submit_pull_request_review|request_reviewers|add_(issue_)?comment') { return @{ kind = 'pr-write'; command = $command } }
        if ($ToolName -match '(?i)(^|__|_)(create|update|delete|remove|add|write|send|post|put|patch|merge|deploy|publish|approve|close|archive|move|copy|set|enable|disable|rerun|request)(_|$)') { return @{ kind = 'external-write'; command = $command } }
        if ($ToolName -match '(?i)(^|__)(get|list|read|search|find|status|inspect|view|query|fetch|open)(_|$)') { return @{ kind = 'read'; command = $command } }
        return @{ kind = 'external-write'; command = $command }
    }
    if ($ToolName -match '^(update_plan|request_user_input|list_agents|wait_agent)$') { return @{ kind = 'coordination'; command = $command } }
    return @{ kind = 'execute'; command = $command }
}

function Get-ToolWorkdir {
    param([AllowNull()]$ToolInput, [Parameter(Mandatory)][string]$Fallback)
    if ($ToolInput -is [hashtable]) {
        foreach ($key in @('workdir', 'cwd')) {
            if ($ToolInput.ContainsKey($key) -and $ToolInput[$key]) { return [IO.Path]::GetFullPath([string]$ToolInput[$key]) }
        }
    }
    [IO.Path]::GetFullPath($Fallback)
}

function Get-ShellCommandTokens {
    param([AllowNull()][string]$Command)
    if ([string]::IsNullOrWhiteSpace($Command)) { return @() }
    $tokens = @()
    foreach ($match in [regex]::Matches($Command, '"(?:\\.|[^"])*"|''[^'']*''|\S+')) {
        $value = $match.Value
        if ($value.Length -ge 2 -and (($value[0] -eq '"' -and $value[$value.Length - 1] -eq '"') -or ($value[0] -eq "'" -and $value[$value.Length - 1] -eq "'"))) {
            $value = $value.Substring(1, $value.Length - 2)
        }
        $tokens += $value
    }
    @($tokens)
}

function Get-GitAddFiles {
    param([AllowNull()][string]$Command, [Parameter(Mandatory)][string]$Cwd)
    if ([string]::IsNullOrWhiteSpace($Command)) { return @() }
    $match = [regex]::Match($Command, '(?is)^\s*git(?:\.exe)?\s+add(?:\s+(?<tail>.*))?$')
    if (-not $match.Success) { return @() }
    $tokens = @(Get-ShellCommandTokens $match.Groups['tail'].Value)
    if ($tokens.Count -eq 0) { return @() }
    $files = @()
    $endOptions = $false
    foreach ($token in $tokens) {
        if (-not $endOptions -and $token -eq '--') { $endOptions = $true; continue }
        if (-not $endOptions -and $token -match '^--chmod=[+-]x$') { continue }
        if (-not $endOptions -and $token.StartsWith('-')) { return @() }
        if ($token -in @('.', '..') -or $token -match '[*?\[]' -or $token.StartsWith(':(')) { return @() }
        $value = $token
        if (-not [IO.Path]::IsPathRooted($value)) { $value = Join-Path $Cwd $value }
        if (Test-Path -LiteralPath $value -PathType Container) { return @() }
        $files += [IO.Path]::GetFullPath($value)
    }
    @($files | Select-Object -Unique)
}

function Test-HasShellCommandChaining {
    param([AllowNull()][string]$Command)
    if ([string]::IsNullOrWhiteSpace($Command)) { return $false }
    $Command -match '[\r\n;`]|&&|\|\||(?<!\|)\|(?!\|)'
}

function Get-PathStringComparison {
    if ($env:FIRST_PASS_QUALITY_FORCE_CASE_SENSITIVE -eq '1') { return [StringComparison]::Ordinal }
    if ([OperatingSystem]::IsWindows()) { return [StringComparison]::OrdinalIgnoreCase }
    [StringComparison]::Ordinal
}

function Test-PathHasReparseComponent {
    param([Parameter(Mandatory)][string]$Candidate, [Parameter(Mandatory)][string]$Root)
    $candidateFull = [IO.Path]::GetFullPath($Candidate).TrimEnd('\', '/')
    $rootFull = [IO.Path]::GetFullPath($Root).TrimEnd('\', '/')
    $comparison = Get-PathStringComparison
    $paths = [Collections.Generic.List[string]]::new()
    $paths.Add($rootFull)
    $relative = [IO.Path]::GetRelativePath($rootFull, $candidateFull)
    if ($relative -ne '.') {
        $current = $rootFull
        foreach ($segment in $relative.Split([IO.Path]::DirectorySeparatorChar, [StringSplitOptions]::RemoveEmptyEntries)) {
            $current = Join-Path $current $segment
            $paths.Add($current)
        }
    }
    foreach ($path in $paths) {
        if ($env:FIRST_PASS_QUALITY_TEST_DATA -and $env:FIRST_PASS_QUALITY_TEST_REPARSE_COMPONENT -and $path.Equals([IO.Path]::GetFullPath($env:FIRST_PASS_QUALITY_TEST_REPARSE_COMPONENT).TrimEnd('\', '/'), $comparison)) {
            return $true
        }
        try {
            $attributes = [IO.File]::GetAttributes($path)
            if (($attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { return $true }
        } catch [IO.FileNotFoundException] {
            continue
        } catch [IO.DirectoryNotFoundException] {
            continue
        } catch {
            return $true
        }
    }
    $false
}

function Test-PathWithinScope {
    param([Parameter(Mandatory)][string]$Candidate, [Parameter(Mandatory)][object[]]$Roots)
    $candidateFull = [IO.Path]::GetFullPath($Candidate).TrimEnd('\', '/')
    $comparison = Get-PathStringComparison
    foreach ($root in $Roots) {
        if (-not $root) { continue }
        $rootFull = [IO.Path]::GetFullPath([string]$root).TrimEnd('\', '/')
        if ($candidateFull.Equals($rootFull, $comparison)) {
            if (-not (Test-PathHasReparseComponent -Candidate $candidateFull -Root $rootFull)) { return $true }
            continue
        }
        $prefix = $rootFull + [IO.Path]::DirectorySeparatorChar
        if ($candidateFull.StartsWith($prefix, $comparison) -and -not (Test-PathHasReparseComponent -Candidate $candidateFull -Root $rootFull)) { return $true }
    }
    $false
}

function Get-ApplyPatchFiles {
    param([AllowNull()]$ToolInput, [Parameter(Mandatory)][string]$Cwd)
    $text = ''
    $files = @()
    if ($ToolInput -is [hashtable]) {
        foreach ($key in @('file_path', 'filePath', 'path')) {
            if (-not $ToolInput.ContainsKey($key) -or -not $ToolInput[$key]) { continue }
            $value = [string]$ToolInput[$key]
            if (-not [IO.Path]::IsPathRooted($value)) { $value = Join-Path $Cwd $value }
            $files += [IO.Path]::GetFullPath($value)
        }
        foreach ($key in @('patch', 'input')) {
            if ($ToolInput.ContainsKey($key) -and $ToolInput[$key]) { $text = [string]$ToolInput[$key]; break }
        }
    } elseif ($ToolInput) { $text = [string]$ToolInput }
    foreach ($match in [regex]::Matches($text, '(?m)^\*\*\* (?:Update|Add|Delete) File:\s*(.+?)\s*$')) {
        $value = $match.Groups[1].Value.Trim()
        if (-not [IO.Path]::IsPathRooted($value)) { $value = Join-Path $Cwd $value }
        $files += [IO.Path]::GetFullPath($value)
    }
    foreach ($match in [regex]::Matches($text, '(?m)^\*\*\* Move to:\s*(.+?)\s*$')) {
        $value = $match.Groups[1].Value.Trim()
        if (-not [IO.Path]::IsPathRooted($value)) { $value = Join-Path $Cwd $value }
        $files += [IO.Path]::GetFullPath($value)
    }
    @($files | Select-Object -Unique)
}

function Get-DirtyFiles {
    param([Parameter(Mandatory)][string]$Cwd)
    try {
        $root = Get-GitRoot -Cwd $Cwd
        if (-not $root) { return @() }
        $items = @()
        foreach ($line in @(& git -C $root status --porcelain=v1 --untracked-files=all 2>$null)) {
            if ($line.Length -lt 4) { continue }
            $relative = $line.Substring(3).Trim()
            if ($relative -match ' -> ') { $relative = ($relative -split ' -> ')[-1] }
            $relative = $relative.Trim('"')
            $items += [IO.Path]::GetFullPath((Join-Path $root $relative))
        }
        @($items | Select-Object -Unique)
    } catch { @() }
}

function Get-StagedFiles {
    param([Parameter(Mandatory)][string]$Cwd)
    if ($env:FIRST_PASS_QUALITY_TEST_DATA -and $env:FIRST_PASS_QUALITY_TEST_STAGED_FILES) {
        return @(Split-Values $env:FIRST_PASS_QUALITY_TEST_STAGED_FILES | ForEach-Object { [IO.Path]::GetFullPath($_) })
    }
    try {
        $root = Get-GitRoot -Cwd $Cwd
        if (-not $root) { return @() }
        $items = @()
        foreach ($relative in @(& git -C $root diff --cached --name-only --no-renames --diff-filter=ACDMRTUXB 2>$null)) {
            if (-not $relative) { continue }
            $items += [IO.Path]::GetFullPath((Join-Path $root ([string]$relative).Trim('"')))
        }
        @($items | Select-Object -Unique)
    } catch { @() }
}

function Get-RequiredAction {
    param([Parameter(Mandatory)][hashtable]$Classification)
    $command = [string]$Classification.command
    switch ([string]$Classification.kind) {
        'read' { 'read' }
        'write' { 'write' }
        'vcs-stage' { 'write' }
        'commit' { 'commit' }
        'push' { 'push' }
        'pr-write' { 'pr' }
        'validate' { 'validate' }
        'execute' { 'execute' }
        'unclassified-shell' { 'unscoped-shell' }
        'delegation' { 'delegate' }
        'delegation-control' { 'delegate' }
        'external-write' { 'production' }
        'production-shell' { 'production' }
        default { $null }
    }
}

function Test-ProductionLockMatches {
    param(
        [Parameter(Mandatory)][hashtable]$Lock,
        [Parameter(Mandatory)][string]$ToolName,
        [AllowNull()]$ToolInput
    )
    if ([string]$Lock.wrapperToolName -ne $ToolName) { return $false }
    $inputHash = Get-ToolInputHash $ToolInput
    if ([string]$Lock.expectedToolInputHash -ne $inputHash) { return $false }
    $actualStableId = Get-NestedValue -Value $ToolInput -Path ([string]$Lock.stableIdField)
    if ($null -eq $actualStableId -or (Get-Hash ([string]$actualStableId)) -ne [string]$Lock.stableIdHash) { return $false }
    if ($Lock.projectIdField) {
        $actualProjectId = Get-NestedValue -Value $ToolInput -Path ([string]$Lock.projectIdField)
        if ($null -eq $actualProjectId -or (Get-Hash ([string]$actualProjectId)) -ne [string]$Lock.projectIdHash) { return $false }
    }
    $true
}

function New-DelegationAssignment {
    param([string]$Outcome, [string]$Scope, [string]$TurnId, [string]$TaskName)
    @{
        taskName = $TaskName
        outcome = Get-NormalizedText $Outcome 500
        scope = Get-NormalizedText $Scope 500
        authorizedAt = Get-UtcNow
        authorityTurnIdHash = (Get-Hash $TurnId).Substring(0, 24)
        started = $false
        completed = $false
        verified = $false
        toolUseId = $null
        inputHash = $null
        nativeTaskName = $null
        transcriptPath = $null
        launchInvalid = $false
        completedAt = $null
        completedToolSequence = $null
        verifiedAt = $null
        verifiedCompletion = $null
        verifiedTranscriptLength = 0L
        transcriptHeaderHash = $null
    }
}

function Get-DelegationTranscriptPath {
    param([AllowNull()][string]$Path)
    if ($Path -and [IO.Path]::IsPathFullyQualified($Path)) { return [IO.Path]::GetFullPath($Path) }
    $null
}

function Test-IsNativeDelegation {
    param([string]$ToolName, [AllowNull()]$ToolInput)
    $ToolName -eq 'spawn_agent' -or ($ToolName -eq 'Agent' -and $ToolInput -is [Collections.IDictionary] -and $ToolInput.Contains('task_name'))
}

function Test-ParentVerificationTool {
    param([hashtable]$HookData, [string]$Kind)
    -not $HookData['agent_id'] -and $HookData['tool_use_id'] -and $Kind -in @('read', 'execute', 'validate') -and
        $HookData['tool_name'] -notin @('followup_task', 'send_message', 'interrupt_agent')
}

function Save-ParentVerificationStart {
    param([hashtable]$State, [string]$Path, [hashtable]$HookData, [string]$Kind)
    if (-not (Test-ParentVerificationTool $HookData $Kind)) { return }
    $id = [string]$HookData.tool_use_id
    if ($State.pendingDelegationChecks.ContainsKey($id) -or $id -cin $State.observedDelegationCheckIds) { return }
    if (-not ($State.delegations | Where-Object { $_.started -and $_.nativeTaskName })) { return }
    $transcript = Get-DelegationTranscriptPath $HookData['transcript_path']
    if (-not $transcript) { return }
    $State.pendingDelegationChecks[$id] = @{
        startedAt = Get-UtcNow
        transcriptPath = $transcript
        toolName = [string]$HookData.tool_name
        inputHash = Get-ToolInputHash $HookData.tool_input
    }
    Write-State -Path $Path -State $State
}

function Test-IsConfirmedAgentResult {
    param([AllowNull()]$Response)
    if (-not (Get-ToolSuccess $Response)) { return $false }
    if ($Response -is [Collections.IDictionary]) {
        if ($Response.Contains('success')) { return $Response['success'] -is [bool] -and $Response['success'] }
        if ($Response.Contains('is_error')) { return $Response['is_error'] -is [bool] -and -not $Response['is_error'] }
        $exitCode = if ($Response.Contains('exit_code')) { $Response['exit_code'] } else { $Response['exitCode'] }
        return ($exitCode -is [int] -or $exitCode -is [long]) -and $exitCode -eq 0
    }
    if ($Response -isnot [string]) { return $false }
    foreach ($label in @('OUTCOME:', 'EVIDENCE:', 'CHANGED_FILES:', 'LIMITATIONS:', 'PARENT_VERIFY:')) {
        if ($Response -notmatch ('(?im)^\s*' + [regex]::Escape($label))) { return $false }
    }
    $true
}

function Test-DelegationPathMatches {
    param([string]$Expected, [string]$Actual)
    $Expected -and $Actual -and $Expected.Equals($Actual, (Get-PathStringComparison))
}

function Read-DelegationActivities {
    param([hashtable]$Assignment, [string]$Session)
    if ($Assignment.launchInvalid -or -not $Assignment.transcriptPath) { return }
    try {
        # Codex keeps the parent rollout open while the hook runs on Windows.
        $stream = [IO.File]::Open($Assignment.transcriptPath, 'Open', 'Read', 'ReadWrite')
        try {
            $length = $stream.Length
            if ($length -lt $Assignment.verifiedTranscriptLength) { return }
            $reader = [IO.StreamReader]::new($stream, [Text.UTF8Encoding]::new($false, $true))
            try {
                $header = $reader.ReadLine()
                if (-not $header) { return }
                $meta = $header | ConvertFrom-Json -AsHashtable
                if ($meta['type'] -cne 'session_meta' -or $meta['payload']['id'] -cne $Session) { return }
                $headerHash = Get-Hash $header
                if ($Assignment.transcriptHeaderHash -and $headerHash -cne $Assignment.transcriptHeaderHash) { return }
                $activities = [Collections.Generic.List[hashtable]]::new()
                while ($null -ne ($line = $reader.ReadLine())) {
                    if (-not $line.StartsWith('{') -or -not $line.EndsWith('}')) { return }
                    if (-not $line.Contains('"SubAgentActivity"')) { continue }
                    $row = $line | ConvertFrom-Json -AsHashtable
                    if ($row -isnot [Collections.IDictionary]) { return }
                    if ($row['type'] -cne 'event_msg') { continue }
                    $payload = $row['payload']
                    if ($payload['type'] -cne 'item_completed' -or $payload['thread_id'] -cne $Session) { continue }
                    $item = $payload['item']
                    if ($item['type'] -cne 'SubAgentActivity') { continue }
                    $activity = @{
                        id = $item['id']
                        kind = $item['kind']
                        child = $item['agent_thread_id']
                        path = $item['agent_path']
                        timestamp = $row['timestamp']
                    }
                    $activities.Add($activity)
                }
            } finally { $reader.Dispose() }
        } finally { $stream.Dispose() }
        return @{ activities = $activities; length = $length; headerHash = $headerHash }
    } catch {
        # Missing, unreadable, and malformed rollout data cannot establish a child identity.
        return
    }
}

function Find-DelegationStart {
    param([hashtable]$Assignment, [string]$Session, $Activities)
    $starts = @($Activities | Where-Object { $_.id -ceq $Assignment.toolUseId })
    if ($starts.Count -eq 0) { return }
    $start = $starts[0]
    if ($start.kind -cne 'started' -or $start.child -isnot [string] -or -not $start.child -or $start.child -ceq $Session -or
        $start.path -isnot [string] -or -not $start.path.StartsWith('/') -or $start.path.Split('/')[-1] -cne $Assignment.nativeTaskName -or
        -not $start.timestamp) { return }
    try {
        $startTime = [DateTimeOffset]$start.timestamp
        foreach ($activity in $Activities) {
            if ($activity.id -ceq $Assignment.toolUseId) {
                if ($activity.kind -cne $start.kind -or $activity.child -cne $start.child -or $activity.path -cne $start.path -or $activity.timestamp -cne $start.timestamp) { return }
            } elseif (($activity.child -ceq $start.child -or $activity.path -ceq $start.path) -and
                [DateTimeOffset]$activity.timestamp -ge $startTime -and
                ($activity.kind -ceq 'started' -or $activity.child -cne $start.child -or $activity.path -cne $start.path)) { return }
        }
        return $start
    } catch {
        # An invalid timestamp makes the launch order ambiguous.
        return
    }
}

function Get-DelegationCompletion {
    param([hashtable]$Assignment, [string]$Session)
    $transcript = Read-DelegationActivities -Assignment $Assignment -Session $Session
    if (-not $transcript) { return }
    $start = Find-DelegationStart -Assignment $Assignment -Session $Session -Activities $transcript.activities
    if (-not $start) { return }
    try {
        $seen = [Collections.Generic.Dictionary[string, hashtable]]::new([StringComparer]::Ordinal)
        $completion = $null
        $startTime = [DateTimeOffset]$start.timestamp
        $latestTime = $startTime
        foreach ($activity in $transcript.activities) {
            if ($activity.id -cne $Assignment.toolUseId -and $activity.child -cne $start.child -and $activity.path -cne $start.path) { continue }
            if ($activity.id -isnot [string] -or -not $activity.id -or $activity.kind -isnot [string] -or
                $activity.child -isnot [string] -or $activity.path -isnot [string] -or -not $activity.timestamp) { return }
            $activityTime = [DateTimeOffset]$activity.timestamp
            if ($activityTime -lt $startTime -and $activity.id -cne $Assignment.toolUseId) { continue }
            if ($activity.child -cne $start.child -or $activity.path -cne $start.path) { return }
            if ($seen.ContainsKey($activity.id)) {
                $previous = $seen[$activity.id]
                if ($previous.kind -cne $activity.kind -or $previous.timestamp -cne $activity.timestamp) { return }
                continue
            }
            $seen.Add($activity.id, $activity)
            if ($activity.id -ceq $Assignment.toolUseId) { continue }
            if (-not $seen.ContainsKey($Assignment.toolUseId) -or $activity.kind -ceq 'started') { return }
            if ($activityTime -lt $latestTime) { continue }
            # A later interaction or a non-success activity invalidates the earlier handoff.
            $completion = if ($activityTime -gt $latestTime -and $activity.kind -ceq 'completed') { $activity } else { $null }
            $latestTime = $activityTime
        }
        if ($completion) {
            return @{
                id = Get-ToolInputHash @{ start = $start; completion = $completion }
                at = $latestTime
                transcriptLength = $transcript.length
                headerHash = $transcript.headerHash
            }
        }
    } catch {
        # Missing, unreadable, and malformed rollout data cannot establish completion.
        return
    }
}

function Test-DelegationVerified {
    param([hashtable]$Assignment, [string]$Session)
    if (-not $Assignment.verified) { return $false }
    if (-not $Assignment.nativeTaskName) { return $true }
    $current = Get-DelegationCompletion -Assignment $Assignment -Session $Session
    $current -and $current.id -ceq $Assignment.verifiedCompletion
}

function Test-PendingNativeDelegation {
    param([hashtable]$State)
    foreach ($assignment in $State.delegations) {
        if ($assignment.nativeTaskName -and -not $assignment.launchInvalid -and -not (Test-DelegationVerified -Assignment $assignment -Session $State.sessionId)) { return $true }
    }
    $false
}

function Test-DelegationControlTarget {
    param([hashtable]$State, [hashtable]$HookData)
    if ($HookData['agent_id']) { return $false }
    $target = Get-NestedValue -Value $HookData.tool_input -Path 'target'
    if ($target -isnot [string] -or -not $target) { return $false }
    $name = $target.Split('/')[-1]
    $assignments = @($State.delegations | Where-Object { $_.nativeTaskName -ceq $name })
    if ($assignments.Count -ne 1) { return $false }
    $assignment = $assignments[0]
    $path = Get-DelegationTranscriptPath $HookData['transcript_path']
    if (-not (Test-DelegationPathMatches $assignment.transcriptPath $path)) { return $false }
    $transcript = Read-DelegationActivities -Assignment $assignment -Session $State.sessionId
    if (-not $transcript) { return $false }
    $start = Find-DelegationStart -Assignment $assignment -Session $State.sessionId -Activities $transcript.activities
    $start -and ($target -ceq $assignment.nativeTaskName -or $target -ceq $start.path)
}

function Get-ReadinessProblems {
    param([Parameter(Mandatory)][hashtable]$State)
    $problems = [Collections.Generic.List[string]]::new()
    if (-not $State.task) { $problems.Add('Task Lock is missing.') }
    if ($State.ContainsKey('failedWritePending') -and $State.failedWritePending) { $problems.Add('A failed write still requires recovery verification.') }
    foreach ($assignment in $State.delegations) {
        if (-not (Test-DelegationVerified -Assignment $assignment -Session $State.sessionId)) {
            $problems.Add('Delegated work has not been independently verified by the parent.')
            break
        }
    }
    foreach ($name in @('clarification', 'context', 'risk')) {
        if ([string]$State.gates[$name] -ne 'passed') { $problems.Add("Gate '$name' is not passed.") }
    }
    if ([string]$State.gates.workflow -notin @('passed', 'not_required')) { $problems.Add('Workflow gate is not terminal-success.') }
    if ([string]$State.gates.publish -notin @('passed', 'not_required')) { $problems.Add('Publish gate is not terminal-success.') }
    if ([string]$State.gates.acceptance -ne 'passed') { $problems.Add('Acceptance gate is not passed.') }
    if ([string]$State.gates.selfReview -ne 'passed') { $problems.Add('Self-review gate is not passed.') }
    if ([string]$State.gates.review -notin @('passed', 'not_required')) { $problems.Add('Review gate is not terminal-success.') }
    if ($State.task) {
        foreach ($criterion in @($State.task.doneWhen)) {
            $latest = @($State.evidence | Where-Object {
                $_.criterionId -eq $criterion.id -and
                (-not $State.lastWriteToolUseId -or $_.toolUseId -ne $State.lastWriteToolUseId) -and
                (-not $State.lastWriteToolSequence -or [int]$_.toolSequence -gt [int]$State.lastWriteToolSequence)
            } | Sort-Object toolSequence -Descending | Select-Object -First 1)
            if ($latest.Count -eq 0 -or [string]$latest[0].status -ne 'passed') { $problems.Add("Criterion '$($criterion.id)' has no passed evidence.") }
        }
        if ($State.lastWriteToolUseId) {
            $writeEvidence = @($State.evidence | Where-Object { $_.toolUseId -eq $State.lastWriteToolUseId -and $_.status -eq 'passed' })
            if ($writeEvidence.Count -eq 0) { $problems.Add('The latest write has no passed evidence bound to its tool use id.') }
        }
        if ($State.task.mode -eq 'production') {
            if (@($State.entityLocks | Where-Object { $_.intent -eq 'write' }).Count -eq 0) { $problems.Add('Production write Entity Lock is missing.') }
            if ($State.pendingProduction) { $problems.Add('Production outcome is still pending or unknown.') }
            if (-not $State.lastProduction -or $State.lastProduction.status -ne 'succeeded') { $problems.Add('No successful one-shot production result is recorded.') }
        }
    }
    @($problems)
}

function Get-ToolSuccess {
    param([AllowNull()]$Response)
    if ($null -eq $Response) { return $false }
    if ($Response -is [hashtable]) {
        foreach ($key in @('exit_code', 'exitCode')) {
            if ($Response.ContainsKey($key)) { return ([int]$Response[$key] -eq 0) }
        }
        if ($Response.ContainsKey('success')) { return [bool]$Response.success }
        if ($Response.ContainsKey('is_error')) { return -not [bool]$Response.is_error }
        if ($Response.ContainsKey('error') -and $Response.error) { return $false }
    }
    if ($Response -is [string]) {
        if ($Response -match '(?i)Exit\s+code:\s*(-?\d+)') { return ([int]$Matches[1] -eq 0) }
        if ($Response -match '(?i)\b(script|command|tool)\s+(failed|error)\b') { return $false }
    }
    $true
}

function Invoke-SessionStart {
    param([Parameter(Mandatory)][hashtable]$HookData, [Parameter(Mandatory)][string]$Root)
    $id = [string]$HookData.session_id
    $corruptBox = @{ value = $false }
    Invoke-WithSessionLock -Id $id -Operation {
        $path = Get-StatePath -Root $Root -Id $id
        $state = Read-State $path
        if (-not $state -and (Test-Path -LiteralPath $path)) { $corruptBox.value = $true; return }
        if (-not $state) { $state = New-State $HookData }
        if ($HookData.ContainsKey('turn_id')) { $state.turnId = [string]$HookData.turn_id }
        $state.model = [string]$HookData.model
        $state.cwd = [string]$HookData.cwd
        Write-State -Path $path -State $state
        Set-CurrentSessionIndex -Root $Root -State $state
    }
    if ($corruptBox.value) {
        return @{ systemMessage = 'First-pass quality: the session state file exists but cannot be read; failing closed. Repair or remove the corrupt state file (tools stay denied until then).' }
    }
    @{
        hookSpecificOutput = @{
            hookEventName = 'SessionStart'
            additionalContext = 'First-Pass Quality enforcement is active. Stable trivial no-tool prompts may be answered directly when project rules allow it. Otherwise, create an audited Task Lock for a fully specified task or ask one clarification question, and create the Task Lock before non-management tools.'
        }
    }
}

function Invoke-UserPromptSubmit {
    param([Parameter(Mandatory)][hashtable]$HookData, [Parameter(Mandatory)][string]$Root)
    $id = [string]$HookData.session_id
    $prompt = [string]$HookData.prompt
    $outputBox = @{ value = @{} }
    Invoke-WithSessionLock -Id $id -Operation {
        $path = Get-StatePath -Root $Root -Id $id
        $state = Read-State $path
        if (-not $state -and (Test-Path -LiteralPath $path)) {
            $outputBox.value = @{ systemMessage = 'First-pass quality: the session state file exists but cannot be read; failing closed. Repair or remove the corrupt state file (tools stay denied until then).' }
            return
        }
        if (-not $state) { $state = New-State $HookData }
        if ([string]$state.status -in @('ready', 'partial', 'blocked', 'unknown')) {
            if (Test-PendingNativeDelegation $state) {
                $state.status = 'active'
                $state.phase = 'task_locked'
                $state.stopOverride = $false
            } else {
                $previous = $state
                $state = New-State $HookData
                $state.phase = 'needs_task_decision'
                $state.previousTaskHash = if ($previous.task) { Get-Hash (($previous.task | ConvertTo-Json -Depth 12 -Compress)) } else { $null }
            }
        }
        $state.turnId = [string]$HookData.turn_id
        $state.model = [string]$HookData.model
        $state.cwd = [string]$HookData.cwd
        $state.promptCount = [int]$state.promptCount + 1
        $state.confirmationCandidate = $false
        $state.confirmationTurnId = $null
        $state.delegationCandidate = $false
        $state.delegationCandidateTurnId = $null
        $currentTurnHash = (Get-Hash ([string]$state.turnId)).Substring(0, 24)
        $state.delegations = @($state.delegations | Where-Object { $_.started -or $_.authorityTurnIdHash -ceq $currentTurnHash })
        if ($state.task) {
            $state.task.productionAuthorized = $false
            $state.task.productionAuthorizationTurnIdHash = $null
        }
        $state.lastPromptHash = Get-Hash $prompt
        $state.lastPromptAt = Get-UtcNow
        $state.directAnswerEligible = Test-IsDirectAnswerPrompt $prompt
        $correction = $prompt -match '(?i)(опять|ошиб|не так|не туда|накосяч|ты не сделал|wrong|incorrect)'
        $stopCandidate = [regex]::Replace(
            $prompt,
            "(?i)\b(?:do\s+not|don['’]?t|never)\s+(?:please\s+)?(?:stop|pause)\b|(?i)(?:^|\s)не\s+(?:стоп|stop|pause|останавливайся|останавливай|прекращай)(?=\s|$)",
            ''
        )
        $stop = $stopCandidate -match '(?i)(^|\s)(стоп|оставь|не туда|pause|stop)(\s|$)'
        $negatedConfirm = $prompt -match "(?is)(\b(?:do\s+not|don['’]?t|never)\s+(?:confirm|execute|deploy|run)\b.{0,80}(?:production|продакш|боев)|(?:production|продакш|боев).{0,80}\b(?:not\s+confirmed|do\s+not|don['’]?t|never)\b|(?:^|\s)не\s+(?:подтверждаю|подтверждать|выполняй|делай|запускай)\b.{0,80}(?:production|продакш|боев)|(?:production|продакш|боев).{0,80}(?:^|\s)не\s+(?:подтверждаю|подтверждать|выполняй|делай|запускай)\b)"
        $confirm = -not $negatedConfirm -and $prompt -match '(?is)((подтверждаю|да,?\s*(выполняй|делай|запускай)|confirm(ed)?).{0,60}(production|продакш|боев)|(production|продакш|боев).{0,60}(подтверждаю|выполняй|делай|confirm|execute))'
        $delegationNegated = $prompt -match "(?is)(\b(?:do\s+not|don['’]?t|never)\s+(?:(?:use|start|spawn)\s+(?:any\s+)?(?:sub)?agents?|delegate)\b|\b(?:without|no)\s+(?:subagents?|delegation)\b|(?:^|\s)(?:без\s+(?:субагент|подагент|делег)|не\s+(?:делегируй|используй\s+(?:субагент|подагент))))"
        $delegationRequested = -not $delegationNegated -and $prompt -match '(?is)(субагент|подагент|делегир|параллельн.*агент|subagent|delegate|spawn\s+agent)'
        $autoReview = $prompt -match '(?is)(monster|монстр).*(PR\s*#?\d+).*(base|head).*(checklist|чек)'
        if ($stop) {
            $state.stopOverride = $true
            $outputBox.value = @{ systemMessage = 'Art requested an immediate stop. Stop current work without another commit, push, mutation, or useful extra step.' }
        } elseif ($autoReview -and -not $state.task) {
            $state.autoReview = $true
            $state.clarified = $true
            $state.clarificationSatisfiedBy = 'automated-review'
            $state.specificationBasisHash = Get-Hash ([string]$HookData.prompt)
            $state.phase = 'clarified'
            $state.gates.clarification = 'passed'
            $outputBox.value = @{ hookSpecificOutput = @{ hookEventName = 'UserPromptSubmit'; additionalContext = 'Fully specified automated review detected. Create the review Task Lock now; do not ask the standard clarification question.' } }
        } elseif ($state.phase -eq 'awaiting_clarification' -and $state.directAnswerEligible -and -not $state.task -and [int]$state.tools.count -eq 0) {
            $outputBox.value = @{ hookSpecificOutput = @{ hookEventName = 'UserPromptSubmit'; additionalContext = 'Stable trivial no-tool prompt detected. Answer directly without a Task Lock; do not call tools or mutate state.' } }
        } elseif ($state.phase -eq 'awaiting_clarification' -and $state.clarificationAsked) {
            $state.clarified = $true
            $state.clarificationSatisfiedBy = 'user-answer'
            $state.specificationBasisHash = Get-Hash ([string]$HookData.prompt)
            $state.phase = 'clarified'
            $state.gates.clarification = 'passed'
            $outputBox.value = @{ hookSpecificOutput = @{ hookEventName = 'UserPromptSubmit'; additionalContext = 'Clarification answer received. Create a Task Lock with $first-pass-quality-gate before using tools.' } }
        } elseif ($state.task) {
            $state.contextConfirmed = $false
            $state.gates.context = 'pending'
            $outputBox.value = @{ hookSpecificOutput = @{ hookEventName = 'UserPromptSubmit'; additionalContext = 'New user input arrived during an active Task Lock. Reconcile whether it replaces, extends, or only asks status; run ConfirmContext before the next mutation.' } }
        } elseif ($state.phase -eq 'needs_task_decision') {
            $outputBox.value = @{ hookSpecificOutput = @{ hookEventName = 'UserPromptSubmit'; additionalContext = 'Decide whether this is a continuation. For a clarified continuation create a new Task Lock with -Continuation; otherwise ask one concise clarification question.' } }
        } else {
            $outputBox.value = @{ hookSpecificOutput = @{ hookEventName = 'UserPromptSubmit'; additionalContext = 'New task detected. If the prompt already fixes outcome, scope, and completion criteria with no unresolved product choice, create StartTask with -FullySpecified and -SpecificationBasis. Otherwise ask Art one concise clarification question and wait.' } }
        }
        if ($confirm) {
            $state.confirmationCandidate = $true
            $state.confirmationTurnId = [string]$HookData.turn_id
        }
        if ($delegationRequested) {
            $state.delegationCandidate = $true
            $state.delegationCandidateTurnId = [string]$HookData.turn_id
        }
        Write-State -Path $path -State $state
        Set-CurrentSessionIndex -Root $Root -State $state
        Write-Telemetry -Root $Root -Record @{
            sessionId = $state.sessionId; turnId = $state.turnId; model = $state.model; cwd = $state.cwd
            event = 'UserPromptSubmit'; action = 'classify'; result = if ($stop) { 'stop' } elseif ($confirm) { 'confirm-candidate' } else { 'continue' }
            toolName = ''; phase = $state.phase; status = $state.status; risk = if ($state.task) { $state.task.risk } else { '' }
            userCorrectionDetected = $correction
        }
    }
    $outputBox.value
}

function Invoke-PreToolUse {
    param([Parameter(Mandatory)][hashtable]$HookData, [Parameter(Mandatory)][string]$Root, [switch]$DryRun)
    $id = [string]$HookData.session_id
    $toolName = [string]$HookData.tool_name
    $classification = Get-ToolClassification -ToolName $toolName -ToolInput $HookData.tool_input
    $decisionBox = @{ value = $null }
    Invoke-WithSessionLock -Id $id -Operation {
        $path = Get-StatePath -Root $Root -Id $id
        $state = Read-State $path
        if ($classification.kind -eq 'delegation-control' -and (-not $state -or -not $state.task)) {
            $decisionBox.value = New-PreToolDeny 'Controlling a subagent requires a bounded parent Task Lock.'; return
        }
        if (-not $state) {
            if (Test-Path -LiteralPath $path) {
                # Файл состояния есть, но не читается: это порча, а не отсутствие — fail closed.
                $decisionBox.value = New-PreToolDeny 'Quality state file exists but cannot be read; failing closed. Repair or remove the corrupt state file, then start a new task.'
                return
            }
            # Advisory-режим: состояния нет (старая сессия или hooks появились позже) — не душим работу,
            # но производственные/деструктивные действия блокируем всегда.
            $decisionBox.value = Get-AdvisoryDecision -Classification $classification -Root $Root -Id $id -DryRun:$DryRun -ToolName $toolName -WarnMessage 'First-pass quality: quality state is missing, so mechanical gates run in advisory mode (production actions stay blocked). For full enforcement start a new task and create a Task Lock.'
            return
        }
        if ($state.stopOverride) { $decisionBox.value = New-PreToolDeny 'Art requested stop; no further tool use is allowed.'; return }
        if ($classification.kind -eq 'management') { return }
        if (-not $state.task) {
            # Advisory-режим: Task Lock не создан — предупреждаем один раз, производственное блокируем.
            $decisionBox.value = Get-AdvisoryDecision -Classification $classification -Root $Root -Id $id -DryRun:$DryRun -ToolName $toolName -WarnMessage 'First-pass quality: no Task Lock, so gates run in advisory mode (production actions stay blocked). For strict enforcement run StartTask (audited, or -FullySpecified -SpecificationBasis) after the clarification.'
            return
        }
        if ([string]$state.status -ne 'active' -and $classification.kind -ne 'delegation-control') {
            if (-not (Test-PendingNativeDelegation $state)) {
                # Advisory-режим: прежний замок завершён; новые сообщения не должны блокироваться намертво.
                $decisionBox.value = Get-AdvisoryDecision -Classification $classification -Root $Root -Id $id -DryRun:$DryRun -ToolName $toolName -WarnMessage "First-pass quality: previous Task Lock is terminal ($($state.status)) — advisory mode until a new Task Lock is created (production actions stay blocked)."
                return
            }
            if ($classification.kind -notin @('read', 'validate', 'coordination')) {
                $decisionBox.value = New-PreToolDeny 'Parent verification of the delegated result is required before mutation.'; return
            }
        }
        $requiredAction = Get-RequiredAction -Classification $classification
        if ($requiredAction -and $requiredAction -notin @($state.task.allowedActions)) {
            $decisionBox.value = New-PreToolDeny "Task Lock does not allow action '$requiredAction'."; return
        }
        if ($toolName -eq 'Bash' -and (Test-HasShellCommandChaining ([string]$classification.command))) {
            $decisionBox.value = New-PreToolDeny 'Run one shell command per tool call; chained, piped, multiline, and backtick-composed commands cannot be classified safely.'; return
        }
        if ($classification.kind -in @('read', 'validate')) {
            if (-not $DryRun) { Save-ParentVerificationStart $state $path $HookData $classification.kind }
            return
        }
        if ([string]$HookData.permission_mode -eq 'plan' -and $classification.kind -notin @('coordination', 'read', 'validate')) {
            $decisionBox.value = New-PreToolDeny 'Plan permission mode does not allow implementation or side effects.'; return
        }
        if ($classification.kind -eq 'coordination') { return }
        if (-not $state.contextConfirmed -or $state.gates.context -ne 'passed') {
            $decisionBox.value = New-PreToolDeny 'Context gate is pending after new input or compaction. Run ConfirmContext first.'; return
        }
        if ($state.gates.workflow -notin @('passed', 'not_required')) {
            $decisionBox.value = New-PreToolDeny 'Workflow gate is not passed. Complete/review the required plan before implementation.'; return
        }
        if ($state.gates.risk -ne 'passed') { $decisionBox.value = New-PreToolDeny 'Risk gate is not passed.'; return }
        if ($state.task.mode -eq 'report-only') { $decisionBox.value = New-PreToolDeny 'Task mode is report-only; mutations and execution are not authorized.'; return }
        if ($classification.kind -in @('vcs-stage', 'commit', 'push', 'pr-write') -and $state.task.mode -ne 'pr') {
            $decisionBox.value = New-PreToolDeny 'Version-control publication actions require a PR Task Lock.'; return
        }
        if ($state.failedWritePending) { $decisionBox.value = New-PreToolDeny 'A previous write failed or has unknown outcome. Inspect current state and run AcknowledgeWriteRecovery before another mutation.'; return }
        if ($classification.kind -eq 'delegation-control') {
            if (-not (Test-DelegationControlTarget $state $HookData)) {
                $decisionBox.value = New-PreToolDeny 'The target does not match a trusted native launch in this parent session.'
            }
            return
        }
        if ($classification.kind -eq 'delegation') {
            if ($HookData['agent_id']) { $decisionBox.value = New-PreToolDeny 'This delegation grant belongs to the parent session.'; return }
            $callId = [string]$HookData.tool_use_id
            $native = Test-IsNativeDelegation $toolName $HookData.tool_input
            $nativeName = if ($native) { Get-NestedValue -Value $HookData.tool_input -Path 'task_name' }
            if ($native -and ($nativeName -isnot [string] -or $nativeName -cnotmatch '^[a-z0-9_]+$')) {
                $decisionBox.value = New-PreToolDeny 'A native delegation requires a valid task_name.'; return
            }
            $turnHash = (Get-Hash ([string]$HookData.turn_id)).Substring(0, 24)
            $matches = @($state.delegations | Where-Object {
                $_.authorityTurnIdHash -ceq $turnHash -and (-not $_.taskName -or ($native -and $_.taskName -ceq $nativeName))
            })
            if ($matches.Count -ne 1 -or -not $callId -or [string]$HookData.turn_id -cne [string]$state.turnId) {
                $decisionBox.value = New-PreToolDeny 'This launch does not match a bounded delegation grant from the latest user prompt.'; return
            }
            $assignment = $matches[0]
            $inputHash = Get-ToolInputHash $HookData.tool_input
            if ($assignment.started) {
                if ($DryRun -and $assignment.toolUseId -ceq $callId -and $assignment.inputHash -ceq $inputHash) { return }
                $decisionBox.value = New-PreToolDeny 'This assignment has already used its approved launch.'; return
            }
            if (@($state.delegations | Where-Object { $_.toolUseId -ceq $callId -or ($nativeName -and $_.nativeTaskName -ceq $nativeName) }).Count -gt 0) {
                $decisionBox.value = New-PreToolDeny 'This task name or tool use ID already belongs to a delegated assignment.'; return
            }
            if (-not $DryRun) {
                $assignment.started = $true
                $assignment.toolUseId = $callId
                $assignment.inputHash = $inputHash
                $assignment.nativeTaskName = $nativeName
                if ($native) { $assignment.transcriptPath = Get-DelegationTranscriptPath $HookData['transcript_path'] }
                Write-State -Path $path -State $state
            }
            return
        }
        foreach ($assignment in $state.delegations) {
            if ($assignment.started -and -not $assignment.launchInvalid -and -not (Test-DelegationVerified -Assignment $assignment -Session $id)) {
                $decisionBox.value = New-PreToolDeny 'Parent verification of the delegated result is required before mutation.'; return
            }
        }
        $workdir = Get-ToolWorkdir -ToolInput $HookData.tool_input -Fallback ([string]$HookData.cwd)
        if (-not (Test-PathWithinScope -Candidate $workdir -Roots @($state.task.scopePaths))) {
            $decisionBox.value = New-PreToolDeny "Tool workdir is outside the locked scope: $workdir"; return
        }
        $command = [string]$classification.command
        if ($classification.kind -eq 'production-shell') {
            $decisionBox.value = New-PreToolDeny 'Direct destructive/production/merge/deploy shell mutation is forbidden. Use scoped file tools or the exact registered MCP/API wrapper after Entity Lock and explicit confirmation.'; return
        }
        if ($classification.kind -eq 'external-write' -and $state.task.mode -ne 'production') {
            $decisionBox.value = New-PreToolDeny 'External writes require a production Task Lock, exact Entity Lock, and fresh confirmation.'; return
        }
        if ($classification.kind -eq 'external-write' -and $state.task.mode -eq 'production') {
            $locks = @($state.entityLocks)
            $matching = @($locks | Where-Object { $_.intent -eq 'write' -and (Test-ProductionLockMatches -Lock $_ -ToolName $toolName -ToolInput $HookData.tool_input) })
            if ($matching.Count -ne 1) { $decisionBox.value = New-PreToolDeny 'Production tool name, exact input, stable entity id, or project id does not match one unique Entity Lock.'; return }
            $inputHash = Get-ToolInputHash $HookData.tool_input
            $pendingMatches = $state.pendingProduction -and $state.pendingProduction.toolUseId -eq [string]$HookData.tool_use_id -and $state.pendingProduction.inputHash -eq $inputHash
            if (-not $state.task.productionAuthorized -and -not $pendingMatches) { $decisionBox.value = New-PreToolDeny 'Production operation lacks fresh one-shot confirmation bound to the latest user turn.'; return }
            if (-not $DryRun -and -not $pendingMatches) {
                $state.task.productionAuthorized = $false
                $state.pendingProduction = @{
                    toolUseId = [string]$HookData.tool_use_id
                    toolName = $toolName
                    inputHash = $inputHash
                    lockId = $matching[0].lockId
                    authorizedTurnIdHash = $state.task.productionAuthorizationTurnIdHash
                    startedAt = Get-UtcNow
                }
                Write-State -Path $path -State $state
            }
        }
        if ($classification.kind -eq 'external-write' -and $toolName -eq 'Bash') {
            $decisionBox.value = New-PreToolDeny 'Direct external mutation through shell is blocked. Use a dedicated typed tool/wrapper.'; return
        }
        if ($classification.kind -eq 'push' -and $command -match '(?i)^\s*git(?:\.exe)?\s+push\b' -and -not (Test-IsSafeGitPushCommand -Command $command -Cwd $workdir)) {
            $decisionBox.value = New-PreToolDeny 'Normal PR push must explicitly target the current branch with no cross-branch refspec or unsupported option.'; return
        }
        if ($classification.kind -eq 'push' -and $command -match '(?i)^\s*gh(?:\.exe)?\s+pr\s+update-branch\b' -and -not (Test-IsSafeGhPrUpdateBranchCommand -Command $command)) {
            $decisionBox.value = New-PreToolDeny 'gh pr update-branch may target only the PR inferred from the current branch; explicit number, URL, branch, repo, and unsupported options are denied.'; return
        }
        if ($classification.kind -eq 'vcs-stage') {
            $files = @(Get-GitAddFiles -Command $command -Cwd $workdir)
            if ($files.Count -eq 0) { $decisionBox.value = New-PreToolDeny 'git add requires explicit, non-glob pathspecs; broad flags, dot pathspecs, and unparsed forms are denied.'; return }
            foreach ($file in $files) {
                if (-not (Test-PathWithinScope -Candidate $file -Roots @($state.task.writeScopePaths))) {
                    $decisionBox.value = New-PreToolDeny "git add target is outside the Task Lock write scope: $file"; return
                }
            }
            if (-not $state.task.allowDirty) {
                if (-not (Get-GitRoot -Cwd $workdir)) { $decisionBox.value = New-PreToolDeny 'git add scope cannot be verified outside Git.'; return }
                $pathComparison = Get-PathStringComparison
                foreach ($file in $files) {
                    $owned = @($state.agentChangedFiles | Where-Object { ([string]$_).Equals($file, $pathComparison) }).Count -gt 0
                    if (-not $owned) { $decisionBox.value = New-PreToolDeny "git add target is not an explicit file changed by this task: $file"; return }
                }
            }
        }
        if ($classification.kind -eq 'commit') {
            $stagedFiles = @(Get-StagedFiles -Cwd $workdir)
            if ($stagedFiles.Count -eq 0) { $decisionBox.value = New-PreToolDeny 'Commit requires a non-empty staged file set that can be scope-checked.'; return }
            $pathComparison = Get-PathStringComparison
            foreach ($file in $stagedFiles) {
                if (-not (Test-PathWithinScope -Candidate $file -Roots @($state.task.writeScopePaths))) {
                    $decisionBox.value = New-PreToolDeny "Staged commit target is outside the Task Lock write scope: $file"; return
                }
                if (-not $state.task.allowDirty) {
                    $owned = @($state.agentChangedFiles | Where-Object { ([string]$_).Equals($file, $pathComparison) }).Count -gt 0
                    if (-not $owned) { $decisionBox.value = New-PreToolDeny "Staged commit target is not owned by this task: $file"; return }
                }
            }
        }
        if ($toolName -match '^(apply_patch|Edit|Write)$') {
            $files = Get-ApplyPatchFiles -ToolInput $HookData.tool_input -Cwd $workdir
            if (@($files).Count -eq 0) { $decisionBox.value = New-PreToolDeny 'No patch target could be parsed; scope cannot be enforced.'; return }
            foreach ($file in @($files)) {
                if (-not (Test-PathWithinScope -Candidate $file -Roots @($state.task.writeScopePaths))) {
                    $decisionBox.value = New-PreToolDeny "Patch target is outside the Task Lock write scope: $file"; return
                }
            }
            if (-not $state.task.allowDirty) {
                if (-not (Get-GitRoot -Cwd $workdir)) { $decisionBox.value = New-PreToolDeny 'Dirty overlap cannot be verified outside Git. Use -AllowDirty only when Art explicitly authorized editing this non-Git scope.'; return }
                $dirty = @(Get-DirtyFiles -Cwd $workdir)
                $pathComparison = Get-PathStringComparison
                foreach ($file in $files) {
                    $isDirty = @($dirty | Where-Object { $_.Equals($file, $pathComparison) }).Count -gt 0
                    $owned = @($state.agentChangedFiles | Where-Object { ([string]$_).Equals($file, $pathComparison) }).Count -gt 0
                    if ($isDirty -and -not $owned) { $decisionBox.value = New-PreToolDeny "Target file already has user changes and dirty overlap is not authorized: $file"; return }
                }
            }
        }
        if ($toolName -eq 'Bash' -and $classification.kind -eq 'write' -and (Test-IsRawFileMutationCommand $command)) {
            $decisionBox.value = New-PreToolDeny 'Raw shell filesystem mutation cannot be scoped reliably. Use apply_patch/Edit/Write for local files.'; return
        }
        if ($classification.kind -in @('commit', 'push', 'pr-write')) {
            if ($state.gates.publish -ne 'passed' -or $state.gates.selfReview -ne 'passed') {
                $decisionBox.value = New-PreToolDeny 'Commit/push/PR publication requires passed pre-publish evidence and self-review gates.'; return
            }
        }
        if (-not $DryRun -and $classification.kind -eq 'execute') { Save-ParentVerificationStart $state $path $HookData $classification.kind }
    }
    if ($decisionBox.value) {
        $stateForLog = Read-State (Get-StatePath -Root $Root -Id $id)
        $decisionOut = $decisionBox.value.hookSpecificOutput
        $logResult = if ($decisionOut -and $decisionOut.ContainsKey('permissionDecision')) {
            switch ([string]$decisionOut.permissionDecision) { 'deny' { 'denied' } 'ask' { 'ask' } default { 'allowed' } }
        } else { 'advisory' }
        Write-Telemetry -Root $Root -Record @{
            sessionId = $id; turnId = [string]$HookData.turn_id; model = [string]$HookData.model; cwd = [string]$HookData.cwd
            event = 'PreToolUse'; action = $classification.kind; result = $logResult; toolName = $toolName
            phase = if ($stateForLog) { $stateForLog.phase } else { 'missing' }; status = if ($stateForLog) { $stateForLog.status } else { 'missing' }
            risk = if ($stateForLog -and $stateForLog.task) { $stateForLog.task.risk } else { '' }; userCorrectionDetected = $false
        }
    }
    $decisionBox.value
}

function Invoke-PostToolUse {
    param([Parameter(Mandatory)][hashtable]$HookData, [Parameter(Mandatory)][string]$Root)
    $id = [string]$HookData.session_id
    $toolName = [string]$HookData.tool_name
    $classification = Get-ToolClassification -ToolName $toolName -ToolInput $HookData.tool_input
    $success = Get-ToolSuccess $HookData.tool_response
    Invoke-WithSessionLock -Id $id -Operation {
        $path = Get-StatePath -Root $Root -Id $id
        $state = Read-State $path
        if (-not $state) { return }
        $state.tools.count = [int]$state.tools.count + 1
        $toolSequence = [int]$state.tools.count
        if (-not $success) { $state.tools.failures = [int]$state.tools.failures + 1 }
        $responseHash = Get-Hash (($HookData.tool_response | ConvertTo-Json -Depth 12 -Compress))
        $observedAt = Get-UtcNow
        $state.lastTool = @{
            toolUseId = [string]$HookData.tool_use_id
            toolName = $toolName
            kind = $classification.kind
            success = $success
            toolSequence = $toolSequence
            observedAt = $observedAt
            responseHash = $responseHash
        }
        $toolUseId = $state.lastTool.toolUseId
        if ($state.task -and $toolUseId -cnotin $state.observedDelegationCheckIds -and (Test-ParentVerificationTool $HookData $classification.kind)) {
            $state.observedDelegationCheckIds += $toolUseId
            $state.lastDelegationCheck = $state.lastTool.Clone()
            $state.lastDelegationCheck.transcriptPath = Get-DelegationTranscriptPath $HookData['transcript_path']
            $state.lastDelegationCheck.startedAt = $null
            $checkStart = $state.pendingDelegationChecks[$toolUseId]
            if ($checkStart) {
                [void]$state.pendingDelegationChecks.Remove($toolUseId)
                if ($checkStart.toolName -ceq $toolName -and $checkStart.inputHash -ceq (Get-ToolInputHash $HookData.tool_input) -and
                    (Test-DelegationPathMatches $checkStart.transcriptPath $state.lastDelegationCheck.transcriptPath)) {
                    $state.lastDelegationCheck.startedAt = $checkStart.startedAt
                }
            }
        }
        $mutationKinds = @('write', 'unclassified-shell', 'vcs-stage', 'commit', 'push', 'pr-write', 'external-write', 'production-shell')
        if ($classification.kind -in $mutationKinds) {
            $state.tools.writes = [int]$state.tools.writes + 1
            if (-not $success) { $state.failedWritePending = $true }
            if ([string]$state.status -ne 'active') { $state.postTerminalActivity = $true }
        }
        if ($classification.kind -in @('write', 'unclassified-shell', 'external-write', 'production-shell')) {
            $state.lastWriteToolUseId = [string]$HookData.tool_use_id
            $state.lastWriteToolSequence = $toolSequence
            $state.lastWriteAt = $observedAt
            if ([string]$state.status -eq 'active') {
                # Гейты пересбрасываются только у живого замка; advisory-активность после terminal его не трогает.
                $state.gates.publish = if ($state.task -and $state.task.mode -eq 'pr') { 'pending' } else { 'not_required' }
                $state.gates.acceptance = 'pending'
                $state.gates.selfReview = 'pending'
                if ($state.task -and $state.task.reviewRequired) { $state.gates.review = 'pending' }
            }
            if ($success -and $toolName -match '^(apply_patch|Edit|Write)$') {
                $workdir = Get-ToolWorkdir -ToolInput $HookData.tool_input -Fallback ([string]$HookData.cwd)
                foreach ($file in @(Get-ApplyPatchFiles -ToolInput $HookData.tool_input -Cwd $workdir)) {
                    if ($file -notin @($state.agentChangedFiles)) { $state.agentChangedFiles += $file }
                }
            }
        }
        if ($success -and [string]$state.status -eq 'active' -and $classification.kind -eq 'push' -and $state.task -and $state.task.reviewRequired) {
            $state.gates.review = 'pending'
        }
        if ($classification.kind -eq 'delegation' -and -not $HookData['agent_id']) {
            foreach ($assignment in $state.delegations) {
                if (-not $assignment.started -or $assignment.toolUseId -cne [string]$HookData.tool_use_id -or $assignment.launchInvalid) { continue }
                $native = Test-IsNativeDelegation $toolName $HookData.tool_input
                if ([bool]$assignment.nativeTaskName -ne $native -or $assignment.inputHash -cne (Get-ToolInputHash $HookData.tool_input)) {
                    $assignment.launchInvalid = $true
                } elseif ($native) {
                    $postPath = Get-DelegationTranscriptPath $HookData['transcript_path']
                    if (-not $success -or ($postPath -and $assignment.transcriptPath -and -not (Test-DelegationPathMatches $assignment.transcriptPath $postPath))) {
                        $assignment.launchInvalid = $true
                    } elseif (-not $assignment.transcriptPath) {
                        $assignment.transcriptPath = $postPath
                    }
                } elseif (-not $assignment.completed -and (Test-IsConfirmedAgentResult $HookData.tool_response)) {
                    $assignment.completed = $true
                    $assignment.completedAt = $observedAt
                    $assignment.completedToolSequence = $toolSequence
                } elseif (-not $assignment.completed) {
                    $assignment.launchInvalid = $true
                }
            }
        }
        if ($classification.kind -eq 'external-write' -and $state.pendingProduction -and $state.pendingProduction.toolUseId -eq [string]$HookData.tool_use_id) {
            $state.lastProduction = @{
                toolUseId = [string]$HookData.tool_use_id
                toolName = $toolName
                inputHash = $state.pendingProduction.inputHash
                lockId = $state.pendingProduction.lockId
                status = if ($success) { 'succeeded' } else { 'failed_or_unknown' }
                observedAt = Get-UtcNow
            }
            $state.pendingProduction = $null
        }
        Write-State -Path $path -State $state
        Write-Telemetry -Root $Root -Record @{
            sessionId = $state.sessionId; turnId = [string]$HookData.turn_id; model = $state.model; cwd = $state.cwd
            event = 'PostToolUse'; action = $classification.kind; result = if ($success) { 'success' } else { 'failed' }; toolName = $toolName
            phase = $state.phase; status = $state.status; risk = if ($state.task) { $state.task.risk } else { '' }; userCorrectionDetected = $false
        }
    }
    if (-not $success) { return @{ systemMessage = 'The last tool call failed. Do not convert it into passed evidence or a readiness claim.' } }
    @{}
}

function Invoke-PreCompact {
    param([Parameter(Mandatory)][hashtable]$HookData, [Parameter(Mandatory)][string]$Root)
    $id = [string]$HookData.session_id
    Invoke-WithSessionLock -Id $id -Operation {
        $path = Get-StatePath -Root $Root -Id $id
        $state = Read-State $path
        if (-not $state) { return }
        $state.compaction.snapshotAt = Get-UtcNow
        $state.compaction.snapshotHash = Get-Hash (($state | ConvertTo-Json -Depth 20 -Compress))
        Write-State -Path $path -State $state
    }
    @{}
}

function Invoke-PostCompact {
    param([Parameter(Mandatory)][hashtable]$HookData, [Parameter(Mandatory)][string]$Root)
    $id = [string]$HookData.session_id
    $messageBox = @{ value = 'Quality state could not be restored; hooks continue in advisory mode (production actions stay blocked). Re-create the Task Lock to restore strict enforcement.' }
    Invoke-WithSessionLock -Id $id -Operation {
        $path = Get-StatePath -Root $Root -Id $id
        $state = Read-State $path
        if (-not $state) { return }
        $state.compaction.count = [int]$state.compaction.count + 1
        $state.compaction.restoredAt = Get-UtcNow
        $state.contextConfirmed = $false
        $state.gates.context = if ($state.compaction.snapshotHash) { 'pending' } else { 'unknown' }
        $messageBox.value = "Task state restored after compaction. Outcome hash: $(if ($state.task) { (Get-Hash $state.task.outcome).Substring(0,12) } else { 'none' }); context gate is $($state.gates.context). Run ConfirmContext before mutation."
        Write-State -Path $path -State $state
    }
    @{ systemMessage = $messageBox.value }
}

function Invoke-PermissionRequest {
    param([Parameter(Mandatory)][hashtable]$HookData, [Parameter(Mandatory)][string]$Root)
    $preInput = @{}
    foreach ($key in $HookData.Keys) { $preInput[$key] = $HookData[$key] }
    if (-not $preInput.ContainsKey('tool_use_id')) { $preInput.tool_use_id = 'permission-request' }
    $decision = Invoke-PreToolUse -HookData $preInput -Root $Root -DryRun
    if ($decision -and $decision.hookSpecificOutput -and [string]$decision.hookSpecificOutput.permissionDecision -eq 'deny') {
        $message = [string]$decision.hookSpecificOutput.permissionDecisionReason
        return New-PermissionDeny $message
    }
    @{}
}

function Invoke-SubagentStart {
    param([Parameter(Mandatory)][hashtable]$HookData, [Parameter(Mandatory)][string]$Root)
    $state = Read-State (Get-StatePath -Root $Root -Id ([string]$HookData.session_id))
    if (-not $state -or -not $state.delegations) {
        return @{ systemMessage = 'Subagent started without a bounded handoff. Treat its output as untrusted and do not mutate.' }
    }
    $callId = [string]$HookData['tool_use_id']
    $matches = @($state.delegations | Where-Object { $callId -and $_.toolUseId -ceq $callId })
    if ($matches.Count -eq 0 -and $state.delegations.Count -eq 1 -and -not $state.delegations[0].taskName) {
        $matches = @($state.delegations[0])
    }
    $context = 'Follow the scope and outcome supplied in your assignment. Authority is not expanded.'
    if ($matches.Count -eq 1) {
        $context = "Bounded subagent handoff. Outcome: $($matches[0].outcome). Scope: $($matches[0].scope). Mode: $($state.task.mode). Authority is not expanded."
    }
    $context += ' End with all exact labels: OUTCOME:, EVIDENCE:, CHANGED_FILES:, LIMITATIONS:, PARENT_VERIFY:.'
    @{ hookSpecificOutput = @{ hookEventName = 'SubagentStart'; additionalContext = $context } }
}

function Invoke-SubagentStop {
    param([Parameter(Mandatory)][hashtable]$HookData)
    $message = [string]$HookData.last_assistant_message
    foreach ($label in @('OUTCOME:', 'EVIDENCE:', 'CHANGED_FILES:', 'LIMITATIONS:', 'PARENT_VERIFY:')) {
        if ($message -notmatch ('(?im)^\s*' + [regex]::Escape($label))) {
            return New-StopBlock 'Return a structured handoff with exact labels OUTCOME:, EVIDENCE:, CHANGED_FILES:, LIMITATIONS:, and PARENT_VERIFY:.'
        }
    }
    @{}
}

function Invoke-Stop {
    param([Parameter(Mandatory)][hashtable]$HookData, [Parameter(Mandatory)][string]$Root)
    $id = [string]$HookData.session_id
    $outputBox = @{ value = @{} }
    Invoke-WithSessionLock -Id $id -Operation {
        $path = Get-StatePath -Root $Root -Id $id
        $state = Read-State $path
        if (-not $state) {
            if (Test-Path -LiteralPath $path) {
                $outputBox.value = New-StopBlock 'Quality state file exists but cannot be read; do not claim readiness. Repair or remove the corrupt state file, then finish.'
            }
            return
        }
        if ($state.stopOverride) {
            if ($state.status -eq 'active') {
                $state.status = 'blocked'
                $state.terminal.reason = 'Stopped by Art.'
                $state.terminal.nextAction = 'Wait for Art.'
                $state.terminal.hardBlocker = $true
            }
            Write-State -Path $path -State $state
            return
        }
        $last = [string]$HookData.last_assistant_message
        if ($state.phase -eq 'awaiting_clarification') {
            if (Test-IsConciseClarification $last) {
                $state.clarificationAsked = $true
                Write-State -Path $path -State $state
                return
            }
            if ($state.directAnswerEligible -and [int]$state.tools.count -eq 0 -and -not [string]::IsNullOrWhiteSpace($last)) {
                return
            }
            if ([int]$state.tools.count -gt 0 -and -not $state.clarificationNagged) {
                # Мягкий блок один раз: агент начал инструменты, не спросив про ожидаемый результат.
                $state.clarificationNagged = $true
                Write-State -Path $path -State $state
                $outputBox.value = New-StopBlock 'You used tools without the clarification step. Ask Art one concise question about the expected result, or create an audited Task Lock (StartTask), then finish.'
                return
            }
            return
        }
        if ($state.phase -eq 'needs_task_decision' -and -not $state.task) {
            if (Test-IsConciseClarification $last) {
                $state.phase = 'awaiting_clarification'
                $state.clarificationAsked = $true
                Write-State -Path $path -State $state
                return
            }
            return
        }
        if (-not $state.task) { return }
        if ($state.status -eq 'active') { $outputBox.value = New-StopBlock 'Set an explicit terminal quality status: ready, partial, blocked, or unknown. Active is not a final status.'; return }
        if ($state.status -eq 'ready' -and -not $state.postTerminalActivity) {
            # Пост-терминальная advisory-активность не ре-валидирует уже закрытый замок:
            # ready был проверен в SetStatus; строгая повторная проверка касается только strict-хода.
            $problems = @(Get-ReadinessProblems $state)
            if ($problems.Count -gt 0) { $outputBox.value = New-StopBlock ('Ready is not supported by evidence: ' + ($problems -join ' ')); return }
        }
        if ($state.status -eq 'ready' -and $state.postTerminalActivity -and (Test-PendingNativeDelegation $state)) {
            $outputBox.value = New-StopBlock 'Ready requires fresh parent verification of the pending native handoff.'; return
        }
        if ($state.status -in @('partial', 'blocked', 'unknown')) {
            if (-not $state.terminal.reason -or @($state.terminal.limitations).Count -eq 0 -or -not $state.terminal.nextAction) {
                $outputBox.value = New-StopBlock 'Partial/blocked/unknown requires a reason, limitations, and next action.'; return
            }
            if ($state.task.completionPolicy -eq 'wait-for-required-gates' -and -not $state.terminal.hardBlocker) {
                $outputBox.value = New-StopBlock 'This Task Lock requires waiting for required gates. Continue monitoring or mark a genuine hard blocker.'; return
            }
        }
        Write-Telemetry -Root $Root -Record @{
            sessionId = $state.sessionId; turnId = [string]$HookData.turn_id; model = $state.model; cwd = $state.cwd
            event = 'Stop'; action = 'completion'; result = $state.status; toolName = ''; phase = $state.phase; status = $state.status
            risk = $state.task.risk; userCorrectionDetected = $false
        }
    }
    $outputBox.value
}

function Invoke-Hook {
    $root = Get-DataRoot
    Initialize-DataRoot $root
    $raw = [Console]::In.ReadToEnd()
    if ([string]::IsNullOrWhiteSpace($raw)) { return }
    $hookData = $raw | ConvertFrom-Json -AsHashtable
    $event = [string]$hookData.hook_event_name
    try {
        $output = switch ($event) {
            'SessionStart' { Invoke-SessionStart -HookData $hookData -Root $root }
            'UserPromptSubmit' { Invoke-UserPromptSubmit -HookData $hookData -Root $root }
            'PreToolUse' { Invoke-PreToolUse -HookData $hookData -Root $root }
            'PermissionRequest' { Invoke-PermissionRequest -HookData $hookData -Root $root }
            'PostToolUse' { Invoke-PostToolUse -HookData $hookData -Root $root }
            'PreCompact' { Invoke-PreCompact -HookData $hookData -Root $root }
            'PostCompact' { Invoke-PostCompact -HookData $hookData -Root $root }
            'SubagentStart' { Invoke-SubagentStart -HookData $hookData -Root $root }
            'SubagentStop' { Invoke-SubagentStop -HookData $hookData }
            'Stop' { Invoke-Stop -HookData $hookData -Root $root }
            default { @{} }
        }
        Write-HookOutput $output
    } catch {
        $message = 'First-Pass Quality internal error: ' + (Get-NormalizedText $_.Exception.Message 300)
        $fail = switch ($event) {
            'PreToolUse' { New-PreToolDeny $message }
            'PermissionRequest' { New-PermissionDeny $message }
            'Stop' { New-StopBlock $message }
            'SubagentStop' { New-StopBlock $message }
            default { @{ systemMessage = $message } }
        }
        Write-HookOutput $fail
    }
}

function Invoke-StateAction {
    $root = Get-DataRoot
    Initialize-DataRoot $root
    $id = Get-SessionIdForAction -Root $root
    $resultBox = @{ value = $null }
    Invoke-WithSessionLock -Id $id -Operation {
        $path = Get-StatePath -Root $root -Id $id
        $state = Read-State $path
        if (-not $state) { throw 'Quality state is missing for this session.' }
        switch ($Action) {
            'StartTask' {
                foreach ($assignment in $state.delegations) {
                    if (($state.status -eq 'active' -or $assignment.nativeTaskName) -and $assignment.started -and
                        -not $assignment.launchInvalid -and
                        -not (Test-DelegationVerified -Assignment $assignment -Session $state.sessionId)) {
                        throw 'Parent verification of the delegated result is required before replacing an active Task Lock.'
                    }
                }
                if ($FullySpecified -and [string]::IsNullOrWhiteSpace($SpecificationBasis)) {
                    throw 'SpecificationBasis is required with -FullySpecified so the skipped clarification is auditable.'
                }
                if (-not $FullySpecified -and -not [string]::IsNullOrWhiteSpace($SpecificationBasis)) {
                    throw 'SpecificationBasis may be used only with -FullySpecified.'
                }
                $fullySpecifiedStart = -not $state.clarified -and [bool]$FullySpecified
                if (-not $state.clarified -and -not $state.autoReview -and -not ($Continuation -and $state.phase -eq 'needs_task_decision') -and -not $fullySpecifiedStart) {
                    throw 'Clarification gate is not passed. Ask Art one concise question and wait, use audited -FullySpecified -SpecificationBasis for an already complete request, or use -Continuation only for an already clarified continuation.'
                }
                if ($fullySpecifiedStart) {
                    $state.clarified = $true
                    $state.clarificationSatisfiedBy = 'fully-specified'
                    $state.specificationBasisHash = Get-Hash (Get-NormalizedText $SpecificationBasis 700)
                }
                if ($Mode -notin @('report-only', 'local-change', 'pr', 'production')) { throw 'Mode must be report-only, local-change, pr, or production.' }
                if ($Risk -notin @('low', 'medium', 'high')) { throw 'Risk must be low, medium, or high.' }
                if ($CompletionPolicy -notin @('deliver-current-state', 'wait-for-required-gates')) { throw 'Invalid completion policy.' }
                $criteriaText = @(Split-Values $DoneWhen)
                $prePublishText = @(Split-Values $PrePublishWhen)
                if (-not $Outcome -or $criteriaText.Count -eq 0) { throw 'Outcome and at least one DoneWhen criterion are required.' }
                $scopePaths = @(Split-Values $Scope)
                if ($scopePaths.Count -eq 0) { $scopePaths = @((Get-Location).Path) }
                $resolvedScope = @($scopePaths | ForEach-Object { [IO.Path]::GetFullPath($_) } | Select-Object -Unique)
                $writeScopePaths = @(Split-Values $WriteScope)
                if ($writeScopePaths.Count -eq 0) { $writeScopePaths = @($resolvedScope) }
                $resolvedWriteScope = @($writeScopePaths | ForEach-Object { [IO.Path]::GetFullPath($_) } | Select-Object -Unique)
                foreach ($writePath in $resolvedWriteScope) {
                    if (-not (Test-PathWithinScope -Candidate $writePath -Roots $resolvedScope)) { throw "WriteScope is outside Scope: $writePath" }
                }
                $criteria = @()
                for ($i = 0; $i -lt $criteriaText.Count; $i++) { $criteria += @{ id = ('C' + ($i + 1)); text = Get-NormalizedText $criteriaText[$i] 500 } }
                if ($Mode -eq 'pr' -and $prePublishText.Count -eq 0) { $prePublishText = @($criteriaText) }
                $prePublishCriteria = @()
                for ($i = 0; $i -lt $prePublishText.Count; $i++) { $prePublishCriteria += @{ id = ('P' + ($i + 1)); text = Get-NormalizedText $prePublishText[$i] 500 } }
                $workflowId = if ([string]::IsNullOrWhiteSpace($Workflow)) { 'none' } else { Get-NormalizedText $Workflow 80 }
                $workflowStageId = if ([string]::IsNullOrWhiteSpace($WorkflowStage)) { 'none' } else { Get-NormalizedText $WorkflowStage 80 }
                if ($workflowId -match '(?i)(^|[:/>,+\s-])feature($|[:/>,+\s-])' -and $workflowStageId -eq 'none') { throw 'Feature workflow requires an explicit WorkflowStage such as planning or implementation.' }
                $actions = @(Split-Values $AllowedActions)
                if ($actions.Count -eq 0) {
                    $actions = switch ($Mode) {
                        'report-only' { @('read', 'validate') }
                        'local-change' { @('read', 'write', 'execute', 'validate') }
                        'pr' { @('read', 'write', 'execute', 'validate', 'commit', 'push', 'pr') }
                        'production' { @('read', 'write', 'execute', 'validate', 'production') }
                    }
                }
                $validActions = @('read', 'write', 'execute', 'unscoped-shell', 'validate', 'commit', 'push', 'pr', 'production', 'delegate')
                $invalidActions = @($actions | Where-Object { $_ -notin $validActions })
                if ($invalidActions.Count -gt 0) { throw ('Invalid allowed action(s): ' + ($invalidActions -join ', ')) }
                if ($Mode -ne 'production' -and 'production' -in $actions) { throw 'The production action requires production mode.' }
                if ($Mode -ne 'pr' -and @($actions | Where-Object { $_ -in @('commit', 'push', 'pr') }).Count -gt 0) { throw 'Commit, push, and pr actions require pr mode.' }
                if ('unscoped-shell' -in $actions -and $Risk -ne 'high') { throw 'The unscoped-shell action requires high risk because command side effects cannot be contained by WriteScope.' }
                $reviewRequired = $Mode -eq 'pr' -or $workflowId -match '(?i)feature|deploy'
                $state.task = @{
                    outcome = Get-NormalizedText $Outcome 700
                    scopePaths = $resolvedScope
                    writeScopePaths = $resolvedWriteScope
                    outOfScope = @(Split-Values $OutOfScope)
                    mode = $Mode
                    risk = $Risk
                    completionPolicy = $CompletionPolicy
                    workflowId = $workflowId
                    workflowStage = $workflowStageId
                    allowedActions = $actions
                    allowDirty = [bool]$AllowDirty
                    doneWhen = $criteria
                    prePublishWhen = $prePublishCriteria
                    createdAt = Get-UtcNow
                    createdToolSequence = [int]$state.tools.count
                    reviewRequired = [bool]$reviewRequired
                    authorityTurnIdHash = (Get-Hash ([string]$state.turnId)).Substring(0, 24)
                    productionAuthorized = $false
                    productionAuthorizationTurnIdHash = $null
                }
                $state.entityLocks = @()
                $state.evidence = @()
                $state.agentChangedFiles = @()
                $state.lastWriteToolUseId = $null
                $state.lastWriteToolSequence = $null
                $state.lastWriteAt = $null
                $state.failedWritePending = $false
                $state.pendingProduction = $null
                $state.lastProduction = $null
                $state.delegations = @()
                $state.lastDelegationCheck = $null
                $state.pendingDelegationChecks = @{}
                $state.clarified = $true
                $state.contextConfirmed = $true
                $state.phase = 'task_locked'
                $state.status = 'active'
                $state.stopOverride = $false
                $state.gates = @{
                    clarification = 'passed'
                    context = 'passed'
                    workflow = if ($workflowId -eq 'none') { 'not_required' } else { 'pending' }
                    risk = 'passed'
                    publish = if ($Mode -eq 'pr') { 'pending' } else { 'not_required' }
                    acceptance = 'pending'
                    selfReview = 'pending'
                    review = if ($reviewRequired) { 'pending' } else { 'not_required' }
                }
                $state.terminal = @{ reason = $null; limitations = @(); nextAction = $null; hardBlocker = $false }
                $resultBox.value = @{ action = 'StartTask'; sessionIdHash = (Get-Hash $id).Substring(0, 16); clarificationSatisfiedBy = $state.clarificationSatisfiedBy; task = $state.task; gates = $state.gates }
            }
            'ConfirmContext' {
                if (-not $state.task) { throw 'Task Lock is missing.' }
                if ($ContextDisposition -notin @('unchanged', 'status-only')) { throw 'ContextDisposition must be unchanged or status-only. For replaced/extended scope, create a fresh Task Lock with -Continuation.' }
                if ([string]::IsNullOrWhiteSpace($ContextNote)) { throw 'ContextNote is required so the reconciliation is auditable.' }
                $state.contextConfirmed = $true
                $state.gates.context = 'passed'
                $state.contextHistory += @{
                    turnIdHash = (Get-Hash ([string]$state.turnId)).Substring(0, 24)
                    disposition = $ContextDisposition
                    noteHash = Get-Hash $ContextNote
                    confirmedAt = Get-UtcNow
                }
                $resultBox.value = @{ action = 'ConfirmContext'; status = 'passed'; disposition = $ContextDisposition }
            }
            'SetGate' {
                if ($Gate -notin @('workflow', 'publish', 'acceptance', 'selfReview', 'review')) { throw 'Gate must be workflow, publish, acceptance, selfReview, or review.' }
                if ($GateStatus -notin @('pending', 'passed', 'failed', 'not_required', 'unknown')) { throw 'Invalid gate status.' }
                if ($Gate -in @('publish', 'acceptance') -and $GateStatus -eq 'passed') {
                    $gateCriteria = if ($Gate -eq 'publish') { @($state.task.prePublishWhen) } else { @($state.task.doneWhen) }
                    foreach ($criterion in $gateCriteria) {
                        $latest = @($state.evidence | Where-Object {
                            $_.criterionId -eq $criterion.id -and
                            (-not $state.lastWriteToolUseId -or $_.toolUseId -ne $state.lastWriteToolUseId) -and
                            (-not $state.lastWriteToolSequence -or [int]$_.toolSequence -gt [int]$state.lastWriteToolSequence)
                        } | Sort-Object toolSequence -Descending | Select-Object -First 1)
                        if ($latest.Count -eq 0 -or $latest[0].status -ne 'passed') { throw "$Gate cannot pass: criterion $($criterion.id) lacks passed evidence." }
                    }
                }
                if ($Gate -eq 'selfReview' -and $GateStatus -eq 'passed' -and $state.gates.acceptance -ne 'passed' -and $state.gates.publish -ne 'passed') { throw 'Self-review cannot pass before acceptance or pre-publish evidence.' }
                if ($Gate -eq 'workflow' -and $GateStatus -eq 'not_required' -and $state.task.workflowId -ne 'none') { throw 'A named workflow cannot be changed to not_required.' }
                if ($Gate -eq 'publish' -and $GateStatus -eq 'not_required' -and $state.task.mode -eq 'pr') { throw 'A PR Task Lock cannot skip the publish gate.' }
                if ($Gate -eq 'review' -and $GateStatus -eq 'not_required' -and $state.task.reviewRequired) { throw 'Required review cannot be changed to not_required.' }
                $state.gates[$Gate] = $GateStatus
                $resultBox.value = @{ action = 'SetGate'; gate = $Gate; status = $GateStatus }
            }
            'SetEntityLock' {
                if (-not $state.task) { throw 'Task Lock is missing.' }
                if ($state.task.mode -ne 'production' -or $state.task.risk -ne 'high') { throw 'Entity Lock writes require a high-risk production Task Lock.' }
                if (-not $EntityType -or -not $StableId -or -not $Environment -or $Intent -notin @('read', 'write')) { throw 'EntityType, StableId, Environment, and Intent read/write are required.' }
                if ($Environment -ne 'production') { throw 'Production Task Locks require Environment production.' }
                if ($Intent -eq 'write' -and (-not $WrapperToolName -or -not $ExpectedBeforeHash -or -not $ChangeHash -or -not $StableIdField -or -not $ExpectedToolInputJson)) { throw 'A write Entity Lock requires wrapper name, before/change hashes, StableIdField, and exact ExpectedToolInputJson.' }
                if ($Intent -eq 'write' -and $WrapperToolName -notmatch '^(mcp__|codex_apps|[A-Za-z0-9_-]+__)') { throw 'Production wrapper must be a typed MCP/app tool name, not shell.' }
                if ($ProjectId -and -not $ProjectIdField) { throw 'ProjectIdField is required when ProjectId is supplied.' }
                $expectedInputHash = $null
                if ($Intent -eq 'write') {
                    try { $expectedInput = $ExpectedToolInputJson | ConvertFrom-Json -AsHashtable } catch { throw 'ExpectedToolInputJson must be valid JSON.' }
                    $inputStableId = Get-NestedValue -Value $expectedInput -Path $StableIdField
                    if ($null -eq $inputStableId -or [string]$inputStableId -ne $StableId) { throw 'StableIdField in ExpectedToolInputJson does not equal StableId.' }
                    if ($ProjectId) {
                        $inputProjectId = Get-NestedValue -Value $expectedInput -Path $ProjectIdField
                        if ($null -eq $inputProjectId -or [string]$inputProjectId -ne $ProjectId) { throw 'ProjectIdField in ExpectedToolInputJson does not equal ProjectId.' }
                    }
                    $expectedInputHash = Get-ToolInputHash $expectedInput
                    if (@($state.entityLocks | Where-Object { $_.wrapperToolName -eq $WrapperToolName -and $_.expectedToolInputHash -eq $expectedInputHash }).Count -gt 0) { throw 'An identical Entity Lock already exists.' }
                }
                $lock = @{
                    lockId = 'E' + (@($state.entityLocks).Count + 1)
                    type = Get-NormalizedText $EntityType 100
                    stableIdHash = Get-Hash $StableId
                    projectIdHash = Get-Hash $ProjectId
                    environment = Get-NormalizedText $Environment 80
                    intent = $Intent
                    wrapperToolName = Get-NormalizedText $WrapperToolName 180
                    stableIdField = Get-NormalizedText $StableIdField 180
                    projectIdField = Get-NormalizedText $ProjectIdField 180
                    expectedToolInputHash = $expectedInputHash
                    expectedBeforeHash = Get-Hash $ExpectedBeforeHash
                    changeHash = Get-Hash $ChangeHash
                    lockedAt = Get-UtcNow
                }
                $state.entityLocks += $lock
                $resultBox.value = @{ action = 'SetEntityLock'; lock = $lock }
            }
            'AuthorizeProduction' {
                if (-not $state.task -or $state.task.mode -ne 'production') { throw 'Production authorization requires a production Task Lock.' }
                if (-not $state.contextConfirmed -or $state.gates.context -ne 'passed') { throw 'Confirm the latest context before production authorization.' }
                if (-not $state.confirmationCandidate -or -not $state.confirmationTurnId) { throw 'No explicit user confirmation was detected in the latest prompt.' }
                if ([string]$state.confirmationTurnId -ne [string]$state.turnId) { throw 'Production confirmation is stale; it must be in the latest prompt.' }
                if (@($state.entityLocks | Where-Object { $_.intent -eq 'write' }).Count -eq 0) { throw 'A write Entity Lock must exist before production authorization.' }
                if ($state.pendingProduction) { throw 'A production operation is already pending or has unknown outcome.' }
                $state.task.productionAuthorized = $true
                $state.task.productionAuthorizationTurnIdHash = (Get-Hash ([string]$state.confirmationTurnId)).Substring(0, 24)
                $state.confirmationCandidate = $false
                $resultBox.value = @{ action = 'AuthorizeProduction'; authorized = $true; confirmationTurnIdHash = $state.task.productionAuthorizationTurnIdHash }
            }
            'AddEvidence' {
                if (-not $state.task) { throw 'Task Lock is missing.' }
                if ($EvidenceStatus -notin @('passed', 'failed', 'unavailable', 'unknown')) { throw 'EvidenceStatus must be passed, failed, unavailable, or unknown.' }
                $allCriteria = @($state.task.doneWhen) + @($state.task.prePublishWhen)
                if (-not @($allCriteria | Where-Object { $_.id -eq $CriterionId }).Count) { throw "Unknown criterion id: $CriterionId" }
                if ([string]::IsNullOrWhiteSpace($Validator) -or [string]::IsNullOrWhiteSpace($Subject)) { throw 'Validator and Subject are required.' }
                if ($EvidenceStatus -eq 'passed') {
                    if (-not $state.lastTool -or -not $state.lastTool.success) { throw 'Passed evidence must bind to a successful observed tool call.' }
                    if ([string]::IsNullOrWhiteSpace($ExpectedToolName) -or $ExpectedToolName -ne [string]$state.lastTool.toolName) { throw 'ExpectedToolName must exactly match the latest successful tool.' }
                    if ([string]$state.lastTool.kind -notin @('read', 'write', 'execute', 'unclassified-shell', 'validate', 'vcs-stage', 'commit', 'push', 'pr-write', 'external-write')) { throw 'Management, coordination, and delegation calls cannot serve as acceptance evidence.' }
                    if ([int]$state.lastTool.toolSequence -le [int]$state.task.createdToolSequence) { throw 'Evidence tool result predates the current Task Lock.' }
                }
                $entry = @{
                    criterionId = $CriterionId
                    validator = Get-NormalizedText $Validator 160
                    status = $EvidenceStatus
                    subjectHash = Get-Hash $Subject
                    toolUseId = if ($state.lastTool) { $state.lastTool.toolUseId } else { $null }
                    toolName = if ($state.lastTool) { $state.lastTool.toolName } else { $null }
                    responseHash = if ($state.lastTool) { $state.lastTool.responseHash } else { $null }
                    toolSequence = if ($state.lastTool) { [int]$state.lastTool.toolSequence } else { 0 }
                    observedAt = if ($state.lastTool) { $state.lastTool.observedAt } else { Get-UtcNow }
                }
                $state.evidence += $entry
                $resultBox.value = @{ action = 'AddEvidence'; evidence = $entry }
            }
            'SetStatus' {
                if (-not $state.task) { throw 'Task Lock is missing.' }
                if ($FinalStatus -notin @('ready', 'partial', 'blocked', 'unknown')) { throw 'FinalStatus must be ready, partial, blocked, or unknown.' }
                if ($FinalStatus -eq 'ready') {
                    $problems = @(Get-ReadinessProblems $state)
                    if ($problems.Count -gt 0) { throw ('Cannot set ready: ' + ($problems -join ' ')) }
                } else {
                    if (-not $Reason -or @(Split-Values $Limitations).Count -eq 0 -or -not $NextAction) { throw 'Partial/blocked/unknown requires Reason, at least one Limitation, and NextAction.' }
                    if ($state.task.completionPolicy -eq 'wait-for-required-gates' -and -not $HardBlocker) { throw 'wait-for-required-gates requires -HardBlocker for a non-ready terminal status.' }
                }
                $state.status = $FinalStatus
                $state.phase = 'terminal'
                $state.terminal = @{
                    reason = Get-NormalizedText $Reason 600
                    limitations = @(Split-Values $Limitations)
                    nextAction = Get-NormalizedText $NextAction 600
                    hardBlocker = [bool]$HardBlocker
                }
                $resultBox.value = @{ action = 'SetStatus'; status = $FinalStatus; terminal = $state.terminal }
            }
            'AuthorizeDelegation' {
                if (-not $state.task) { throw 'Task Lock is missing.' }
                if ('delegate' -notin @($state.task.allowedActions)) { throw 'The Task Lock does not allow delegation.' }
                if (-not $state.delegationCandidate -or -not $state.delegationCandidateTurnId -or [string]$state.delegationCandidateTurnId -ne [string]$state.turnId) { throw 'The latest user prompt does not explicitly authorize delegation.' }
                foreach ($assignment in $state.delegations) {
                    if (-not (Test-DelegationVerified -Assignment $assignment -Session $state.sessionId)) {
                        throw 'Existing delegated work must be verified before another delegation.'
                    }
                }
                $previousNative = @($state.delegations | Where-Object { $_.nativeTaskName })
                if ($script:PSBoundParameters.ContainsKey('DelegationAssignmentsJson')) {
                    if ($DelegationOutcome -or $DelegationScope) { throw 'Use either DelegationAssignmentsJson or the singleton outcome and scope.' }
                    $requested = ConvertFrom-Json -InputObject $DelegationAssignmentsJson -AsHashtable -NoEnumerate
                    if ($requested -isnot [array] -or $requested.Count -eq 0) { throw 'DelegationAssignmentsJson must be a nonempty JSON array.' }
                    $names = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
                    foreach ($previous in $previousNative) { [void]$names.Add($previous.nativeTaskName) }
                    $assignments = @(foreach ($entry in $requested) {
                        if ($entry -isnot [Collections.IDictionary] -or $entry.Count -ne 3 -or
                            $entry['taskName'] -isnot [string] -or $entry['taskName'] -cnotmatch '^[a-z0-9_]+$' -or
                            $entry['scope'] -isnot [string] -or [string]::IsNullOrWhiteSpace($entry['scope']) -or
                            $entry['outcome'] -isnot [string] -or [string]::IsNullOrWhiteSpace($entry['outcome']) -or -not $names.Add($entry['taskName'])) {
                            throw 'Each delegation requires a unique native taskName and a nonempty scope and outcome.'
                        }
                        New-DelegationAssignment -Outcome $entry['outcome'] -Scope $entry['scope'] -TurnId $state.turnId -TaskName $entry['taskName']
                    })
                    $state.delegations = $previousNative + $assignments
                    $resultBox.value = @{ action = 'AuthorizeDelegation'; delegations = $assignments }
                } else {
                    if ([string]::IsNullOrWhiteSpace($DelegationOutcome) -or [string]::IsNullOrWhiteSpace($DelegationScope)) {
                        throw 'DelegationOutcome and DelegationScope are required.'
                    }
                    $assignment = New-DelegationAssignment -Outcome $DelegationOutcome -Scope $DelegationScope -TurnId $state.turnId
                    $state.delegations = $previousNative + @($assignment)
                    $resultBox.value = @{ action = 'AuthorizeDelegation'; delegation = $assignment }
                }
                $state.delegationCandidate = $false
                $state.delegationCandidateTurnId = $null
            }
            'VerifyDelegation' {
                $matches = if ($DelegationTaskName) {
                    $state.delegations | Where-Object { $_.taskName -ceq $DelegationTaskName -or $_.nativeTaskName -ceq $DelegationTaskName }
                } elseif ($state.delegations.Count -eq 1) {
                    $state.delegations[0]
                } else {
                    $state.delegations | Where-Object { -not $_.taskName -and -not (Test-DelegationVerified -Assignment $_ -Session $state.sessionId) }
                }
                $matches = @($matches | Where-Object { $_ })
                if ($matches.Count -ne 1) { throw 'Select one authorized assignment by DelegationTaskName.' }
                $assignment = $matches[0]
                if (-not $assignment.started -or $assignment.launchInvalid) { throw 'No trusted delegated launch is awaiting verification.' }
                if ([string]::IsNullOrWhiteSpace($DelegationEvidence)) { throw 'DelegationEvidence is required.' }
                $check = $state.lastDelegationCheck
                if (-not $check -or -not $check.success -or -not $check.toolUseId) { throw 'Parent verification requires a successful non-delegated read, execution, or validator tool result.' }
                if ($assignment.nativeTaskName) {
                    $completion = Get-DelegationCompletion -Assignment $assignment -Session $state.sessionId
                    if (-not $completion) { throw 'No positive completion for this launch was found in the parent rollout.' }
                    if (-not (Test-DelegationPathMatches $assignment.transcriptPath $check.transcriptPath)) { throw 'Parent verification was observed with a different or missing rollout.' }
                    if (-not $check.startedAt -or [DateTimeOffset]$check.startedAt -le $completion.at -or [DateTimeOffset]$check.observedAt -le $completion.at) {
                        throw 'Parent verification must begin and finish after the delegated handoff.'
                    }
                    $assignment.completed = $true
                    $assignment.completedAt = $completion.at.ToString('o')
                    $assignment.verifiedCompletion = $completion.id
                    $assignment.verifiedTranscriptLength = $completion.transcriptLength
                    $assignment.transcriptHeaderHash = $completion.headerHash
                } else {
                    if (-not $assignment.completed) { throw 'No successful synchronous delegated handoff is awaiting verification.' }
                    if ([int]$check.toolSequence -le [int]$assignment.completedToolSequence) { throw 'Parent verification tool result predates the delegated handoff.' }
                }
                $assignment.verified = $true
                $assignment.verifiedAt = Get-UtcNow
                $assignment.verificationHash = Get-Hash $DelegationEvidence
                $assignment.verificationToolUseId = $check.toolUseId
                $resultBox.value = @{ action = 'VerifyDelegation'; verified = $true; toolUseId = $check.toolUseId; taskName = $assignment.taskName }
            }
            'AcknowledgeWriteRecovery' {
                if (-not $state.failedWritePending) { throw 'No failed write is awaiting recovery.' }
                if ([string]::IsNullOrWhiteSpace($Reason)) { throw 'Reason is required for write recovery.' }
                if (-not $state.lastTool -or -not $state.lastTool.success -or [string]$state.lastTool.kind -notin @('read', 'validate')) { throw 'Write recovery requires a successful read or validator result.' }
                if ([int]$state.lastTool.toolSequence -le [int]$state.lastWriteToolSequence) { throw 'Recovery evidence predates the failed write.' }
                $state.failedWritePending = $false
                $state.writeRecovery = @{ reasonHash = Get-Hash $Reason; toolUseId = $state.lastTool.toolUseId; recoveredAt = Get-UtcNow }
                $resultBox.value = @{ action = 'AcknowledgeWriteRecovery'; recovered = $true; toolUseId = $state.lastTool.toolUseId }
            }
            'ShowStatus' {
                $resultBox.value = $state.Clone()
                $resultBox.value.delegation = if ($state.delegations.Count -eq 1) { $state.delegations[0] }
            }
            'ResetTask' {
                if ($state.status -notin @('ready', 'partial', 'blocked', 'unknown') -and -not $state.stopOverride) { throw 'An active task cannot be reset without a terminal status or stop override.' }
                if (Test-PendingNativeDelegation $state) { throw 'Parent verification of the delegated result is required before resetting the Task Lock.' }
                $state = New-State @{ session_id = $id; turn_id = $state.turnId; model = $state.model; cwd = $state.cwd }
                $resultBox.value = @{ action = 'ResetTask'; phase = $state.phase }
            }
        }
        Write-State -Path $path -State $state
        Set-CurrentSessionIndex -Root $root -State $state
    }
    $resultBox.value | ConvertTo-Json -Depth 20
}

if ($Action -eq 'Hook') {
    Invoke-Hook
} elseif ($Action -eq 'Version') {
    @{ policyVersion = $script:PolicyVersion; schemaVersion = $script:SchemaVersion; codexContract = '0.144.3' } | ConvertTo-Json
} else {
    Invoke-StateAction
}
