# Backlog

The v1.1 to v1.3 items are done: alerts and plan export (v1.1), work orders with a decision log, role-based start,
scenario shocks and a bilingual Power BI report (v1.2), the read-only assistant (v1.3), and the installable app, life in
flight cycles, alert measures and the daily briefing (v1.4). Possible next steps, not scheduled:

| # | Item | Why |
|---|---|---|
| 1 | User login and roles (planner, manager, read-only) | Needed once more than one person uses an instance; today roles are a demo selector (D-005, D-071) |
| 2 | Manual false-alarm marking on alerts | Feeds planner judgement back into alert-quality measurement |
| 3 | Work-order approval that changes the simulated plan | Today work orders are a record and do not alter the simulation |
| 4 | Shop visits and life-limited parts (LLP) | Real removal decisions also depend on LLP limits and shop capacity |
| 5 | Larger local model for the assistant (for example 14B) | The local 8B model scores 25/30 against 28/30 for the hosted model (`docs/assistant_eval.md`) |
| 6 | Streamed assistant answers | A local answer takes about 18 s; showing text as it arrives would feel faster |
