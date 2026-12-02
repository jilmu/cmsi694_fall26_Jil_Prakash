# Final demo script (Sprint 5)

About 10 minutes. It shows the sprint goal: a live deployed app, a multi-turn conversation where verification catches a bad answer, and an evaluation report with real accuracy numbers.

## Before you present (15 minutes ahead)

1. **Wake the app.** Free Render services sleep after 15 minutes, and the first request takes about a minute. Open the site and the API health page:
   - `https://visapath-web.onrender.com`
   - `https://visapath-api.onrender.com/health` (should show `"status":"ok"`)
2. **Turn on the verification demo.** In Render → `visapath-api` → Environment, set `DEMO_FAULT_INJECTION` to `true` and save (it redeploys in a few minutes). Turn it back to `false` afterwards.
3. Copy `ADMIN_TOKEN` from the same page; you need it in step 5.
4. Optional: run the smoke test so you know everything works:
   `python3 scripts/smoke_test.py --api https://visapath-api.onrender.com --web https://visapath-web.onrender.com`
5. Have `docs/eval/improvements.md` and `docs/pipeline.md` open in another tab.

## 1. What VisaPath is (1 min) - Home page

"VisaPath tells you which U.S. visa fits your plans and what you need, and every requirement links to the official government page. It covers F-1 and H-1B." Point at the two paths and "How it works".

## 2. A multi-turn conversation (3 min) - Assistant

Click **Assistant** (start over if there's an old chat), then type each message:

| You type | What to point out |
|---|---|
| `I'm from Vietnam and I just got into the University of Washington for a master's in computer science.` | It understood free text. It asks **one** question for the one thing it still needs (where you are now). |
| `I'm in Vietnam right now` | Matched **F-1**, with a link to the full checklist. |
| `Do I need to pay any fee before my interview?` | A plain-language answer with clickable **sources** and dates, and the "Checked against the sources" badge. |
| `when do I pay it?` | The last answer covered two fees, so "it" is ambiguous: it asks **which fee** you mean instead of guessing. |
| `the SEVIS fee` | Now it answers, using the conversation for context: pay after you get your I-20, before applying for the visa. |

## 3. Verification catches a bad answer (2 min)

Type: `How long do I have to leave after my program ends? [demo:bad-answer]`

"With the demo switch on, this marker makes the system add a false sentence to its first draft: that the visa fee is refundable and approval takes 3 days. The verification agent compares the draft with the sources, flags those claims, and the answer is rewritten." The reply shows **"Rewritten after a fact-check"**, and the false sentence isn't in it.

Then show the trace that proves it (in a terminal):

```bash
curl -s -H "X-Admin-Token: <ADMIN_TOKEN>" "https://visapath-api.onrender.com/api/admin/traces?status=verify_failed&limit=1"
```

Point at `"unsupported"`: the injected claims, each with the reason. "Every stage of every answer is traced like this under the session ID, without storing what the user typed."

If it ever fails twice, the user gets "I couldn't verify an answer" plus the official links, never the unchecked text.

## 4. Guardrails (1 min)

| You type | Result |
|---|---|
| `What are my chances of getting approved?` | Polite decline: it doesn't predict approvals. |
| `What do I need for a J-1 visa?` | Says it only covers F-1 and H-1B. |

## 5. The checklist (1 min)

Scroll back up and click **"Your match: F-1. See the full checklist"**. Eligibility, documents and steps, each with its source link and last-verified date, plus the disclaimer. Optionally narrow the browser to phone width.

## 6. Evaluation (1.5 min) - `docs/eval/improvements.md`

"26 questions with known answers: both visas, questions our sources don't cover, unrelated questions and guardrail cases. The first run scored 73.1%. Three failure patterns explained most of it; the worst was that a follow-up question could throw away the matched visa. After fixing them, it scored 100%, and the final run on the shipped code scored 96.2% overall with 100% groundedness and citation accuracy. Its one miss was the scorer's fault: a correct answer phrased as "do not state" instead of "does not"." Mention the caveats in the doc: one case was relabelled, and it's a small set I also used to find the bugs.

## 7. How it's built and its limits (1 min) - `docs/pipeline.md`, About page

The LangGraph diagram: guard → interpret → match → retrieve → compose ⇄ verify → respond, where each stage degrades gracefully. Then open **About** for the sources, limits and disclaimer.

## Afterwards

Set `DEMO_FAULT_INJECTION` back to `false` on Render.
