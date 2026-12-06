# Methodology provenance

The Gigma skill is original synthesis of general engineering methods and links to donor material. No third-party source files or substantial donor text are copied, no vendor runner is installed, and no new external marketplace pin is introduced. Existing Fable/Superpowers/Perun/Compound sources retain their ownership and licenses.

| Immutable source | Methodological input | Boundary |
| --- | --- | --- |
| [BMAD TEA risk and testability](https://github.com/bmad-code-org/bmad-method-test-architecture-enterprise/blob/7303325fa44a8fc729e5e38319fef439535d5127/skills/bmad-tea-test-design/steps-c/step-03-risk-and-testability.md) | Source-grounded risks and testability | Independent Gigma formulation; not the BMAD workflow |
| [BMAD TEA coverage plan](https://github.com/bmad-code-org/bmad-method-test-architecture-enterprise/blob/7303325fa44a8fc729e5e38319fef439535d5127/skills/bmad-tea-test-design/steps-c/step-04-coverage-plan.md) | Priorities, levels, requirements and evidence | No imported global pass threshold or CLI |
| [BMAD TEA trace](https://github.com/bmad-code-org/bmad-method-test-architecture-enterprise/blob/7303325fa44a8fc729e5e38319fef439535d5127/skills/bmad-tea-trace/SKILL.md) | Bidirectional requirement coverage and gate decision | Reuse existing DoneWhen; no second gate |
| [BMAD TEA NFR](https://github.com/bmad-code-org/bmad-method-test-architecture-enterprise/blob/7303325fa44a8fc729e5e38319fef439535d5127/skills/bmad-tea-nfr/SKILL.md) | Distinguish planning NFR evidence from auditing it | No fabricated thresholds |
| [Trail of Bits property-based testing](https://github.com/trailofbits/skills/blob/149d7b21f4067765b82e67029730b42d228ef4b4/plugins/property-based-testing/skills/property-based-testing/SKILL.md) | General property/oracle/generator selection | Link and independently formulate method only |
| [Trail of Bits mutation testing](https://github.com/trailofbits/skills/blob/149d7b21f4067765b82e67029730b42d228ef4b4/plugins/mutation-testing/skills/mutation-testing/SKILL.md) | Classify surviving/equivalent/inconclusive mutants | No vendor commands or copied code |
| [Trail of Bits spec-to-code compliance](https://github.com/trailofbits/skills/blob/149d7b21f4067765b82e67029730b42d228ef4b4/plugins/spec-to-code-compliance/skills/spec-to-code-compliance/SKILL.md) | General requirement-by-requirement and reverse scope trace | No mandatory subagent workflow |

Licenses checked on those exact source pins:

- BMAD TEA: [MIT LICENSE](https://github.com/bmad-code-org/bmad-method-test-architecture-enterprise/blob/7303325fa44a8fc729e5e38319fef439535d5127/LICENSE), copyright (c) 2025 BMad Code, LLC. Preserve notices for any future actual copies/substantial portions; trademarks are not granted.
- Trail of Bits: [CC BY-SA 4.0 LICENSE](https://github.com/trailofbits/skills/blob/149d7b21f4067765b82e67029730b42d228ef4b4/LICENSE). Do not relicense protected material as MIT. Any future copied/adapted material needs exact per-file license verification, attribution, change notice and compatible ShareAlike distribution; if not established, leave links only.

Existing Gigma integration: Fable 1.4.5 at 44138aa5bd71ab3b0aa597d51a3deaaf7105b3f5; Superpowers 7.0.2 at 22f0b463e7a5e579904dd6211a520321035526f7; Perun testing-and-evals/testing-situational and Compound testing-reviewer in the Gigma_skills baseline f46b223ee7f5e9c31c4e8c7ac848563bdd928d58. Reuse current verified versions and project gates at execution; this provenance is not an activation receipt.

## Synthetic testing — methodological links only

The following immutable references informed the independent Gigma scenario and replay guidance. No third-party code or protected text is copied, no vendor runner is installed, and no new marketplace package is introduced. If a project later imports code, verify its exact license and authorization separately.

| Source | Pattern |
| --- | --- |
| [FoundationDB simulation and testing](https://github.com/apple/foundationdb/blob/83b126ae131cf30bc91b850e335cd94d266495bd/documentation/sphinx/source/testing.rst) | Deterministic simulation and injected component failure |
| [TigerBeetle architecture](https://github.com/tigerbeetle/tigerbeetle/blob/b5958419b082656de469499cc16f5cd2e3157033/docs/ARCHITECTURE.md) | Deterministic state transitions and sequence invariants |
| [Codex response test helper](https://github.com/openai/codex/blob/4a7cc49a2350e06aed1fcda8125a043bc18ed36b/codex-rs/core/tests/common/responses.rs) | Scripted response boundary and protocol fixtures |
| [RESTler](https://github.com/microsoft/restler-fuzzer/blob/6d984deedbc54aad957fa3da0c7e9e5df23a2aee/README.md) | Stateful producer-consumer operation sequences |
| [Schemathesis](https://github.com/schemathesis/schemathesis/blob/f8edd580355f079a9e80dfb1781543ab84a33c53/README.md) | Schema-driven generated scenarios |
| [Toxiproxy](https://github.com/Shopify/toxiproxy/blob/49299d8838525126e09c85ebe0ba89940a3261e5/README.md) | Controlled network fault boundary |
| [Grafana k6](https://github.com/grafana/k6/blob/9ef3a72591c74af04a930f83e3b12cfa0f09841d/README.md) | Synthetic workload testing |
