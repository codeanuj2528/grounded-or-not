# Grounded or not

Give it a reference document and an AI answer. It returns a verdict for every claim in the answer.

Python 3.9+, standard library only. No install, no API key.

**Live demo:** https://codeanuj2528.github.io/grounded-or-not/ (`index.html` runs the same
`claim_checker.py` in your browser with Pyodide; your text is not sent to a server)

## Run it

```bash
git clone https://github.com/codeanuj2528/grounded-or-not.git
cd grounded-or-not
python3 claim_checker.py
```

That runs the three examples. To check your own text:

```bash
python3 claim_checker.py \
  --reference "Gift cards cannot be refunded." \
  --answer "Gift cards can be refunded."
```

Use `--reference-file` and `--answer-file` for files, and `--json` for JSON output.
From Python: `check_answer(reference, answer)` returns a list of `Result` objects.

Run the tests:

```bash
python3 -m unittest -v
```

## Verdicts

| Verdict | Rule |
|---|---|
| `SUPPORTED` | Every word and number in the claim is in one reference sentence |
| `CONTRADICTED` | At least 75% of the words match, but a number differs or only one side is negated |
| `PARTIALLY_SUPPORTED` | At least 40% of the claim matches; the output lists what is missing |
| `UNSUPPORTED` | Less than that |

## How it works

1. Split the answer into claims. One sentence or bullet is one claim.
2. For each claim, find the reference sentence that shares the most words. Common words like
   "the" are ignored, and "refund" matches "refunds" and "refunded".
3. Compare the claim's words, numbers and negation with that sentence.
4. Apply the rules above. The output shows the evidence sentence and the reason, so a person can
   check the verdict.

## The examples

All three use the same store policy (`examples/*.json`):

| Example | Answer | Verdict |
|---|---|---|
| Supported | "You can return unused items within 30 days of delivery for a full refund." | `SUPPORTED` |
| Unsupported | "We also offer a lifetime warranty on every product." | `UNSUPPORTED` |
| In between | "Support is available by email and live chat around the clock." | `PARTIALLY_SUPPORTED`: email is in the policy, live chat and 24-hour support are not |

## What changed after testing

- `SUPPORTED` first needed only 80% of the words. "Customers can return **used** items..." passed,
  though the policy says "unused". Now every word has to match, and a test covers this case.
- There was an `OFF_TOPIC` verdict for claims that share no words with the reference. It also hit
  "You will get your money back in a week", which is on topic but worded differently. Word matching
  cannot tell those apart, so I removed it.

## Where it gets it wrong

- **Word order:** "Globex bought Acme" is `SUPPORTED` by "Acme bought Globex".
- **Dropped conditions:** "Return shipping costs $4.99" is `SUPPORTED`, though the policy adds
  "unless the item arrived damaged".
- **Mixed-up numbers:** "Refunds take 9 days" is `SUPPORTED` by "Refunds take 5 days and exchanges
  take 9 days".
- **Paraphrases:** "You will get your money back" does not match "refund", so it is `UNSUPPORTED`.
- **Facts from two sentences:** a claim that combines two reference sentences is at best
  `PARTIALLY_SUPPORTED`.
- English only. It does not flag required facts that the answer left out.

The first three matter most, because a wrong claim passes as `SUPPORTED`.

## One thing I would change

I would replace the word comparison in `check_claim` with a small local entailment (NLI) model, and
keep the number check as a separate rule. A model like that compares meaning, so it should help with
word order, conditions and paraphrases. The cost is a large download and verdicts that are harder to
explain. Before switching, I would label about 50 real answers and measure both versions on them.
