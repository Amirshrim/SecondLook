# Second Look

Describe the tree, answer a few questions, get a price. A phone page for the person who prices tree removals while the customer is standing there. What it does and why: [docs/PRD.md](docs/PRD.md).

## Start it

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) once. Then one command installs everything and starts the server with sample jobs loaded:

```
uv run uvicorn app.server:app
```

Open http://localhost:8000. Without a key it runs on saved AI responses: tap **Example: Oak by the house**, then **Send**. Any other text is saved, and you answer by tapping.

To use the real AI, copy `.env.example` to `.env`, put an OpenAI key in it and start again. Browsers allow the microphone only on `localhost` or over https, so recording from a phone needs an https address.

Checks: `uv run pytest`, `uv run ruff check`, `uv run ruff format --check`, `uv run mypy`.

## How it works

```
 voice or text ──> understand.py ──> questions.py ──> price.py ──> quote.py ──> customer
 (saved first)     AI: words into     what is still    hours x       fixed
                   listed answers     missing          his rate      sentences
                                          ^                ^
                                     decision_table.json   └── past jobs with real hours
```

1. The first time, he sets his crew's hourly rate.
2. He describes the job. The words are saved before the AI reads them.
3. The AI picks answers from the table. Code asks up to five checks he left out, then what the price includes.
4. Code calculates the hours, the price and what to bring. He agrees or types his own price.
5. The quote opens in his messaging app and the job is in the log.
6. After the job he enters the real hours and the right price. After three of his own jobs of the same type and height, the next price uses them.

## Where everything is

| File | Language | What it does |
|---|---|---|
| `app/server.py` | Python | Every address the phone calls, and the order of the steps |
| `app/understand.py` | Python | The AI part: voice to text, text to listed answers |
| `app/questions.py` | Python | Picks what to ask, and the warnings |
| `app/price.py` | Python | Calculates hours, price and equipment, and learns from past jobs |
| `app/quote.py` | Python | Writes the customer's message |
| `app/storage.py` | Python | Saves and loads |
| `app/schema.sql` | SQL | The three tables: `owners` (rates), `jobs` (the log), `recordings` (what he said) |
| `app/decision_table.json` | JSON | The questions, answers, hours, warnings, equipment and starting rates |
| `app/saved_responses.json` | JSON | AI responses for running without a key |
| `app/sample_jobs.json` | JSON | Three made-up past jobs that fill the log. They never affect a price, and `SAMPLE_JOBS=off` removes them |
| `web/index.html` | HTML | The screens |
| `web/style.css` | CSS | How they look |
| `web/app.js` | JavaScript | Records, sends, and shows what the server returns |
| `tests/` | Python | One file for questions, one for price and quote, one for the whole workflow |
| `pyproject.toml`, `uv.lock` | TOML | The packages and their exact versions |

To change a question, its hours or a warning, edit only `decision_table.json`.

## How the AI is kept in check

- It returns a fixed structure (`Reading` in `understand.py`), and it never sees or sets a price.
- An answer is dropped if it is not on the list, or if the words it quotes are not in what he said. Then we simply ask him.
- What he taps always wins over what the AI heard. He sees the words behind each answer and can correct it.
- A busy or failed call is tried again twice. After that his words stay saved, he can try again later, and he can finish by tapping.
- The saved responses were written by hand, because there was no key yet. They show the workflow, not how well the model reads. That still needs a run with a real key.

## Review log: what the AI tools got wrong

| Mistake | How it was caught | Fix |
|---|---|---|
| The three made-up sample jobs replaced an owner's own rate: he set $350 an hour and got a price at $240 | Reviewer: pricing a 30 to 60 ft pine as a new owner | `b21f06e` |
| Learning from past jobs priced below their extras gave a price of -$840 | Reviewer: calling the price function with bad past jobs | `82b91bb` |
| The list stopped at five questions, but calling the function again after five answers brought up the other two, so he got seven | Builder: running the rules twice in a row, as the server does | `8ef32c5` |
| A trim could be charged $260 for a stump, and the customer's message didn't mention it | Builder: comparing the price lines with the message | `b42fe93` |
| For the oak it said "Everything goes out by hand" and also "Bring a mini loader" | Builder: reading the oak's price screen on a phone-sized page. The same mistake with a lift was found later by the reviewer | `431d949`, `7b2b7bb` |

"Builder" is the AI agent that wrote the code, checking its own work. "Reviewer" is a second AI agent that only reviews.

Started 11:26 on 2026-12-31 (Israel time).
