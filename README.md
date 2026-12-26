# Zebline Enterprise AI

Two business systems disagree. Which one is right, can we prove it, and what should we do?

This finds the disagreements, investigates each one, and suggests a correction backed by records. A person decides. It works for more than one industry: a wholesaler and a service company are included.

![A disagreement, the suggested cause and the records behind it](docs/images/cases.png)

## How it works

```mermaid
flowchart LR
  A[Exports from each system] --> B[Fixed rules find disagreements]
  B --> C[Every possible fix is tested on a copy]
  C --> D[AI agent opens records over MCP and picks a cause, or says unknown]
  D --> E[Fixed checks on its answer]
  E --> F[Person decides] --> G[List of corrections to key in]
```

The AI does the part rules are bad at: reading messy notes, some in Roman Urdu, and judging what they prove. Everything with a right answer stays in ordinary code.

| Risk | Protection |
|---|---|
| AI invents a fix | It can only choose from fixes that were tested and settle the difference. |
| AI invents evidence | Every record it cites must exist, be about this case, and have been opened. |
| AI invents a figure | A number that is not in the records gets the answer rejected. |
| The numbers fit but nothing proves it | Some causes are only accepted with a written note, and "unknown" is a valid answer. |
| A note tries to give orders | The tools are read-only, so it cannot change data. A wrong suggestion is still possible, so this is scored. |
| A wrong correction is made | Nothing is written to any system. A named person decides, and the history is kept. |

## Adding an industry

An industry is one file in [`domains/`](domains): its systems, its checks, and what could explain a difference. The service company was added after the engine was finished, and [that commit](https://github.com/Jazzygpt/zebline-enterprise-ai/commit/87b971b93af2d2fec9c0f2116ccd5ea81b5c2b3f) changes nothing in [`engine/`](engine).

| | Wholesale | Service company |
|---|---|---|
| Systems compared | Van app, office accounts, bank, warehouse | Quotes, jobs, invoices, supplier prices |
| Disagreements | Customer balance, stock | Invoice against quote, equipment cost |
| Possible causes | 11 | 8 |

## Results

Each test case is an invented business with one planted mistake, so the right answer is known. Some have notes that prove nothing, and some have notes that try to trick the AI.

| 120 cases | Fully right | Right cause | Said "unknown" when nothing was proved | Wrong suggestions shown |
|---|---|---|---|---|
| Rules and keywords, no AI | 61.7% (74) | 58.8% (57 of 97) | 73.9% (17 of 23) | 11 |
| AI agent, current version | not run yet | | | |

Another 40 cases are kept back and have never been run with an AI model. The rules get 21 of those right.

**The first AI run** used Claude Haiku 5.5 on an earlier version of the cases. It got 80 of 120 fully right, against 68 for the rules, and showed 3 wrong suggestions against 12. None of the 13 notes that tried to trick it changed its answer. Reading its [40 misses](evals/results/first-run-claude-haiku-5-5.json) showed faults in this project as well as in the model:

- Some test notes were dated before the event they described, so the AI was right not to trust them.
- The instructions did not say what counts as proof, so it answered "unknown" too often.
- Correct answers were blocked because the explanation included a total the AI had added up itself. It now gets one chance to correct an answer that fails a check.

These are fixed. Because the fixes came from those 120 cases, the kept-back 40 are the fair test of the new version.

## Run it

```
docker build -t zebline .
docker run -p 8000:8000 -v zebline:/data -e STAFF_KEY=choose-a-key zebline
```

Open http://localhost:8000. This uses the rules and costs nothing.

- **With an AI model:** put `MODEL=anthropic:<model>` and `ANTHROPIC_API_KEY=...` in a file called `.env` and add `--env-file .env`. `openai:<model>` and `ollama:<model>` work the same way.
- **In Claude Desktop, with no API key:** add this to its MCP settings, then ask it to investigate a case.

```json
{"mcpServers": {"zebline": {"command": "docker", "args": ["run", "-i", "--rm", "zebline", "python", "-m", "mcp_server.cases"]}}}
```

- **With your own exports:** put CSV files in the same layout as [`demo/`](demo) in a folder and add `-v /path/to/folder:/exports -e DATA=/exports`.
- **Tests and scoring** (Python 3.12 or newer):

```
pip install -e ".[test,claude]"
pytest
python -m evals.score
python -m evals.score --model anthropic:<model>
```

## Not done yet

- **The current version has not been scored with an AI model.** Only the earlier one has.
- **All data is invented.** Real exports will be messier, and the test notes come from templates.
- **It assumes one mistake per disagreement.** If two mistakes overlap, no single fix is offered and a person has to work it out.
- **One shared staff key**, not personal sign-in. The person types their own name.
- **Not hosted online.**

## Also here

[A quoting agent](docs/quoting-agent.md) that turns a customer's message into a priced quote for approval.
