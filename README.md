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
| Rules and keywords, no AI | 56.7% (68) | 54.6% (53 of 97) | 65.2% (15 of 23) | 12 |
| AI agent | not run yet | | | |

Another 40 cases are kept back for release decisions. The rules get 21 of those right. Every failure is in [`evals/results`](evals/results).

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

- **No AI model has been scored.** The agent was tested with scripted replies only.
- **All data is invented.** Real exports will be messier, and the test notes come from templates.
- **It assumes one mistake per disagreement.** If two mistakes overlap, no single fix is offered and a person has to work it out.
- **One shared staff key**, not personal sign-in. The person types their own name.
- **Not hosted online.**

## Also here

[A quoting agent](docs/quoting-agent.md) that turns a customer's message into a priced quote for approval.
