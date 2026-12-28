# Research to original brief

Independent EIOX prompt template derived from the reference's research-to-production handoff. This is not a recovered creator prompt.

Inputs: supplied demand observations with URLs and dates; audience; product or service type; owned or licensed source materials; budget and output constraints.

Task: identify recurring user needs and evidence-backed opportunities. Separate observed facts from assumptions. Propose three original concepts that address those needs without reproducing another seller's artwork or brand. For each concept, return an evidence list, intended use, original visual direction, deliverable formats, acceptance checks and unresolved questions. Do not invent sales data or claim market validation.

Return JSON: {"concepts":[{"id":"...","need":"...","evidence":[{"url":"...","observation":"...","date":"..."}],"original_direction":"...","deliverables":["..."],"acceptance_checks":["..."],"unknowns":["..."]}]}.

Human selects a concept before production.
