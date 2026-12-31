# Second Look

Describe the tree, answer a few questions, get a price. A phone page for the person who prices tree removals with the customer standing there. What it does and why: [docs/PRD.md](docs/PRD.md).

**Start it:** install [uv](https://docs.astral.sh/uv/getting-started/installation/), run `uv run uvicorn app.server:app`, open http://localhost:8000. Without a key it runs on saved AI responses: tap **Example: Oak by the house**. Anything else you say is saved, and you answer by tapping. For the real AI, copy `.env.example` to `.env` and put an OpenAI key in it. Phones allow the microphone only over https.

## How it works

```
voice or text ─> understand.py ─> questions.py ─> price.py ─────> quote.py ─> customer
(saved first)    AI: words into   what is still   hours x         PDF with
                 listed answers   missing         his rate        his logo
                                      └─ decision_table.json ─┘   └─ past jobs with real hours feed price.py

businesses (name, logo, tax) ── owners (cookie id, rates) ──< jobs (answers, price, real hours) ──< recordings (his words)
                                                                 └── quotes (number, PDF)
```

The first time, he tells us about his business and sets his rates. The AI picks answers from the table, and code asks up to five checks he left out, then what the price includes. Once the wires are cleared, the price follows every answer. He agrees or sets his own. After three of his own finished jobs of the same type and height, the next price uses their real hours and right prices.

| File | Language | What it does |
|---|---|---|
| `app/server.py` | Python | Every address the phone calls, and the order of the steps |
| `app/understand.py` | Python | The AI part: voice to text, text to listed answers |
| `app/questions.py` | Python | Picks what to ask, and the warnings |
| `app/price.py` | Python | Hours, price, equipment, and learning from past jobs |
| `app/quote.py`, `app/pdf.py` | Python | What the customer's quote says; draws it as a PDF with the font in `app/fonts/` |
| `app/storage.py`, `app/schema.sql` | Python, SQL | Saves and loads; the five tables |
| `app/decision_table.json` | JSON | Questions, answers, hours, warnings, equipment, starting rates. To change one, edit only this file |
| `app/saved_responses.json`, `app/sample_jobs.json` | JSON | AI responses for running without a key; made-up jobs that fill the log and never affect a price |
| `web/index.html`, `web/style.css`, `web/app.js` | HTML, CSS, JavaScript | The screens and cards, how they look (with the title font), and what the buttons do |
| `tests/` | Python | Questions, price and quote, and the whole workflow |
| `pyproject.toml`, `uv.lock` | TOML | The packages and their exact versions |
| `.github/workflows/pipeline.yml` | YAML | What runs on every push |
| `Dockerfile`, `compose.yaml` | Dockerfile, YAML | Packs the app; runs it with https and a disk for the saved jobs |

## How the AI is kept in check

- It must return a fixed structure (`Reading` in `understand.py`). It never sees or sets a price.
- Code drops an answer that is not on the list, or whose quoted words he didn't say. Then we simply ask him.
- He sees the words behind each answer and can correct it. What he taps wins over what the AI heard.
- A busy or failed call is tried twice more. Then his words stay saved, he can try again, or finish by tapping.
- The saved responses were written by hand and the real model has not been run yet, so we don't know how well it reads. Nothing would tell us if it got worse: that check is first on next week's list.

**Cost of one quote: about 1 cent (estimate).** One minute of speech at $0.0045 (`gpt-transcribe`), plus two readings of about 800 tokens in and 600 out at $1 and $5 per million (`gpt-6.1-terra`). At 1,000 customers with 40 quotes a month each (our assumption) that is about $500 a month against $30,000 in subscriptions. Before that we would need sign-in, a limit on AI calls per phone, and Postgres instead of one SQLite file.

## From merge to live

Three of our real runs, in seconds. Checks and image run side by side, then the deploy.

| Run | Checks | Image | Deploy, dry run | Whole run |
|---|---|---|---|---|
| [Branch, cold cache](https://github.com/Amirshrim/SecondLook/actions/runs/52952018815/attempts/1) | 21 | 21 | 16 | 46 |
| [Branch, warm cache](https://github.com/Amirshrim/SecondLook/actions/runs/52952264321/attempts/1) | 15 | 37 | 16 | 60 |
| [The merge to main](https://github.com/Amirshrim/SecondLook/actions/runs/52954598574), cold | 16 | 22 | 16 | 44 |

Most of the time goes to building the image (9 to 27) and the type check (5 to 9). Tests take 2 to 3. Running jobs side by side and uv make it fast. The package cache saves almost nothing: installing takes a second anyway.

| Step | Time | |
|---|---|---|
| CI: lint, format, types, tests | 16 s | measured |
| Build and push the image, at the same time | 22 s | measured |
| Deploy. No database migrations yet | 16 s | measured, dry run on GitHub's machine |
| Health check | under 1 s; about 5 s on a real server | measured; estimated |
| Rollback: re-run the deploy job of an older run | 15 s | measured, dry run on a branch |

From merge to a running, checked version: 44 s, as a dry run. A real update stops the app for a few seconds (estimate).

## Amir's decisions

- The product suggests a price. The AI tool had argued it should never give a number.
- At most five questions, only about what he didn't say.
- Voice in, and the log fills itself, so there is no new chore.
- No WhatsApp agent for missed calls and no invoices in version 1.

## Tools and review log

Claude Code did the work as separate agents: one wrote the product, one designed and built the screens, one reviewed, one built the pipeline, one teaches Amir the code. Others helped with the PRD, the decision table and the quotes.

| What the AI got wrong | How it was caught | Fix |
|---|---|---|
| Opening two quotes quickly could send one customer the other one's PDF | Reviewing agent, slowing the first PDF down | `2eae92f` |
| Made-up sample jobs replaced the owner's rate: he set $350 an hour and got a price at $240 | Reviewing agent, pricing a pine as a new owner | `b21f06e` |
| He could get seven questions instead of five | Building agent, running the rules twice in a row like the server | `8ef32c5` |
| A trim was charged $260 for a stump, and the customer's message didn't say so | Building agent, comparing the price with the message | `b42fe93` |

## Time and what's next

Started 11:26 on 2026-12-31 (Israel time). The first full version was ready about 1.5 hours later, this one after about 3.5.

- **Cut:** sign-in, a Jobber connection, a link the customer can sign.
- **Breaks first:** the cookie. A cleared browser or a new phone loses his log. Then our guessed hours.
- **Next week:** run the examples through the real model on a schedule, and check the hours against real jobs.
