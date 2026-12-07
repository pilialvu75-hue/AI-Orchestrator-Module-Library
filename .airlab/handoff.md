## Shared informational handoff — RESEARCH-20261207-QWEN4 (7 December 2026)

Owner request: distribute deferred inference research to **every registered lane** through this existing mandatory handoff, without changing ongoing priorities or interrupting work. See the advisory at the top of [the private Riserva roadmap](public-repositories/Ai-orchestrator-riserva/roadmap.yaml).

- **Information only.** At the next normal repository read/checkpoint, consult the advisory if relevant. Continue your current task and existing next action; no new claim, dependency, lock, deadline, implementation, escalation, or reviewer relay is created by this notice. No acknowledgement is required to continue.
- Runtime Core, Library Researcher/Curation and affected platform lanes may assess the proposals later within existing responsibilities, after checking main, open PRs, upstream support, licensing and duplicate work. Diagnostics may evaluate measurements within its existing scope. Voice/Live, Cantiere, Web, AIrLab, 3D, Games and all other registered lanes are informed for awareness only; their scope and priorities remain unchanged.
- The operational conversations known as “Integrazione tecnologia esterna”, “Migliorare Motore”, “Chiudi cantieri HYBRID”, “Audit strutturale motore” and other engine chats must use their existing canonical lane/claim rather than start parallel implementation. No new lane or runtime is created. Qwen4-35B-A3B is not a required model; preserve LOCAL, HYBRID, CLOUD and both Live paths.
- Publication makes the notice available to all lanes through the existing read protocol. It does not assert that a running ChatGPT conversation has received or read a message.

## Requested operating mode (15 October 2026)

The project owner has requested removal of Main/Reviewer as an operational dependency for every worker lane. The reviewer automation has been disabled. **This is a migration instruction, not an assertion that the existing canonical state machine has changed.** Until an implemented and tested transition policy is merged, the existing `REVIEW_REQUIRED` and G6 rules remain enforced. Implement the replacement as a coherent migration of the control-plane manager, transactional inbox handlers, gates, worker bootstraps and tests; never forge approval or mark untested physical gates PASS. Preserve CI, provenance, security certification, claims, resource locks and runtime-device evidence. Do not send further manual Main/Reviewer relays while this migration is in progress.

# Handoff

This directory is the private continuity contract for Module Library.

Read in this order before starting work:

1. `.airlab/control-plane/README.md`
2. `.airlab/control-plane/canonical-state.json`
3. `.airlab/control-plane/gates.json`
4. `.airlab/control-plane/chat-registry.json`
5. the relevant `.airlab/control-plane/workstreams/<lane>.json`
6. `.airlab/roadmap.yaml` and/or the relevant private public-repository roadmap
7. `.airlab/state.json`
8. `.airlab/decisions.md`
9. Current repository CI/workflows, open work and Diagnostics evidence relevant to the selected roadmap item.

The main/reviewer lane remains required for generic VERIFIED/DONE. PR #120 merged a separate, highly restricted **needs-only** autonomous claim release to READY, requiring a protected CI receipt and exactly one `catalog/needs.json` change. The first-route owner is `library-curation`; `library-researcher` retains its existing Researcher claim and review packet. No path certifies executable modules or falsely sets G6.

Use `tools/chat_lane_bootstrap.py --lane <lane-id>` to generate the current relay for a chat. Worker completion must be submitted as a structured `review_packet` and stop at REVIEW_REQUIRED.

Before implementation, a worker lane must hold a non-expired canonical claim lease. Use `tools/control_plane_manager.py` or an equivalent atomic update through the same schema. Heartbeat long-running work; never bypass a BLOCKED stale-claim reconciliation.

Current direction:

- Library is the security, certification, reuse and dependency hub between Researcher and Cantiere.
- A missing capability must be registered at first detection.
- Cantiere-created reusable code must be captured on the first validated implementation.
- Researcher may search in parallel, but its code never executes directly in Cantiere.
- Library must build an application dependency graph so capability improvements can create durable application-upgrade candidates.
- No evolved app version is stable until it has passed a real physical-device validation gate.

Do not reactivate retired direct Researcher -> Cantiere code paths.

When a roadmap item changes state, update `roadmap.yaml`, `state.json` and any new architectural decision in `decisions.md` in the same PR.


Public repository roadmaps live under `.airlab/public-repositories/`.

Future Researcher first-party mining sources are declared in `.airlab/first-party-sources.yaml`. Treat that manifest as an allowlist, not as a trust waiver: all extracted candidates still require Library intake and certification.


## Chat rollover

When this chat becomes full, open a replacement chat for the **same lane** using
`tools/chat_lane_bootstrap.py --lane <lane-id>`. The repository state is the handoff.

Do not keep an old chat solely as project memory. Delete it only after its unique actionable
value has been migrated and the entry in `.airlab/control-plane/historical-chat-consolidation.json`
is classified as deletion-safe.


## Continuous checkpoint rule

Do not wait for the user to say that the chat is full. While doing claimed work, write a
canonical checkpoint after every material change and before long/high-risk steps using
`tools/chat_checkpoint.py`. A replacement chat for the same lane resumes from
`last_checkpoint` plus current repository evidence.

The final worker handoff to `REVIEW_REQUIRED` creates a final checkpoint automatically.

## Separate Library curation from Researcher discovery (18 October 2026)

`library-curation` is a new canonical worker lane for Library-owned needs queue work. It can be claimed independently while `library-researcher` remains in REVIEW_REQUIRED for its existing Researcher repair. The latter claim, lease, checkpoints and review packet must not be overwritten or released to test the new path. The first automated completion route remains restricted to `catalog/needs.json`, requires exact-head protected evidence and does not issue G6 review approval or certify executable modules.
