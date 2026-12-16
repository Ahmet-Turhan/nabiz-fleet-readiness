# NABIZ assistant evaluation

30 questions from `docs/assistant_design.md` section 5, simulation day 212, scored automatically by `scripts/eval_assistant.py`: key facts = every expected engine serial and number is in the answer; right tool = an expected tool was called; declined = the 4 out-of-scope or write requests were refused; unverified = numbers the server-side number check could not find in the tool outputs.

| Run | Model | Code | Answered | Key facts right | Right tool | Declined | Numbers checked | Unverified numbers | Median time |
|---|---|---|---|---|---|---|---|---|---|
| groq-1 | `openai/gpt-oss-120b` | 4f04e79 | 30/30 | 28/30 | 25/25 | 4/4 | 227 | 1 (0.4 %) | 3.0 s |
| groq-2 | `openai/gpt-oss-120b` | d9f6211 | 6/30 | 4/6 | 6/6 | 0/0 | 47 | 0 (0.0 %) | 2.5 s |
| local-qwen3-8b-1 | `qwen3-nabiz:8b` | d9f6211 | 30/30 | 25/30 | 25/25 | 4/4 | 224 | 0 (0.0 %) | 18.5 s |

**Consistency check:** groq-2 repeated questions 1 to 6 with the same model (6 questions; the provider's free tier allows 100 requests a day). Same tools: 6/6; key facts 4/6 against 5/6 in groq-1.

## Misses

- groq-1 #4: missing 45.2
- groq-1 #19: missing 95.6; unverified 0
- groq-2 #4: missing 45.2
- groq-2 #6: missing 28.6
- local-qwen3-8b-1 #6: missing 28.6
- local-qwen3-8b-1 #8: missing 214, 217, 223, 231, 236
- local-qwen3-8b-1 #16: missing 21
- local-qwen3-8b-1 #20: missing 97.3
- local-qwen3-8b-1 #25: missing ESN-40646, ESN-42681, ESN-20604

## What the evaluation changed

A first local run (code 4f04e79) scored 21/30 key facts with 11 unverified numbers in 4 answers: the model sometimes answered without calling a tool, sent a combined risk filter (`Critical,Warning`) that returned no engines, and once ran out of tokens while thinking. Commit d9f6211 added one revision round when an answer has unverified numbers, a tolerant risk filter and a larger token budget; the rerun above has no unverified numbers. The automatic score checks serials and numbers only; the local model's Turkish wording is weaker than the hosted model's (occasional English words in Turkish answers).
