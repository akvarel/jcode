# Jcode manual

## Planning new assignments

Interactive daemon requests on Jcode-managed model routes run a planning pass before execution. The pass reads recent session context and asks the selected model to distinguish an independent assignment from a continuation, clarification, or chat. For an independent assignment, Jcode appends pending work and a verification step to the existing todo list and records its goal as undelivered. Execution starts only after the plan is saved. An automatic wake or retry does not run task intake again.

If intake cannot read or save the plan, times out, or receives an invalid response, the turn reports a planning error without starting execution. Retry the request after resolving the error. A model can still misclassify ambiguous text. This preflight does not run on provider-owned agent loops, restricted sessions without the built-in todo tool, or standalone headless runs. It uses the same configured model and account, and adds a model call per eligible user turn.

## Delegate a step without creating another plan

A swarm worker assigned to a todo step or lane automatically receives a `SESSION/SELECTOR` reference to the coordinator's plan. Existing linked lanes still sync their steps to the coordinator. Use `swarm` with `action: "spawn"`, `standalone: true`, a `label`, and a `prompt` to launch a worker without creating or linking a todo lane. Do not set `phase` in standalone mode.

For an independent CLI executor, pass a reference explicitly:

```sh
jcode run --plan-ref 'session_123/lane:2:api' 'Verify the assigned API work and report the evidence'
jcode run --plan-ref 'session_123/Verify migration' 'Perform only the referenced step'
jcode run 'Summarize this standalone request'
```

A selector can be an exact step ID, an unambiguous step name, or a lane ID. Quote references with spaces. In a coordinator shell tool, `$JCODE_SESSION_ID` is the current session ID, so a coordinator can use `--plan-ref "$JCODE_SESSION_ID/Verify migration"`. The CLI loads a local, read-only snapshot of only the referenced steps and their acceptance criteria. It does not import the todo list or update the coordinator's plan. Report results to the coordinator for acceptance. A missing or ambiguous reference fails before the model runs. Use a separate executor session rather than resuming the coordinator session with `--resume`.
