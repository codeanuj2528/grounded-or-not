"""Check an answer against a reference text and give every claim a verdict.

How it works, in four steps:
  1. Split the answer into claims (one sentence or bullet = one claim).
  2. For each claim, find the reference sentence that shares the most words.
  3. Compare the claim with that sentence: words, numbers, negation.
  4. Turn the comparison into a verdict with fixed rules.

Standard library only: no API, no model, no secrets. Same input, same output.
"""

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

SUPPORTED = "SUPPORTED"
PARTIAL = "PARTIALLY_SUPPORTED"
UNSUPPORTED = "UNSUPPORTED"
CONTRADICTED = "CONTRADICTED"

# Share of the claim's words that must appear in the evidence sentence.
# SUPPORTED has no threshold: it needs every word and number to be there.
CONTRADICTED_AT = 0.75  # a conflict only counts if both talk about the same thing
PARTIAL_AT = 0.4

STOPWORDS = set(
    "a an the and or but if so of in on at to for from by with as into than then "
    "is are was were be been being am do does did has have had will would can could "
    "shall should may might must it its this that these those they them their he she "
    "his her we our you your i my there here which who whom whose what when where "
    "also just very about within s t ca wo".split()
)
NEGATIONS = {"not", "no", "never", "without", "neither", "nor", "none"}
PRONOUNS = {"it", "its", "they", "their", "he", "his", "she", "her", "this", "these"}
ABBREVIATIONS = {"dr", "mr", "mrs", "ms", "prof", "vs", "etc", "e.g", "i.e", "no", "st"}
NUMBER_WORDS = {
    word: str(value)
    for value, word in enumerate(
        "two three four five six seven eight nine ten eleven twelve".split(), start=2
    )
}

EXAMPLES_DIR = Path(__file__).parent / "examples"


@dataclass
class Result:
    claim: str
    verdict: str
    score: float  # 0 to 1: share of the claim's words found in the evidence
    evidence: str  # closest reference sentence ("" if there is none)
    reason: str


@dataclass
class Facts:
    """The parts of a sentence that we compare."""

    words: set
    numbers: set
    negated: bool


# ---------- text helpers ----------


def split_sentences(text):
    """Split on blank lines, bullets, and . ! ? (but not after 'Dr.' or 'U.S.')."""
    blocks = re.split(r"\n\s*\n|\n?^\s*(?:[-*•]|\d+[.)])\s+", text, flags=re.MULTILINE)
    sentences = []
    for block in blocks:
        current = ""
        for piece in re.split(r"(?<=[.!?])\s+", " ".join(block.split())):
            current = f"{current} {piece}".strip()
            last_word = current.split()[-1].rstrip(".").lower() if current else ""
            is_abbreviation = current.endswith(".") and (
                last_word in ABBREVIATIONS or re.search(r"\b[A-Z]\.$", current)
            )
            if not is_abbreviation:
                sentences.append(current)
                current = ""
        sentences.append(current)
    return [s for s in sentences if re.search(r"\w", s)]


def tokenize(text):
    """Lowercase tokens; numbers and spellings are normalised first."""
    text = text.lower().replace("’", "'").replace("cannot", "can not")
    text = text.replace("n't", " not").replace("%", " percent")
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)  # 1,000 -> 1000
    tokens = re.findall(r"\d+(?:\.\d+)?|[^\W\d_]+", text)
    return [NUMBER_WORDS.get(token, token) for token in tokens]


def normalise_number(text):
    """'49.90' -> '49.9', '5.0' -> '5', '007' -> '7'."""
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.lstrip("0") or "0"


def stem(word):
    """Very light stemming, so 'refunds', 'refunded' and 'refund' all match."""
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and not word.endswith("ss") and len(word) - len(suffix) >= 3:
            word = word[: -len(suffix)]
            if suffix in ("ing", "ed") and word[-1] == word[-2] and word[-1] not in "lsz":
                word = word[:-1]  # shipp(ed) -> ship
            break
    return word[:-1] if word.endswith("e") and len(word) > 3 else word


def extract_facts(sentence):
    tokens = tokenize(sentence)
    return Facts(
        words={
            stem(t)
            for t in tokens
            if not t[0].isdigit() and t not in STOPWORDS and t not in NEGATIONS
        },
        numbers={normalise_number(t) for t in tokens if t[0].isdigit()},
        negated=any(t in NEGATIONS for t in tokens),
    )


def read_reference(reference):
    """Return (sentence, facts) pairs.

    A sentence starting with a pronoun ('It is 330 metres tall') also gets the words
    of the sentence before it, so that we know what 'it' is.
    """
    pairs = []
    for sentence in split_sentences(reference):
        facts = extract_facts(sentence)
        if pairs and tokenize(sentence)[0] in PRONOUNS:
            facts.words |= pairs[-1][1].words
        pairs.append((sentence, facts))
    return pairs


def describe_missing(claim, missing_words, missing_numbers):
    """The missing details as the claim spells them, in the claim's order."""
    missing = []
    for token in tokenize(claim):
        is_number = token[0].isdigit()
        key = normalise_number(token) if is_number else stem(token)
        if key in (missing_numbers if is_number else missing_words) and token not in missing:
            missing.append(token)
    return ", ".join(missing)


# ---------- the check ----------


def coverage(claim, evidence):
    """Share of the claim's words and numbers that the evidence also has."""
    total = len(claim.words) + len(claim.numbers)
    found = len(claim.words & evidence.words) + len(claim.numbers & evidence.numbers)
    return found / total if total else 0.0


def check_claim(claim, reference_pairs):
    facts = extract_facts(claim)
    if not (facts.words or facts.numbers) or not reference_pairs:
        return Result(claim, UNSUPPORTED, 0.0, "", "nothing to compare")

    evidence, found = max(reference_pairs, key=lambda pair: coverage(facts, pair[1]))
    score = round(coverage(facts, found), 2)
    if score == 0:
        return Result(claim, UNSUPPORTED, 0.0, "", "shares no words with the reference")

    missing_words = facts.words - found.words
    missing_numbers = facts.numbers - found.numbers
    missing = describe_missing(claim, missing_words, missing_numbers)
    word_score = len(facts.words & found.words) / len(facts.words) if facts.words else 0.0

    def result(verdict, reason):
        return Result(claim, verdict, score, evidence, reason)

    # Same subject, but a detail clashes.
    if word_score >= CONTRADICTED_AT:
        other_numbers = found.numbers - facts.numbers
        if missing_numbers and other_numbers:
            return result(
                CONTRADICTED,
                f"claim says {', '.join(sorted(missing_numbers))}, "
                f"reference says {', '.join(sorted(other_numbers))}",
            )
        if facts.negated != found.negated:
            return result(CONTRADICTED, "one says it is so, the other says it is not")

    # One extra word can change the meaning ('used' for 'unused'), so SUPPORTED is strict.
    if not missing:
        return result(SUPPORTED, "all details found")
    if score >= PARTIAL_AT:
        return result(PARTIAL, f"not in evidence: {missing}")
    return result(UNSUPPORTED, f"not in evidence: {missing}")


def check_answer(reference, answer):
    """Main function: one Result for every claim in the answer."""
    reference_pairs = read_reference(reference)
    return [check_claim(claim, reference_pairs) for claim in split_sentences(answer)]


# ---------- command line ----------


def print_results(results):
    for number, item in enumerate(results, start=1):
        print(f"{number}. [{item.verdict}] {item.claim}")
        print(f"   score:    {item.score:.2f}")
        print(f"   evidence: {item.evidence or '-'}")
        print(f"   reason:   {item.reason}")


def run_examples():
    """Run every file in examples/. Return False if a verdict is not the expected one."""
    all_ok = True
    for path in sorted(EXAMPLES_DIR.glob("*.json")):
        example = json.loads(path.read_text(encoding="utf-8"))
        results = check_answer(example["reference"], example["answer"])
        ok = [r.verdict for r in results] == example["expected"]
        all_ok = all_ok and ok
        print(f"=== {path.stem}: {'as expected' if ok else 'MISMATCH'} ===")
        print_results(results)
        print()
    return all_ok


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Give every claim in an answer a verdict, based on a reference text. "
        "With no arguments, runs the bundled examples."
    )
    reference = parser.add_mutually_exclusive_group()
    reference.add_argument("--reference", help="reference text")
    reference.add_argument("--reference-file", type=Path, help="file with the reference text")
    answer = parser.add_mutually_exclusive_group()
    answer.add_argument("--answer", help="answer to check")
    answer.add_argument("--answer-file", type=Path, help="file with the answer")
    parser.add_argument("--json", action="store_true", help="print the results as JSON")
    args = parser.parse_args(argv)

    try:
        reference_text = (
            args.reference_file.read_text(encoding="utf-8") if args.reference_file else args.reference
        )
        answer_text = args.answer_file.read_text(encoding="utf-8") if args.answer_file else args.answer
    except (OSError, UnicodeDecodeError) as error:
        parser.error(f"cannot read file: {error}")

    if reference_text is None and answer_text is None:
        if args.json:
            parser.error("--json needs a reference and an answer")
        return 0 if run_examples() else 1
    if not (reference_text or "").strip() or not (answer_text or "").strip():
        parser.error("give both a reference and an answer, and neither may be empty")

    results = check_answer(reference_text, answer_text)
    if args.json:
        print(json.dumps([asdict(r) for r in results], indent=2, ensure_ascii=False))
    else:
        print_results(results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
