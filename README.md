# Second Look

Describe the tree, answer a few questions, get a price. A phone page for whoever prices tree removals with the customer standing there. What and why: [docs/PRD.md](docs/PRD.md).

**Start it:** install [uv](https://docs.astral.sh/uv/getting-started/installation/), run `uv run uvicorn app.server:app`, open http://localhost:8000. Without a key it runs on saved AI responses: tap **Example: Oak by the house**. Anything else you say is saved, and you answer by tapping. For the real AI, copy `.env.example` to `.env` and add an OpenAI key. Phones need https for the microphone.

## How it works

```
voice or text ─> understand.py ─> questions.py ─> price.py ─────> quote.py ─> customer
(saved first)    AI: words into   what is still   hours x         PDF with
                 listed answers   missing         his rate        his logo
                                      └─ decision_table.json ─┘   └─ past jobs with real hours feed price.py

businesses (name, logo, tax) ── owners (cookie id, rates) ──< jobs (answers, price, real hours) ──< recordings (his words)
                                                                 ├──< remarks (his own additions) >── own_questions
                                                                 └── quotes (number, PDF)
```

First he enters his business and rates. Then there are two windows: the quote he works on, and all his projects. Code asks up to five checks he left out. If he mentions something the table lacks, such as a wasp nest, he says how many hours it adds, and from the next job the app asks about it by itself. Once the wires are cleared, the price follows every answer, and he agrees or sets his own. The next price also learns from finished jobs of the same type and height: one job moves it a third of the way to his real hours and rate, three all the way.

| File | Language | What it does |
|---|---|---|
| `app/server.py` | Python | Every address the phone calls, and the order of the steps |
| `app/understand.py` | Python | The AI part: voice to text, text to listed answers |
| `app/questions.py` | Python | Picks what to ask, and the warnings |
| `app/remarks.py` | Python | Learns new questions from what he mentions |
| `app/price.py` | Python | Hours, price, equipment, and learning from past jobs |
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
- The saved responses were written by hand. The real model has read one typed job so far, so we can't say how well it reads or notice if it gets worse. That check comes first next week.

**Cost of one quote: about 1 cent (estimate).** One minute of speech at $0.0045 (`gpt-transcribe`), plus two readings of about 800 tokens in and 600 out at $1 and $5 per million (`gpt-6.1-terra`). At 1,000 customers with 40 quotes a month each (our assumption) that is about $500 a month against $30,000 in subscriptions. That needs sign-in, a limit on AI calls per phone, and Postgres instead of SQLite.

## From merge to live

| Three real runs, in seconds | Checks | Image | Deploy, dry run | Whole run |
|---|---|---|---|---|
| [Branch, cold cache](https://github.com/Amirshrim/SecondLook/actions/runs/52952018815/attempts/1) | 21 | 21 | 16 | 46 |
| [Branch, warm cache](https://github.com/Amirshrim/SecondLook/actions/runs/52952264321/attempts/1) | 15 | 37 | 16 | 60 |
| [The merge to main](https://github.com/Amirshrim/SecondLook/actions/runs/52954598574), cold | 16 | 22 | 16 | 44 |

Building the image (9 to 27) and the type check (5 to 9) take most of the time. uv and running jobs side by side make it fast. The package cache saves almost nothing. From merge to a running, checked version: **44 s**, a dry run on GitHub's machine. The checks are lint, format, types and tests, and the image builds at the same time. The deploy takes 16 s. There are no database migrations yet. The health check inside it takes under 1 s (estimate for a real server: 5 s, and an update stops the app for a few seconds). Rollback: re-run the deploy job of an older run, 15 s in a dry run.

## Amir's decisions

- The product suggests a price. The AI tool had argued against it.
- Voice in, at most five questions about what he didn't say, and the log fills itself. No new chore.
- No WhatsApp agent for missed calls, and no invoices yet.

## Tools and review log

Claude Code did the work as separate agents: product, screens, review, pipeline, and one that teaches Amir the code. Others helped with the PRD and the decision table.

| What the AI got wrong | How it was caught | Fix |
|---|---|---|
| Something he said that is not in the decision table, such as a wasp nest, was dropped without a word | Amir, asking what happens with something new | `765e104` |
| The product didn't learn new things from one job to the next | Amir, asking about learning on the go | `6fede90` |
| Opening two quotes quickly could send one customer the other one's PDF | Reviewing agent, slowing the first PDF down | `2eae92f` |
| Made-up jobs replaced the owner's rate: he set $350 an hour and got $240 | Reviewing agent, pricing a pine as a new owner | `b21f06e` |
| He could get seven questions instead of five | Building agent, running the rules twice in a row | `8ef32c5` |
| A trim was charged $260 for a stump, and the customer wasn't told | Building agent, comparing the price with the message | `b42fe93` |

## Time and what's next

Started 11:26 on 2026-12-31 (Israel time). First full version after about 1.5 hours, this one after about 3.5.
**Cut:** sign-in, a Jobber connection, a link the customer can sign. **Breaks first:** the cookie, because a new phone loses his projects. Then our guessed hours.
**Next week:** test the real model on a schedule, and check the hours against real jobs.
