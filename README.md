# Second Look

Describe the tree, answer a few questions, get a price. A phone page for whoever prices tree removals with the customer standing there. What and why: [docs/PRD.md](docs/PRD.md).

**Start it:** install [uv](https://docs.astral.sh/uv/getting-started/installation/), run `uv run uvicorn app.server:app`, open http://localhost:8000. Without a key it runs on saved AI responses: tap **Example: Oak by the house**. Other words are saved, and you answer by tapping. For the real AI, copy `.env.example` to `.env` and add an OpenAI key. Phones need https to record.

## How it works

```
voice or text ─> understand.py ─> questions.py ─> price.py ─────> quote.py ─> customer
(saved first)    AI: words into   what is still   hours x         PDF with
                 listed answers   missing         his rate        his logo
                                      └─ decision_table.json ─┘   └─ past jobs with real hours feed price.py

businesses (name, logo, tax) ── owners (cookie id, rates) ──< jobs (answers, price, real hours) ──< recordings (his words)
                                                                 ├──< remarks (his additions) >── own_questions
                                                                 └── quotes (number, PDF)
```

Once the wires are cleared, the price follows every answer. If he mentions something new, such as a wasp nest, he gives its hours and the next job asks about it. Each similar finished job, up to three, moves the next price a third closer to his real hours and rate.

| File | Language | What it does |
|---|---|---|
| `app/server.py` | Python | Every address the phone calls, and the order of the steps |
| `app/understand.py` | Python | The AI part: voice to text, text to listed answers |
| `app/questions.py`, `app/remarks.py`, `app/price.py` | Python | What to ask, and the warnings; his own questions; hours, price, equipment, and learning |
| `app/quote.py`, `app/pdf.py` | Python | What the customer's quote says; draws it as a PDF with the font in `app/fonts/` |
| `app/storage.py`, `app/schema.sql` | Python, SQL | Saves and loads; the seven tables |
| `app/decision_table.json`, `app/saved_responses.json`, `app/sample_jobs.json` | JSON | Questions, hours, warnings, equipment and rates, changed only here; real AI responses for running without a key; made-up projects |
| `web/index.html`, `web/style.css`, `web/app.js` | HTML, CSS, JavaScript | The screens, how they look, and what the buttons do |
| `tests/`, `pyproject.toml`, `uv.lock` | Python, TOML | Checks the rules and the whole workflow; the packages and their versions |
| `.github/workflows/pipeline.yml`, `deploy/Dockerfile`, `deploy/compose.yaml` | YAML, Dockerfile | What runs on every push; packs the app; runs it with https and a disk |

## How the AI is kept in check

- It must return a fixed structure (`Reading` in `understand.py`) and never sees or sets a price. Code drops an answer that is not on the list, or whose quoted words he didn't say. Then we ask him.
- He sees the words behind each answer. What he taps wins over what the AI heard.
- A failed call is tried twice more. His words stay saved, so he can try again or finish by tapping. Nothing would tell us yet if the model got worse.

**Cost of one quote: about 1 cent (estimate).** A minute of speech at $0.0045 (`gpt-transcribe`) and two readings by `gpt-6.1-terra` (800 tokens in, 600 out, at $1 and $5 per million). 1,000 customers with 40 quotes a month (assumption) cost about $500 and pay $30,000. That needs sign-in, a limit on AI calls, and Postgres.

## From merge to live

Every push runs five stages, 1 and 2 side by side. Nothing is live yet: stages 3 to 5 run on a **mock server**, a temporary machine of GitHub's.

| Seconds | 1. CI | 2. Build and push | 3. Deploy | 4. Health check | 5. Rollback | Whole run |
|---|---|---|---|---|---|---|
| Measured: [cold cache](https://github.com/Amirshrim/SecondLook/actions/runs/52976970264/attempts/1) | 31 | 25 | 9 | under 1 | 6 | 73 |
| Measured: [same code, warm cache](https://github.com/Amirshrim/SecondLook/actions/runs/52976970264/attempts/2) | 21 | 18 | 8 | under 1 | 3 | 55 |
| Measured: [a merge to main](https://github.com/Amirshrim/SecondLook/actions/runs/52954598574), before stage 5 existed | 16 | 22 | 11 | under 1 | | 44 |
| Estimated: a real server | same | same | 10 | 5 | 10 | |

- **CI** is lint, format, types and tests. **Deploy** starts the new image, which creates missing database tables. There are no other migrations yet. **Rollback** starts the last good image again.
- Caches cut the type check from 11 to 1, and the image push from 8 to 2. The image build stays at 7 to 13. Caching the packages saves about 1. Tests (7) now take the most.

## Amir's decisions

- The product suggests a price. The AI tool had argued against it.
- Voice in, at most five questions about what he didn't say, and the log fills itself.
- No WhatsApp agent for missed calls, and no invoices yet.

## Tools and review log

Claude Code, as separate agents: product, screens, review, pipeline, and one that teaches Amir the code.

| What the AI got wrong | How it was caught | Fix |
|---|---|---|
| Something he said that is not in the table was ignored | Amir, asking about new things | `765e104` |
| It didn't learn new things from job to job | Amir, asking about learning | `6fede90` |
| A recording of only wind silently made an empty job | Amir asked, an agent tested it | `3837e0d` |
| A customer could get another customer's PDF | Reviewing agent, slowing one PDF down | `2eae92f` |

## Time and what's next

Started 11:26 on 2026-12-31 (Israel time). First full version after about 1.5 hours, this one after about 3.5.
**Cut:** sign-in, a Jobber connection, a link the customer can sign. **Breaks first:** the cookie, because a new phone loses his projects. Then our guessed hours. **Next week:** run the examples through the real model every day.
