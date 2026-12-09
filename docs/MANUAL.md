# Jcode manual

## Planning new assignments

Interactive daemon requests on Jcode-managed model routes run a planning pass before execution. The pass reads recent session context and asks the selected model to distinguish an independent assignment from a continuation, clarification, or chat. For an independent assignment, Jcode appends pending work and a verification step to the existing todo list and records its goal as undelivered. Execution starts only after the plan is saved. An automatic wake or retry does not run task intake again.

If intake cannot read or save the plan, times out, or receives an invalid response, the turn reports a planning error without starting execution. Retry the request after resolving the error. A model can still misclassify ambiguous text. This preflight does not run on provider-owned agent loops, restricted sessions without the built-in todo tool, or standalone headless runs. It uses the same configured model and account, and adds a model call per eligible user turn.
