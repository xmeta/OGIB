# Development and review rules

- Objective: valid, reproducible, architecture-neutral evaluation of goal achievement. Do not optimize leaderboard scores at the expense of validity.
- Implementation, Issues and PR operations: xmeta. Independent review and formal review submission: metasquare-jp, by a reviewer not involved in implementation. Never self-approve, including via a second account.
- Read the specification, threat model, roadmap and relevant Issue before changes. Distinguish proposed, implemented, verified and accepted. No unsupported claims of AGI or measured performance.
- Use Rust for the core; avoid dependencies unless their value, provenance, license and resource cost are justified. Keep evaluation interfaces language-neutral. Do not choose or change a project license without owner authorization.
- Preserve existing evidence; never weaken a test or acceptance threshold to obtain a pass. Version evaluation semantics and archive prior results.
- Public development data and reference solvers are never official hidden tests. Keep evaluation seeds, generator families, verifier secrets and private evaluation results in independently controlled storage; never upload them to public CI or expose them to evaluated agents.
- Treat all agent artifacts as untrusted. Never execute arbitrary agent code on a host with credentials, private data or repository write permissions. No unrestricted network, real-world operations or self-modification outside a sandbox.
- Changes must include positive, negative and boundary tests, actual test results and limits. Use reproducible seeds, exact source versions, and logs. Do not describe replay using the same transition implementation as independent validation.
- PR must pass exact-head CI and genuine independent review before merge; verify main regression and synchronize related Issues after merge. Report unavailable gates honestly.
- Apply [development operations](docs/development-operations.md) for task readiness, scheduling, evidence tracking and research validation. Existing specification, threat model, permissions and acceptance gates remain authoritative.
