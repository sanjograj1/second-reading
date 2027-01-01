# Second Reading

Ask a data assistant "how many active customers do we have?" and it will pick a meaning of *active* and give you a number. It usually won't mention that another meaning gives a different one.

Some assistants fix this by asking a follow-up every time a word is unclear. People soon stop answering.

Second Reading runs the question with every reasonable meaning. If all of them give the same answer, it just answers. If not, it shows the numbers side by side and asks.

![Three meanings, three numbers](docs/asking.jpg)

## Try it

You need Python 3.12+, [uv](https://docs.astral.sh/uv/) and Node 22+.

```bash
cd web && npm install && npm run build && cd ..
uv run second-reading demo
```

Open http://127.0.0.1:8410 and try these two:

- **Revenue in March 2026.** *Revenue* could be before or after refunds. There were no refunds in March, so you get the answer straight away.
- **Revenue in June 2026.** Same words, but there were refunds in June. Now it asks.

The company is made up. The demo doesn't call an AI model: it plays back saved sample replies in the format the model uses. To ask your own questions with an AI model:

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
uv run second-reading live
```

Live mode sends your question and the table definitions to the AI model. The rows stay on your computer.

## How it works

1. The AI model writes one query, plus two to four meanings for each unclear word. Each meaning is a small piece of SQL.
2. The app runs every combination, read-only and with time and row limits.
3. Results within 0.5% of each other count as the same.
4. If they differ, it asks about one word: the one that changes the answer most often. That choice may settle the rest.
5. You can save your choice as the company's meaning, but only if it reproduces the numbers the company already trusts.

![A meaning that contradicts the board report is not saved](docs/checked.jpg)

The last step matters most to me. Here the board report says 467 active customers. Someone who picks "has not cancelled" still gets their answer, 531, but can't make that the official meaning by accident.

## Code

| | |
|---|---|
| `readings.py` | Compares the meanings and decides whether to ask |
| `warehouse.py` | Runs the model's SQL safely |
| `interpreters.py` | The AI model, or the sample replies |
| `service.py` | Questions, choices and saved meanings |
| `web/` | React app |

Tests: `uv run pytest`. More: [product brief](docs/product-brief.md), [design decisions](docs/decisions.md).

## Limits

- It can only compare the meanings the AI model thinks of. If it misses one, you won't be asked about it. The answer always says which meaning it used.
- I haven't measured how often the AI model finds the right meanings. The tests cover everything after that step.
- Running every meaning costs more queries. It stops at 24 combinations.
- It runs on SQLite for one person, with no sign-in.
