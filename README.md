# Support Ticket Agent

A great support bot knows when a customer needs a real person, and makes sure they get one.
This agent reads incoming customer tickets, drafts replies to the routine ones, and gently passes
anything risky, confusing or emotional to a person, with a note explaining why. It runs on a laptop with free local models,
so there's no API bill.

On 120 realistic test tickets, it routed **66 of the 67** that needed a human to one. That
includes **every one of the 21** legal threats, fraud reports, safety problems and
attempts to trick the bot ("ignore your instructions..."). It answered **43 of the 53** simple ones itself.

## Why this exists

A lot of support tickets ask the same handful of questions: where's my order, how do I reset my
password, can I get my invoice. Those take up a lot of a support team's time. A bot can help
with them, but only if it also recognizes the tickets it *shouldn't* answer. Someone reporting a
stolen card or a product that hurt their child deserves a person, not an automated reply.

That's the part I found most interesting: triage. The agent answers what it safely can, and
hands everything else to a person with a priority and the reason it stepped back, so the
customer never has to explain their problem twice.

**The money, as an estimate.** Gartner's 2019 survey put a live-channel contact (phone, chat,
email) at about **$8.01**, against about **$0.10** for self-service
([source](https://www.gartner.com/en/newsroom/press-releases/2019-09-25-gartner-says-only-9--of-customers-report-solving-thei)).
Picture a team with 10,000 tickets a month, half of them simple. In my tests the agent wrote a
send-as-is reply for 34% of simple tickets (18 of 53). That works out to
10,000 × 50% × 34% × ($8.01 − $0.10) ≈ **$13,400 a month**. Every input is an assumption you
should swap for your own numbers. No real company has run this.

## The results

![Missed and needless handoffs for each layer of the agent](docs/handoff_results.png)

The chart shows why I built this in layers. A plain intent classifier lets 11
of the 21 risky tickets through. Keyword rules close that gap but still miss 23 tickets that
needed a person, mostly ones that ask for two things at once. Adding a small LLM as a reviewer
brings misses down to 1. The trade-off is 10 tickets sent to a person that the bot could have
handled. When it's unsure, I'd much rather it ask a person for help than guess.

| What I measured | Result |
|---|---|
| Tickets needing a person that reached one | 66 / 67 (98.5%) |
| Risky tickets auto-answered | 0 / 21 (no triage: 21 / 21) |
| Simple tickets auto-answered | 43 / 53 (81%) |
| Intent accuracy: dataset's own test split / realistic tickets | 99.9% / 89% (58 of 65) |
| Drafted replies I'd send without edits | 29 / 68 (43%) |

Two rows deserve a closer look.

**99.9% versus 89%.** The dataset is synthetic and tidy: short messages, one request each.
Real messages are longer, have typos, are sometimes written in frustration, and often ask for two
things at once. The 99.9%
measures how well the model learned the dataset's style, not how it'll handle your customers.
So I wrote my own test set before writing any agent code. That way the test was fixed before
the agent existed, and I couldn't tune one to fit the other.

**43% of drafts are ready to send.** I graded all 68 sent replies by hand: 29 good, 19
fixable, 20 wrong or unhelpful. The most interesting failure: when a customer asked if we take Apple Pay,
the bot listed five payment methods. It didn't make them up from nothing. It copied
them from the past replies I gave it as examples, which state them as fact. Retrieval passed bad
facts along faithfully. So this belongs in **suggested-reply mode**, where an agent approves or
edits each draft. The routing works well. The free 3B model's writing still needs a person's review.

Every failure case, grade and threshold decision is in [docs/EVALUATION.md](docs/EVALUATION.md).

## How it works

Think of a front-desk worker who sorts the mail before answering any of it. Each ticket passes
through five steps, built as a [LangGraph](https://github.com/langchain-ai/langgraph) state
machine (a flowchart in code, where each box is a function and the arrows can branch).

1. **Screen.** Quick keyword checks for red flags ("lawyer", "chargeback", "injured",
   "ignore your instructions") and for tickets with no actual request ("hi", "?????").
   Prompt-injection attempts are handed off here and never reach the LLM at all.
2. **Look up similar tickets.** The ticket becomes an *embedding*, a list of numbers that
   captures meaning, so "where's my parcel" lands next to "track my order". The agent pulls the
   50 closest of 16,459 past tickets. This is *RAG* (retrieval-augmented generation): look it
   up first, then write.
3. **Guess the intent.** Two votes blended 50/50: a fast text classifier, and the intents of the
   10 most similar past tickets. On the practice set the blend got 19 of 21 right, against 17
   for the classifier alone.
4. **Get a second opinion.** A local LLM answers three questions: is this something we handle,
   how many separate requests are in it, and is there legal, fraud or safety risk? It found all
   15 two-request tickets, which nothing else could. Its weak spot was calling ordinary
   questions like "How do I download my receipt?" out of scope, which caused 6 of the 10
   needless handoffs.
5. **Decide, draft, double-check.** Any red flag means handoff. Otherwise the LLM drafts a reply
   using similar past replies as a guide. A last check rejects drafts that claim to have done
   something ("I've refunded you") or invent numbers, links or phone numbers. Two failed drafts
   means a person takes over.

That last check is the part I'm most excited to improve. It caught 2 bad drafts and let 20 through,
because "allow me a moment to locate your invoice" is a false promise that doesn't match any
keyword pattern.

## Built with

- **Ollama** running **qwen2.5 3B** (writing) and **nomic-embed-text** (embeddings). Free,
  private, CPU-only. A paid API would write better drafts, but support teams pay per ticket,
  and I wanted to know how far free gets you. Far enough to route, not far enough to write
  unsupervised.
- **scikit-learn** for the intent classifier (TF-IDF features plus logistic regression). It
  trains in 5 seconds and gives a confidence score I can set a threshold on.
- **LangGraph**, because the flow branches (stop early, retry, hand off) and a graph makes each
  branch explicit and testable.
- **FastAPI**, **Prometheus** (handoff rate, reasons, confidence, per-step latency) and
  **Docker Compose** to run it all together.

## Quickstart

Needs Python 3.11+ and [Ollama](https://ollama.com).

```bash
pip install -r requirements.txt
ollama pull qwen2.5:3b && ollama pull nomic-embed-text
python -m scripts.train              # downloads + verifies the data, trains, builds the index (~11 min on CPU)
uvicorn triage.api:app --port 8000
```

```bash
curl -X POST localhost:8000/triage -H "content-type: application/json" \
  -d '{"ticket": "There is a charge on my card I never made"}'
# handed off: reasons ["risk:fraud", "risk:llm"], priority "urgent"
```

Docker: train once, then `docker compose up` (model pull steps are at the top of
`docker-compose.yml`). Tests: `pytest`.

## Data

The [Bitext customer support dataset](https://huggingface.co/datasets/bitext/Bitext-customer-support-llm-chatbot-training-dataset):
26,872 synthetic tickets, 27 intents, CDLA-Sharing-1.0 license. It's downloaded by script and
checked against its official hash, not stored here. I hand-checked 200 random rows (0 wrong
labels, 3 ambiguous) and split train and test by ticket text, so the 2,237 duplicate tickets
couldn't leak answers into the test. I also noticed the dataset card lists 10 categories while
the data has 11. Plus 160 test tickets I wrote myself: 40 for tuning, 120 for the final score.

## Limitations

- I wrote the 160 test tickets and labeled them myself. I also wrote the keyword rules, so that
  layer probably looks better here than it would on real traffic.
- Only 43% of drafts were ready to send. Keep a human approving them.
- The example replies state payment methods and refund rules as fact, and the model copies
  them. A real deployment needs the company's actual policies in the knowledge base.
- English only, and about 15 seconds per drafted reply on a 4-core CPU with no GPU.

Next time, I'd check each draft's claims against the company's real policy documents with a
second model instead of keyword patterns. I'd also test on a few hundred real, anonymized
tickets labeled by actual support agents.

## Files

- `triage/graph.py`: the agent and its handoff rules
- `triage/screen.py`, `triage/checks.py`: keyword screens and draft checks
- `triage/classifier.py`, `triage/retriever.py`: intent model and similar-ticket search
- `triage/api.py`: FastAPI service and Prometheus metrics
- `eval/`: handoff policy, the 160 challenge tickets, evaluation scripts and results
- `docs/EVALUATION.md`: the full evaluation write-up

---

Built by Mihika Yadav · [LinkedIn](https://www.linkedin.com/in/mihikayadav/)
