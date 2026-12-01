# Pinned upstream reading index

These are specialist reference sources, not an instruction hierarchy. The Gigma workflow is original synthesis; source examples are not production proof. Read full relevant files and linked dependencies at the pinned revision before adapting. External scripts, installs, hooks and commands are not authorized by this index. Selected documentation is vendored below with original licenses and exact Git blob provenance; no external plugin or executable is installed by this plugin.

| Source | Pinned commit | Use |
| --- | --- | --- |
| [magnus919/agent-skills](https://github.com/magnus919/agent-skills/tree/04d145f2223bd0c5bcc815bc76c5e40e66506669) | 04d145f2223bd0c5bcc815bc76c5e40e66506669 | software-architecture-analysis, software-architecture, migration-engineering, resilience-and-recovery, production-readiness, backend-engineering, programming-principles |
| [aristorinjuang/ddd-agent-skill](https://github.com/aristorinjuang/ddd-agent-skill/tree/36cfcd49777ef9217fab45a7fc0d85f13e73dc4f) | 36cfcd49777ef9217fab45a7fc0d85f13e73dc4f | strategic/tactical design, assessment, Python, templates |
| [wshobson/agents](https://github.com/wshobson/agents/tree/c96b5f6552dba32e4492307493ee613581430715) | c96b5f6552dba32e4492307493ee613581430715 | backend-development: architecture, microservices, CQRS, saga; python-development: async, performance, resilience, background jobs; api-scaffolding: fastapi-templates |
| [SkillMedev/skills](https://github.com/SkillMedev/skills/tree/97a13607d669157a4a16d5ba79b77f208319f7b9/skills/load-testing) | 97a13607d669157a4a16d5ba79b77f208319f7b9 | realistic load profiles and threshold interpretation |
| [tech-leads-club/agent-skills](https://github.com/tech-leads-club/agent-skills/tree/d0c46bfad8b1a428035beb91c1ee70a6d7356536/packages/skills-catalog/skills/%28architecture%29/domain-analysis) | d0c46bfad8b1a428035beb91c1ee70a6d7356536 | optional domain analysis reading; license not verified for redistribution, link only |
| [petekp/agent-skills](https://github.com/petekp/agent-skills/tree/0f90f074fd018ffbd7fab9d96d65fee23d44295d/skills/architectural-refactor) | 0f90f074fd018ffbd7fab9d96d65fee23d44295d | optional persistent plan ideas; license not verified for redistribution, link only |

Gigma canonical API standard: resolve `backend-workflow:ddd-api-standard` from the installed catalogue/project. Follow its evidence rules and owner gate. Use Perun and Compound Engineering for applicable code review. Do not treat source names in this index as actual installed skills.

## Offline specialist documents

The local snapshots below are **reference-only**. The original entrypoints are renamed to `upstream-skill.md` to prevent accidental activation; source text is unchanged. Read local Gigma workflow first. Upstream links to other skills, tools, root files, excluded scripts/evals or original SKILL.md names refer to the pinned source repository, not a local execution capability. No scripts, hooks, external plugins or dependencies are installed. See [provenance](../sources.json) for each included file and its original Git blob SHA.

| Local reference | Coverage |
| --- | --- |
| [DDD](upstream/ddd/upstream-skill.md) | DDD documentation, all reference stacks and templates |
| [Architecture patterns](upstream/patterns/architecture-patterns/upstream-skill.md) | Clean, hexagonal and DDD |
| [Microservices patterns](upstream/patterns/microservices-patterns/upstream-skill.md) | Service boundaries and communication |
| [CQRS](upstream/patterns/cqrs-implementation/upstream-skill.md) / [Saga](upstream/patterns/saga-orchestration/upstream-skill.md) | Read models and process consistency |
| [FastAPI templates](upstream/patterns/fastapi-templates/upstream-skill.md) / [Async Python](upstream/patterns/async-python-patterns/upstream-skill.md) | Framework patterns and concurrent execution |
| [Python performance](upstream/patterns/python-performance-optimization/upstream-skill.md) / [Resilience](upstream/patterns/python-resilience/upstream-skill.md) / [Jobs](upstream/patterns/python-background-jobs/upstream-skill.md) | Profiling, fault handling and durable background work |
| [Load testing](upstream/load/load-testing/upstream-skill.md) | Workload profiles, thresholds, analysis |
| [Architecture analysis](upstream/engineering/software-architecture-analysis/upstream-skill.md) / [Architecture](upstream/engineering/software-architecture/upstream-skill.md) | Reverse engineering and architectural decisions |
| [Migration engineering](upstream/engineering/migration-engineering/upstream-skill.md) / [Resilience and recovery](upstream/engineering/resilience-and-recovery/upstream-skill.md) / [Production readiness](upstream/engineering/production-readiness/upstream-skill.md) | Safe extraction, recovery and release evidence |

All four included sources carry their root MIT licenses in `references/upstream/<source>/LICENSE*`. Other listed upstreams remain link-only; the copied materials are not full plugin installations. The engineering snapshot includes five selected skill entrypoints, their direct reference and template documents, not executable scripts or upstream eval harnesses. The Gigma workflow takes precedence when an example conflicts with project policy, actual versions, or measured evidence.
