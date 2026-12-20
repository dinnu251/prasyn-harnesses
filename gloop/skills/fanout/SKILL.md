---
name: fanout
description: Split a task into independent parts, run them in parallel subagents, then merge the results
argument-hint: <task to split>
disable-model-invocation: true
---
Task to fan out: **$ARGUMENTS**

Run the fan-out-and-synthesize harness:

1. **Decompose.** Break the task into 2–6 independent subtasks with no shared state and minimal overlap. List them explicitly before dispatching. If the task can't be cleanly split, say so and stop — fan-out adds cost with no benefit on tightly coupled work.
2. **Fan out.** Dispatch ALL subtasks in a single turn as parallel subagents (general-purpose, or a matching specialist). Give each only the context it needs — keep them isolated. Dispatching sequentially defeats the purpose.
3. **Barrier.** Wait for every subagent to return before merging. Do not synthesize partial results.
4. **Synthesize.** Hand all worker outputs to the **gloop:gloop-synthesizer** subagent. It dedupes, reconciles conflicts, and produces one coherent result. Surface any conflicts it flags rather than hiding them.

Report the final merged output, plus a one-line note on what each worker contributed.
