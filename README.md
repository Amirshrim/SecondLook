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

First he enters his business and rates. One window has the quote, the other all his projects. Once the wires are cleared, the price follows every answer, and he agrees or sets his own. If he mentions something new, such as a wasp nest, he gives its hours and the next job asks about it. Each similar finished job, up to three, moves the next price a third closer to his real hours and rate.

| File | Language | What it does |
|---|---|---|
| `app/server.py` | Python | Every address the phone calls, and the order of the steps |
| `app/understand.py` | Python | The AI part: voice to text, text to listed answers |
| `app/questions.py`, `app/remarks.py`, `app/price.py` | Python | What to ask, and the warnings; his own questions; hours, price, equipment, and learning |
| `app/quote.py`, `app/pdf.py` | Python | What the customer's quote says; draws it as a PDF with the font in `app/fonts/` |
| `app/storage.py`, `app/schema.sql` | Python, SQL | Saves and loads; the seven tables |
| `app/decision_table.json` | JSON | Questions, answers, hours, warnings, equipment, starting rates. To change one, edit only this file |
| `app/saved_responses.json`, `app/sample_jobs.json` | JSON | AI responses for running without a key; made-up projects that never affect a price |
| `web/index.html`, `web/style.css`, `web/app.js` | HTML, CSS, JavaScript | The screens, how they look, and what the buttons do |
| `tests/`, `pyproject.toml`, `uv.lock` | Python, TOML | Checks the rules and the whole workflow; the packages and their versions |
| `.github/workflows/pipeline.yml`, `Dockerfile`, `compose.yaml` | YAML, Dockerfile | What runs on every push; packs the app; runs it with https and a disk |

## How the AI is kept in check

- It must return a fixed structure (`Reading` in `understand.py`). It never sees or sets a price.
- Code drops an answer that is not on the list, or whose quoted words he didn't say. Then we ask him.
- He sees the words behind each answer. What he taps wins over what the AI heard.
- A failed call is tried twice more. His words stay saved, so he can try again or finish by tapping.
- The saved responses were written by hand. The real model has read only a few jobs, and nothing would tell us if it got worse.

**Cost of one quote: about 1 cent (estimate).** One minute of speech at $0.0045 (`gpt-transcribe`), plus two readings by `gpt-6.1-terra` (800 tokens in, 600 out, at $1 and $5 per million). 1,000 customers with 40 quotes a month each (assumption) cost about $500 a month and pay $30,000. That needs sign-in, a limit on AI calls per phone, and Postgres instead of SQLite.

## From merge to live

| Three real runs, in seconds | Checks | Image | Deploy, dry run | Whole run |
|---|---|---|---|---|
| [Branch, cold cache](https://github.com/Amirshrim/SecondLook/actions/runs/52952018815/attempts/1) | 21 | 21 | 16 | 46 |
| [Branch, warm cache](https://github.com/Amirshrim/SecondLook/actions/runs/52952264321/attempts/1) | 15 | 37 | 16 | 60 |
| [The merge to main](https://github.com/Amirshrim/SecondLook/actions/runs/52954598574), cold | 16 | 22 | 16 | 44 |

The image build (9 to 27) and type check (5 to 9) take the most. uv and side-by-side jobs make it fast, not the package cache.

| From merge to a running, checked version: 44 s | Time | |
|---|---|---|
| Checks: lint, format, types, tests | 16 s | measured |
| Image: build and push, at the same time | 22 s | measured |
| Deploy. No database migrations yet | 16 s | measured, dry run on GitHub's machine |
| Health check | under 1 s; about 5 s on a real server | measured; estimated |
| Rollback: re-run the deploy job of an older run | 15 s | measured, dry run on a branch |

## Amir's decisions

- The product suggests a price. The AI tool had argued against it.
- Voice in, at most five questions about what he didn't say, and the log fills itself. No new chore.
- No WhatsApp agent for missed calls, and no invoices yet.

## Tools and review log

Claude Code did the work as separate agents: product, screens, review, pipeline, and one that teaches Amir the code. Others helped with the PRD and the decision table.

| What the AI got wrong | How it was caught | Fix |
|---|---|---|
| Something he said that is not in the table was ignored | Amir, asking about new things | `765e104` |
| It didn't learn new things from job to job | Amir, asking about learning | `6fede90` |
| A recording of only wind made an empty job, with no message | Amir asked, an agent's test confirmed it | `3837e0d` |
| A customer could get another customer's PDF | Reviewing agent, slowing one PDF down | `2eae92f` |

## Time and what's next

Started 11:26 on 2026-12-31 (Israel time). First full version after about 1.5 hours, this one after about 3.5.
**Cut:** sign-in, a Jobber connection, a link the customer can sign. **Breaks first:** the cookie, because a new phone loses his projects. Then our guessed hours. **Next week:** run the examples through the real model on a schedule, to notice if it gets worse.
