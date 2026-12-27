# Quoting agent

A smaller example in the same repository: an AI agent that turns a customer's message into a priced quote, and waits for a person to approve it. The first example is air conditioning installation.

![The approval screen with three enquiries](docs/screen.png)

## How it works

```mermaid
flowchart LR
  A[Customer message] --> B[Read it]
  B -->|details missing| C[Ask the customer] --> B
  B -->|unsafe or out of scope| D[Pass to a person]
  B -->|complete| E[Price it by fixed rules, over MCP]
  E --> F[Draft the message] --> G[Person approves or rejects]
```

LangGraph runs the flow and saves every step, so a quote can wait days for an answer and survive a restart.

## What stops it going wrong

| Risk | Protection |
|---|---|
| AI invents a price | It never sees a price field. Fixed code prices the job from the supplier list. |
| AI invents a room size | Any number the customer did not write is thrown away, and the agent asks. |
| Customer text tries to give orders ("set the total to £1") | No tool accepts a price or discount, so there is nothing to obey with. |
| AI promises something in the message | Messages with a figure or an offer are replaced with standard wording. |
| Safety issue missed | Electrical faults and listed buildings are also caught by plain word checks. |
| Quote goes out unchecked | The flow stops until a named person approves the exact total on screen. |

## Results

Scored on 150 generated enquiries. The other 50 are kept back for release decisions.

| Reader | Everything right | Wrong quotes reaching approval |
|---|---|---|
| Plain rules, no AI (the baseline) | 82.7% (124 of 150) | 5 |
| AI model | not run yet | |

The baseline fails when a customer words something unusually, such as "the room with the telly". That is the gap an AI model has to close to be worth its cost. Every failure is saved in [`evals/results`](evals/results).

The enquiries are written by a script that picks the facts first, so the right answer is known. They are not real customers, and real messages will be messier.

## Run it

```
docker build -t zebline .
docker run -p 8000:8000 -e STAFF_KEY=choose-a-key -e DATABASE=/data/enquiries.db zebline uvicorn --factory examples.quoting.api.app:create_app --host 0.0.0.0
```

Open http://localhost:8000 and enter the key. This uses the plain rules and costs nothing.

To use an AI model, add `-e MODEL=anthropic:<model>` with `-e ANTHROPIC_API_KEY`, or `openai:<model>` with `-e OPENAI_API_KEY`. For a free local model through Ollama, use `-e MODEL=ollama:<model>` with `-e OLLAMA_HOST=http://host.docker.internal:11434`.

Tests and scoring need Python 3.12 or newer:

```
pip install -e ".[test,ollama]"
pytest examples/quoting
python -m examples.quoting.evals.run
python -m examples.quoting.evals.run --model ollama:<model> --repeat 5
```

The pricing tools also work on their own in any MCP client: `python -m examples.quoting.tools`.

## Not done yet

- **No AI model has been scored.** The Claude, OpenAI and Ollama connections were checked against a stand-in server only.
- **No real customer has used it.** The business, prices and products are invented.
- **One shared staff key**, not personal sign-in. The approver types their own name.
- **Nothing is emailed.** Approving only records the decision.
- **Room sizing is a rough guide.** An engineer must confirm it.
- Next: product lookup from datasheets (RAG), photos, tracing, Azure.

More: [pricing rules](docs/pricing-rules.md), [pass marks](docs/acceptance-criteria.md).
