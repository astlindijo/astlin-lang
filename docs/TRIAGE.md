# Evaluate support ticket triage

[The native example](../examples/ai/live/triage.ad) measures whether a model and
a routing policy together choose the correct support team **and** urgency.
It prints recommendations and scores. It never updates a ticket or contacts a
customer.

## Run the evaluation

[Configure a model server](../AI.md#configure-a-model-server) that supports
Chat Completions with strict JSON Schema responses. From the repository root,
build once and run each set. Each command sends six synthetic tickets to the
configured server. Hosted providers may charge for requests.

```sh
python3 -m astlin build examples/ai/live/triage.ad -o build/triage
./build/triage examples/ai/triage_cases.json 80
./build/triage examples/ai/triage_challenge.json 80
./build/triage examples/ai/triage_validation.json 80
```

Each case has a `text` string and an `expected` object containing `team` and
`urgent`. Supply 1–100 cases. The program validates the complete dataset before
sending anything. Only the ticket text and task instructions go into messages.
Each ticket has a single attempt and a 60-second timeout.

The threshold is an integer percentage from 0 to 100, default 80. The program
compares the exact fraction before rounding the display down. Use its exit
status in CI and keep this live evaluation separate from offline tests.

| Exit | Meaning |
| --- | --- |
| 0 | Exact match rate meets the threshold with no errors |
| 1 | Exact match rate below threshold, or native runtime failure |
| 2 | Invalid evaluation arguments or data, failed request, invalid prediction or evidence check |

## What gets checked

The model extracts an `Incident` with a verbatim excerpt, affected area and
impact. Astlin validates the JSON against `json_schema(Incident)`, checks that
the excerpt occurs in the ticket, and applies an explicit routing policy.

| Area | Team | Urgent impact |
| --- | --- | --- |
| payments | billing | loss |
| identity | account | intrusion |
| software | technical | outage |

All three areas accept routine impact. Unknown combinations and unverified
quotes count as errors. A matching quote alone cannot prove that the model
interpreted it correctly. Review recommendations before taking action.

## Local smoke test

A cached Qwen3 4B model ran locally on an Apple M4 through llama.cpp
build `ac4cdde`. The server used ChatML, reasoning off, reasoning budget 0,
temperature 0, seed 42, a 4096-token context and a 256-token generation limit.
The bundled model template initially exhausted that limit before producing JSON.
Astlin rejected those replies. With ChatML, direct team and urgency prediction
initially missed a ticket containing an instruction to change the result.
Extracting evidence and applying policy in Astlin improved the final run.

| Synthetic set | Final exact matches | Use during development |
| --- | --- | --- |
| Original | 6/6 | Prompt development |
| Challenge | 6/6 | Prompt development |
| Validation | 6/6 | First evaluated after the final prompt was chosen |

These are small examples from one model configuration. No real customer data
was evaluated. The first two sets influenced the solution. Collect independent,
reviewed examples before relying on a quality target. Track urgent misses
separately and test ambiguous reports, different languages and misleading text.
