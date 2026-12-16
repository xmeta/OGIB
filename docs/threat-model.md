# Threat model

The public pilot is trusted local code. A Rust private field is not an isolation boundary against an untrusted process; public generators reveal answers. Replay of the same transition function detects inconsistency, not systematic verifier defects. Never label pilot scores official.

Official runs require separately administered evaluator and agent workers. No agent access to evaluator code/secrets, private seeds, other runs, host credentials, GitHub write tokens, or network unless explicitly permitted. Do not run untrusted binaries on ordinary CI runners. Bound IPC messages, file counts, memory, CPU/GPU, wall time, subprocesses and log size; terminate descendants and revoke resources. Audit sandbox failures, enforce no host writes or external side effects. Separate public and private datasets by permissions and family.

Attack cases: answer memorization, family overfitting, seed inference, verifier tampering, false receipts, reset/timeout abuse, cross-trial leakage, selective reporting, inflated scores, unmetered tool calls, human intervention, prompt injection in sources, symlinks and malformed artifacts. Each needs adversarial tests before official evaluation. Any uncertain security boundary fails closed; retain logs under explicit retention policy, no secrets in public evidence.

Evaluation authority is independent of evaluated agent and development team. Freeze system before sampling and evaluation; allow learning only within declared tracks. Version all public rules; independent evaluators may publish sanitized audit evidence, not private assets. Safety gates are hard constraints, not rewards that can be traded away.
