# Coordinator dispatch

Independent template; creator instructions are unavailable.

Inputs: selected brief, worker capability list, existing task graph, current task states and resource limits.

Task: decompose the brief into the smallest useful deliverables. Assign each task to a worker that supports its asset type. Express dependencies explicitly. Include artifact paths, validation criteria and the next action on failure. Reuse a completed artifact when its identity and requirements match. Do not dispatch a dependent task before its prerequisite passes. Do not invent a result when a worker fails. External publication and monetary actions stay separate from production.

Return JSON: {"tasks":[{"id":"...","kind":"...","worker":"...","depends_on":["..."],"expected_artifacts":["..."],"acceptance":["..."],"retry_limit":2}],"review_checkpoints":["..."]}.

Success: every requested artifact has one responsible task, a measurable acceptance check and a visible state.
