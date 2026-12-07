# Coordinator dispatch pilot

Run `python3 scripts/coordinator_dispatch.py /tmp/event.json` from the repository.
An event is a JSON object, for example:

```json
{"state":"passed","gate":"passed","operation":"summary"}
```

Run the dispatcher once from the workflow's completion handler. A `running`
event returns `wait` without calling a model. The dispatcher itself does not
poll, wait on a process, change configuration, or deploy anything.

The default shadow mode emits a JSON decision to stdout. Only `operation:
summary` with a passed process and a `passed` or `not_applicable` gate can
return `summary`. A failed gate, change or missing half of a revision pair,
missing gate status, or any other operation returns `review`. The caller
hands those cases to the existing coordinator. There is no auto-escalation
call and model text can never authorize a release.

Pass `--summarize` to opt in to one Jcode call to the OpenRouter free route.
Only the process and gate enums enter the prompt. No logs, credentials or
revision data are passed. Provider failure, timeout or malformed JSON uses a
fixed summary instead. Stdout includes the route, reason and reported token
counts when available. Model text is advisory and must not drive automation.

Run `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s scripts -p
 test_coordinator_dispatch.py` as one line to replay the release incidents
and test the optional subprocess contract without making a model call.

## Attach to a local dev gate

Prefix the existing validation command with the shadow runner. Use a fresh
log file for each run. For example, from a Flatly backend checkout:

```sh
python3 /path/to/jcode/scripts/coordinator_shadow_gate.py \
  --log /tmp/flatly-shadow-unique.log -- mvn -B verify -DSCHEMA_GENERATE=NONE
```

This wrapper blocks until the child command exits without polling or invoking
Jcode. It emits only a start and a completion decision, preserves the child's
exit status, and never executes a release step. The JSON lines measure the
shadow decisions, not actual avoided coordinator calls. Compare them with
runtime request records before claiming savings.

## Pilot checkpoint (2026-12-07)

Paused after a local Flatly Maven run of `OpenRouterCatalogCheckTest`: both
tests passed in a 29.92-second run. The wrapper emitted `wait` then `summary`
without invoking a model. A separate test confirmed `review` and preservation
of a nonzero exit code. The optional free route was tested with a stub only.

Resume from branch `feat/coordinator-shadow-dispatch` (wrapper at `f533bf011`).
Attach one dev CI gate in shadow mode, then compare actual coordinator calls
and tokens across comparable runs. Verify failed gates and stale revisions
before any rollout. CI is not wired, token savings are not measured, and the
existing release gates and reviewer retain authority.
