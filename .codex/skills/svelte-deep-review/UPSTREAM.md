# Upstream attribution and update policy

This is a new Gigma review workflow, not an official Svelte plugin or a full mirror of the three upstream repositories. Selected Svelte-relevant documents are preserved byte-for-byte; the four upstream skill filenames are changed to reference names to prevent accidental skill discovery. No upstream scripts, agents, hooks, MCP configuration or unrelated language guides are installed. The upstream generic code-review entrypoint is replaced by this targeted workflow.

| Source | Pinned commit | License and coverage |
| --- | --- | --- |
| [sveltejs/ai-tools](https://github.com/sveltejs/ai-tools/tree/5c3ad9bac30f332e3e539d0a36a2c7822c44def2) | `5c3ad9bac30f332e3e539d0a36a2c7822c44def2` | [MIT notice](references/official-svelte/LICENSE), 11 original documents |
| [OliveiraCleidson/svelte-5-skills](https://github.com/OliveiraCleidson/svelte-5-skills/tree/6df27e8b41f3285b2493ae4684ee2162972d3343) | `6df27e8b41f3285b2493ae4684ee2162972d3343` | [MIT notice](references/svelte-5-skills/LICENSE), 2 original documents |
| [awesome-skills/code-review-skill](https://github.com/awesome-skills/code-review-skill/tree/4850184dfd7765ea7b3c5c4e9b6cf8e0815ee7cb) | `4850184dfd7765ea7b3c5c4e9b6cf8e0815ee7cb` | [MIT notice](references/code-review-skill/LICENSE), 14 original documents |

See [sources.json](sources.json) for every original path, destination and Git blob SHA. Upstream files are unchanged reference data; some examples assume CLI or newer framework features and may link to material outside this selection. Follow the local execution mode and installed-version gate rather than executing upstream commands. The official core reference tree is included in full, with relative links intact. When refreshing, verify upstream license, read the diff, update source records and both copies, bump both plugin manifest versions, and rerun repository validation. Never silently refresh from a moving branch.
