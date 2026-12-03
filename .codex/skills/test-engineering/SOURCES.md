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
