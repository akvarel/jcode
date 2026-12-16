# Fork update to v1.9.0

The integration starts at deployed fork commit `18b7c888a` and merges upstream
stable `v1.9.0` (`00b4e084f`, published December 15, 2026). It retains fork
ancestor `d62f104db` and does not restore the upstream release publisher.

- Keep coordinator intake, scoped executor references, linked and standalone
  swarm modes, verified step blockers, and bounded continuation with stalled
  plan recovery. Use the upstream locked lane-write path for linked spawns.
- Keep watchdog-backed background reconciliation and adopt the upstream atomic
  status writer. Exercise the atomic replacement path in the concurrent-reader
  regression.
- Preserve `jcode run --plan-ref` alongside upstream video input, and retain
  upstream todo future-direction review and sync-wait notifications without
  replacing the fork's saved-plan continuation policy.

Before installation, run the local guardrails and fork regression tests for
intake, failover, todo policy, linked and standalone swarm handoff, the CLI plan
reference, and atomic background status. Install from the clean integration
commit and verify the live daemon after a graceful reload.
