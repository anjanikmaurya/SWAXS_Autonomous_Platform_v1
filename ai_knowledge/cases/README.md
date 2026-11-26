# Expert cases

Worked examples judged by an expert: a curve or result, the verdict, and why.
The assistant will cite these as precedent. To be filled (knowledge pack).
One JSON file per case is planned: `{id, question, data, verdict, reasoning, author, date}`.

Status (November 2026): empty. Who reads it today: only the AI fitter
(`src/fitting/fit_knowledge.py`, `expert_cases()`, the "Expert cases" part of a
knowledge base's Fitter part, at most 10 per fit). The assistant (Guinier) does
not read this folder yet. The fitter needs `verdict` and uses `id`, `question`,
`verdict` and `reasoning`; files without a `verdict` are skipped.
