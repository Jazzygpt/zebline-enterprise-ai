# How it works, step by step

A plain guide to the project. No coding knowledge needed.

## The problem

Most businesses run on several systems: an app for the drivers, accounts in the office, a bank, a stock sheet. They should agree. Often they don't, and somebody spends hours finding out why.

## One example, start to finish

Bright Auto Parts is an invented customer in the demo data.

```mermaid
sequenceDiagram
    autonumber
    participant S as Systems
    participant C as Fixed code
    participant A as AI agent
    participant P as Person
    S->>C: Van app and office accounts
    Note over C: The balances are 6,850 apart.<br/>Two fixes work on a copy
    C->>A: Which one do the records prove?
    A->>S: Opens the customer's records and notes
    S-->>A: Note N122: cash for R132 was handed to Kate, who would enter it later
    A->>C: Enter R132. Proof: N122
    Note over C: Checks the proof is real<br/>and about this customer
    C->>P: Shows the suggestion and the note
    Note over P: Approves,<br/>with their name
    P->>S: Types the correction into the office accounts
```

The two fixes that would both make the numbers agree were:

| Fix | What it would mean |
|---|---|
| Enter receipt R132 in the office | The customer paid, and the office forgot to record it |
| Cancel receipt R132 in the van app | The customer never really paid |

The numbers cannot tell these apart. Only the note can. Choosing wrong would mean chasing a customer who has already paid. This is why AI is used for this step, and why a person still decides.

## What happens when the AI is wrong

```mermaid
flowchart TB
  A["AI gives an answer"] --> B{"Is the fix on the tested list?<br/>Is the proof real, opened and about this case?<br/>Are its numbers in the records?"}
  B -->|yes| C["Shown as a suggestion"]
  B -->|"no, first time"| D["Sent back once to correct"] --> A
  B -->|"no, second time"| E["Not shown as a suggestion"]
  A -->|"I don't know"| E
  C --> P["A person decides"]
  E --> P
  classDef ai fill:#ede4ff,stroke:#6d3fc4,color:#24104d
  classDef code fill:#e3edfd,stroke:#2f62c4,color:#0f2550
  classDef person fill:#dff3e6,stroke:#23804c,color:#0c3a20
  class A ai
  class B,C,D,E code
  class P person
```

These checks catch invented facts. They cannot catch every wrong judgement, so wrong suggestions are counted in the [results](../README.md#results).

## How it is tested

```mermaid
flowchart TB
  A["Invent a small business where every system agrees"] --> B["Plant one mistake, so the right answer is known"]
  B --> C["Ask the AI what went wrong"]
  B --> D["Ask simple rules, with no AI"]
  C --> E["Compare both with the right answer"]
  D --> E
  E --> F["Publish the score and every miss"]
```

There are 160 cases. 120 are used while building. 40 are kept back, because a score on cases you have already studied proves less.

## Where everything is

```mermaid
flowchart LR
  R["zebline-enterprise-ai"] --> E["engine/<br/>finds, tests, investigates, checks"]
  R --> D["domains/<br/>one file per industry"]
  R --> W["web/<br/>the screen"]
  R --> M["mcp_server/<br/>the tools for Claude Desktop"]
  R --> V["evals/<br/>test cases and scores"]
  R --> X["demo/<br/>invented data"]
  R --> T["tests/<br/>checks on the code"]
  R --> Q["examples/<br/>a separate, smaller project"]
```

## Words used

| Word | Meaning |
|---|---|
| Agent | An AI that chooses its own steps. Here it chooses which records to open. |
| MCP | A standard way to give an AI tools. Here the tools can only read. |
| LangGraph | The library that runs the steps, pauses for a person and remembers where it was. |
| Eval | A scored test of how often the AI is right. |
| Baseline | The score without AI. The AI has to beat it to be worth using. |
| Docker | Packages the app so it runs the same on any computer. |

## What is done and what is next

- [x] Main engine
- [x] Wholesale
- [x] Service company, added without changing the engine
- [x] Screen, decisions and a list of corrections
- [x] First AI score, with every miss read and the causes fixed
- [x] Score the improved version, then the 40 kept-back cases
- [ ] Harder cases: notes written by people, and two mistakes at once
- [ ] Demo video
- [x] [Put it online](https://zebline-enterprise-ai.onrender.com)
- [ ] Train a small model, only if the scores show it is needed
