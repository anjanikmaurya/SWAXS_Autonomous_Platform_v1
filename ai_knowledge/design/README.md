# Design knowledge sets (Analyser only)

One JSON file per chemistry, written by the Autonomous Analyser's Knowledge tab
(`src/design_knowledge/store.py`). Each file has two parts. The Design loop
part: approved, draft and retired cards, verdicts, the finished campaigns that
used the set (with their measured runs), the harness settings and replay
evaluations. The Fitter part (`fitter`, since October 2026): what the AI fitter
reads, i.e. the chosen sources, notes and judged fits
(`src/fitting/fit_knowledge.py`). Plus a version and a change log. In git, so a set travels with the code; use Export / Import to share
one by file (imported cards arrive as drafts).

This is knowledge for choosing the next recipe and fitting its curves. The assistant (Guinier) does not
read it, and nothing here is indexed. `SWAXS_DESIGN_KNOWLEDGE_DIR` overrides the
folder.
