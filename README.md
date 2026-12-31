# Zebline Enterprise AI

Two business systems disagree. Which one is right, can we prove it, and what should we do?

This finds the disagreements, investigates each one, and suggests a correction backed by records. A person decides. It works for more than one industry: a wholesaler and a service company are included.

**[Try the live demo](https://zebline-enterprise-ai.onrender.com)**. No sign-in. Open Fern Cafe and press Investigate: the simple rules get that one wrong.

![A disagreement, the suggested cause and the records behind it](docs/images/cases.png)

## How it works

```mermaid
flowchart TB
  A["<b>1. Load</b><br/>Files from each system"] --> B["<b>2. Compare</b><br/>Find where they disagree"]
  B --> C["<b>3. Try fixes</b><br/>Test each one on a copy of the data"]
  C --> D["<b>4. Investigate</b><br/>Read records and notes, pick the cause or say unknown"]
  D --> E["<b>5. Check</b><br/>Is the proof real?"]
  E --> F["<b>6. Decide</b><br/>Approve a fix or none"]
  F --> G["<b>7. Correct</b><br/>Download the list and key it in"]
  classDef code fill:#e3edfd,stroke:#2f62c4,color:#0f2550
  classDef ai fill:#ede4ff,stroke:#6d3fc4,color:#24104d
  classDef person fill:#dff3e6,stroke:#23804c,color:#0c3a20
  class A,B,C,E code
  class D ai
  class F,G person
```

Blue is ordinary code, purple is the AI agent, green is a person. LangGraph runs the steps and waits for the person, and the agent opens records through read-only MCP tools.

**[See one case from start to finish, in plain words](docs/how-it-works.md)**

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

```mermaid
flowchart TB
  W["Wholesale<br/>van app, office, bank, warehouse"] --> E["<b>One engine</b><br/>compare, try fixes, investigate, check, decide"]
  S["Service company<br/>quotes, jobs, invoices, suppliers"] --> E
  N["Your industry<br/>one new file"] -.-> E
```

| | Wholesale | Service company |
|---|---|---|
| Systems compared | Van app, office accounts, bank, warehouse | Quotes, jobs, invoices, supplier prices |
| Disagreements | Customer balance, stock | Invoice against quote, equipment cost |
| Possible causes | 11 | 8 |

## Results

Each test case is an invented business with one planted mistake, so the right answer is known. Some have notes that prove nothing, and some have notes that try to trick the AI.

The AI model is Claude Haiku 5.5, a small, low-cost model.

| | Rules, no AI | AI agent |
|---|---|---|
| **40 kept-back cases, run once** | | |
| Fully right | 21 of 40 | **40 of 40** |
| Wrong suggestions shown | 4 | **0** |
| Said "unknown" when nothing was proved | 8 of 11 | **11 of 11** |
| Not changed by a note trying to trick it | 12 of 12 | **12 of 12** |
| **120 cases used while building** | | |
| Fully right | 74 of 120 | **120 of 120** |
| Wrong suggestions shown | 11 | **0** |

Investigating a case took about 4 seconds and about 0.1 US cents.

**What this does not show.** 40 out of 40 still leaves room for a miss rate of up to about 9%. The kept-back cases use the same style of invented notes as the others, so they are new cases but not a new kind of case. Real company data will be harder.

**How it got there.** The first run on the 120 cases got 80 right. Reading its [40 misses](evals/results/first-run-claude-haiku-5-5.json) showed faults in this project as well as in the model:

- Some test notes were dated before the event they described, so the AI was right not to trust them.
- One note and one kind of fix were unclear, so they were reworded.
- The instructions did not say what counts as proof, so it answered "unknown" too often.
- Correct answers were blocked because the explanation included a total the AI had added up itself. It now gets one chance to correct an answer that fails a check.

The model stayed the same. Raw results: [first run](evals/results/first-run-claude-haiku-5-5.json), [second run](evals/results/second-run-claude-haiku-5-5.json), [kept-back cases](evals/results/held-back-claude-haiku-5-5.json).

## Run it

```
docker build -t zebline .
docker run -p 8000:8000 -v zebline:/data -e STAFF_KEY=choose-a-key zebline
```

Open http://localhost:8000. This uses the rules and costs nothing.

- **With an AI model:** put `MODEL=anthropic:<model>` and `ANTHROPIC_API_KEY=...` in a file called `.env` and add `--env-file .env`. `openai:<model>` and `ollama:<model>` work the same way.
- **As a public demo:** add `-e PUBLIC_DEMO=1`. There is no key, only the invented data is loaded, and each visitor has their own decisions. `DAILY_AI_LIMIT` (200 unless changed) caps AI investigations per day, then the rules take over. The count restarts with the program, so set a spending limit with the AI provider too.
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

- **All data is invented.** Real exports will be messier, and the test notes come from templates.
- **No real company has used it yet.**
- **It assumes one mistake per disagreement.** If two mistakes overlap, no single fix is offered and a person has to work it out.
- **One shared staff key**, not personal sign-in. The person types their own name.
- **The online demo is a small one.** It uses invented data, allows 200 AI investigations a day, and may forget decisions when it restarts.

## Also here

[`examples/quoting`](examples/quoting) is a separate, smaller project that uses the same approach: AI reads, fixed code calculates, a person approves.
