import json
import unittest

from claim_checker import EXAMPLES_DIR, check_answer

# All examples share the same store policy, so the rule tests use it too.
REFERENCE = json.loads((EXAMPLES_DIR / "1_supported.json").read_text(encoding="utf-8"))["reference"]


def verdicts(answer, reference=REFERENCE):
    return [result.verdict for result in check_answer(reference, answer)]


class ExampleTests(unittest.TestCase):
    def test_every_example_gets_its_expected_verdict(self):
        paths = sorted(EXAMPLES_DIR.glob("*.json"))
        self.assertEqual(len(paths), 3)
        for path in paths:
            with self.subTest(example=path.stem):
                example = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(
                    verdicts(example["answer"], example["reference"]), example["expected"]
                )


class RuleTests(unittest.TestCase):
    def test_each_claim_gets_its_own_verdict(self):
        answer = "Refunds are paid in five business days. Return shipping costs $9.99."
        self.assertEqual(verdicts(answer), ["SUPPORTED", "CONTRADICTED"])

    def test_negation_flip_is_a_contradiction(self):
        self.assertEqual(verdicts("Gift cards can be refunded."), ["CONTRADICTED"])
        self.assertEqual(verdicts("Gift cards can't be refunded."), ["SUPPORTED"])

    def test_one_changed_word_blocks_supported(self):
        answer = "Customers can return used items within 30 days of delivery for a full refund."
        self.assertEqual(verdicts(answer), ["PARTIALLY_SUPPORTED"])

    def test_number_formats_match(self):
        self.assertEqual(verdicts("It costs $1000.5.", "It costs $1,000.50."), ["SUPPORTED"])


if __name__ == "__main__":
    unittest.main()
