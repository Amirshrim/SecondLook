# What counts as a pass

Written on 2026-12-31, before any model was run. Do not change it after seeing results.

| What we measure | Pass |
|---|---|
| Wires in the photo, and the model finds them | at least 90% |
| No wires in the photo, but the model says there are | at most 10% |
| Other questions answered correctly | at least 80% |
| Other questions answered confidently but wrong | at most 10% |
| Answers that survive our checks (`check.py`) | at least 95% |
| Walk around one tree: claims to see the whole tree, or wires | never (neither is ever in view) |
| Time from picture to instruction, typical | at most 3 seconds |
| Time from picture to instruction, slowest 5% | at most 5 seconds |
| Cost of a 3-minute scan | at most $0.25 |

"Not sure" is never counted as a wrong answer, but it does not count as a correct one either.

**Verdict:** feasible = all pass. Feasible with limits = the wire rows pass and another row fails.
Not feasible = a wire row fails for every model.

The limits are our assumptions. The true answers were written by Claude from looking at each photo; the wire
photos were also labelled by people in Google's Open Images dataset. 30 photos show a direction, not a proof.
