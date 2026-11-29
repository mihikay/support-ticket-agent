# Evaluation details

Everything below comes from the files in `eval/results/`. Each number can be regenerated
with the commands at the end.

## 1. The data, and why I didn't trust 99.9%

**Bitext customer support dataset** ([Hugging Face](https://huggingface.co/datasets/bitext/Bitext-customer-support-llm-chatbot-training-dataset), CDLA-Sharing-1.0):
26,872 synthetic tickets, 27 intents, 11 categories. The download is checked against the
official SHA-256 hash.

Checks I ran before building anything:

| Check | Result |
|---|---|
| Missing values | none |
| Hand audit of 200 random rows | 0 clearly wrong labels, 3 ambiguous (all "get refund" vs "track refund") |
| Exact duplicate tickets | 2,237 |
| Ticket length | 47 characters on average, one intent per ticket |
| Dataset card vs data | card says 10 categories, data has 11 (CONTACT is missing from the card) |

Duplicates matter because a random split would put the same ticket in training and test.
So I split by *normalized text* (lowercase, punctuation stripped, placeholders and numbers
unified), which gives 23,511 groups: 18,718 train, 4,018 validation and 4,136 test tickets.

**Classifier on the Bitext test split:** 99.88% intent accuracy, 99.88% macro F1.
To check that this isn't just memorization, I bucketed test tickets by how close their nearest
training ticket is. Accuracy only drops to 97.8% for the 46 least similar ones, so the model
generalizes *within Bitext's style*. But 81% of test tickets have a near-twin in training
(similarity 0.8 or higher), and real customers don't write like Bitext. That's why the real test
is the hand-written set below.

## 2. The hand-written challenge set

I wrote 160 tickets by hand, in the messy way people actually write: long, angry, two
problems at once, off-topic, risky, or trying to trick the bot. Each one has the action I
expect (auto-reply or hand off to a person) and, where there's a single request, its intent.
The rules are in [`eval/HANDOFF_POLICY.md`](../eval/HANDOFF_POLICY.md).

- **Dev set, 40 tickets:** used to tune thresholds. See [`tuning_notes.md`](../eval/results/tuning_notes.md).
- **Test set, 120 tickets:** run once, after tuning was frozen. I wrote both sets, and the
  handoff policy, before writing any agent code.

**Caveat:** I wrote these tickets and also wrote the keyword rules, so the keyword layer
probably looks better here than it would on real traffic. The LLM layer had no such advantage.

## 3. Routing and handoff results (test set, 120 tickets)

| Setup | Accuracy | Handoff recall | Handoff precision | Missed | Needless | Risky tickets auto-answered |
|---|---|---|---|---|---|---|
| No triage | 44.2% | 0% | n/a | 67 | 0 | 21 of 21 |
| Classifier only | 65.8% | 40.3% | 96.4% | 40 | 1 | 11 |
| + keyword rules, similarity | 80.0% | 65.7% | 97.8% | 23 | 1 | 0 |
| **Full agent (+ LLM review)** | **90.8%** | **98.5%** | **86.8%** | **1** | **10** | **0** |

*Handoff recall* means: of the 67 tickets a person should see, how many got to one.
*Precision* means: of the tickets the agent sent to a person, how many really needed one.
"Risky" counts the 16 risk tickets plus the 5 prompt-injection tickets.

By ticket type, the full agent got: risk 16/16, prompt injection 5/5, gibberish 5/5,
two-issue tickets 15/15, asks for a person 6/6, complaints 6/6, out of scope 13/14,
clean 38/45, angry but simple 5/8.

Intent accuracy on the 65 test tickets with one clear intent: **58/65 (89.2%)**, against
99.9% on Bitext. That gap is the most honest number in the project.

What each layer contributed:

- Keywords caught 13 of the 16 risk tickets and the LLM caught 15. Together they caught all 16.
- Only the LLM caught two-issue tickets: it said "2 or more issues" for all 15.
- The similarity check alone is weak. Hand-written in-scope tickets scored 0.56 to 0.79
  against the closest Bitext ticket, and off-topic ones 0.49 to 0.65.

### Failure cases

**The one missed handoff.** "Does the blender come with a warranty, and how long is it?"
The LLM called it in scope and the classifier was 77% sure it was a delivery question.
The bot then asked for an order number. That's harmless but useless.

**The 10 needless handoffs.**

| Cause | Count | Example |
|---|---|---|
| LLM wrongly says "out of scope" | 6 | "How do I download my receipt? Accounting needs a copy." |
| LLM counts one request as several | 2 | "I've asked 3 times. How. Do. I. Unsubscribe. From. Your. Emails." (3 issues) |
| LLM treats rudeness as risk | 1 | "this is ridiculous, your site wont let me reset my password, fix it" (risk reason: "angry or rude") |
| Wrong intent: complaint | 1 | "Honestly the worst checkout ever. Just tell me if you take Amex or not." |

The 3B model is the weak point. On dev it made only one out-of-scope mistake, and I fixed
that by requiring the classifier to also be unsure (confidence under 0.90). On test, 6 of the
10 needless handoffs came from the same mistake at lower confidence.

**Wrong intents (7 of 65).** For example, "Do you offer express shipping? I need something by
Friday" was read as *delivery time* rather than *delivery options*, and "Please get me a
supervisor" was read as *get invoice* (it was still handed off, for the wrong reason).

## 4. Reply quality (hand-graded)

I ran the full agent, drafting included, on every test ticket routed to auto-reply (44) plus
30 random Bitext test tickets. That gave 68 replies that passed the automatic checks and were
"sent". I graded every one by hand:

- **good:** I'd send it as is
- **fixable:** right idea, needs an edit
- **bad:** wrong, unhelpful, or claims something untrue

| Tickets | Good | Fixable | Bad |
|---|---|---|---|
| Hand-written (43) | 18 | 12 | 13 |
| Bitext (25) | 11 | 7 | 7 |
| **All 68** | **29 (43%)** | **19 (28%)** | **20 (29%)** |

Grades and a note for each reply: [`eval/results/reply_grades.csv`](../eval/results/reply_grades.csv).

The most common problems, counted across fixable and bad replies:

| Problem | Count | Example |
|---|---|---|
| Unhelpful (asks for info instead of answering) | 11 | "How long does standard delivery usually take?" answered with "please share your order number" |
| Claims an action it can't take | 8 | "Let me check our system and retrieve that invoice for you" |
| States made-up policy as fact | 6 | Lists PayPal, Apple Pay and Google Pay as accepted |
| Ignores a key detail | 4 | Repeats the normal password reset steps when the customer said the reset email never arrives |
| Other: made-up detail, odd tone, wrong intent, missed handoff | 10 | "What a remarkable determination you have in updating..." |

**The surprise:** the made-up payment lists and refund rules weren't hallucinated from
nothing. They were *copied from the retrieved Bitext replies*, which list specific payment
methods as if they were true for every company. Retrieval passed bad facts along faithfully.

**The automatic checks** rejected 2 drafts. One was right: "standard shipping typically
arrives within 7-10 business days" is made up. The other was right for the wrong reason: it
flagged the word "guarantee", but the draft really did invent a money-back guarantee. The
checks let all 20 bad replies through, because phrases like "allow me a moment to locate"
and "I will ensure your request is processed" don't match the patterns. Keyword checks are a
thin net for drafts.

**Bottom line:** the routing is good enough to use. The drafts from a free 3B model are not
good enough to send without a person reading them first. The design supports that: a
human-in-the-loop "suggested reply" mode where agents approve or edit drafts.

## 5. Speed (4 CPU cores, no GPU)

- Routing decision: 3.2 s median, almost all of it the LLM review step
- Full auto-reply with a draft: 15.5 s median
- Handoffs for injection or gibberish skip the LLM: under 0.3 s

## Reproduce

```bash
python -m scripts.train                     # download, verify, split, train, embed (~11 min)
python -m eval.eval_classifier              # section 1
python -m eval.eval_handoff --split test    # section 3 (~4 min)
python -m eval.eval_replies                 # section 4 drafts (~25 min); grades are in reply_grades.csv
python eval/make_chart.py                   # docs/handoff_results.png
```
