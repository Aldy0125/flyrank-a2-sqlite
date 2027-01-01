import json
import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

import ai_service


VALID = json.dumps({
    "category": "billing",
    "urgency": "normal",
    "confidence": 0.8,
    "reason": "The message concerns a payment.",
})


def completion(content):
    return SimpleNamespace(choices=[
        SimpleNamespace(message=SimpleNamespace(content=content)),
    ])


class ModelRepairTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict("os.environ", {
            "LLM_API_KEY": "local-test-key", "LLM_MODEL": "local-test-model",
        })
        env.start()
        self.addCleanup(env.stop)
        sdk = patch.object(ai_service, "OpenAI")
        self.client = sdk.start().return_value
        self.addCleanup(sdk.stop)
        self.create = self.client.chat.completions.create

    def run_responses(self, responses):
        requests = []
        responses = iter(responses)

        def create(**kwargs):
            requests.append(deepcopy(kwargs["messages"]))
            return next(responses)

        self.create.side_effect = create
        result = ai_service.call_model("Classify support messages.", "Payment question")
        return json.loads(result), requests

    def test_empty_output_gets_one_repair(self):
        for invalid in (completion(None), completion(""), completion("  "),
                        completion([]), SimpleNamespace(choices=[])):
            with self.subTest(invalid=invalid):
                self.create.reset_mock()
                result, requests = self.run_responses([invalid, completion(VALID)])
                self.assertEqual(result["category"], "billing")
                self.assertEqual(self.create.call_count, 2)
                self.assertEqual(requests[1][:2], requests[0])
                self.assertEqual(len(requests[1]), 3)
                self.assertEqual(requests[1][-1]["role"], "user")
                self.assertIn("corrected JSON", requests[1][-1]["content"])

    def test_invalid_nonempty_output_is_retained_for_repair(self):
        result, requests = self.run_responses([completion("{bad"), completion(VALID)])
        self.assertEqual(result["category"], "billing")
        self.assertEqual(requests[1][2], {"role": "assistant", "content": "{bad"})
        self.assertEqual(self.create.call_count, 2)

    def test_valid_output_does_not_retry(self):
        result, requests = self.run_responses([completion(VALID)])
        self.assertEqual(result["category"], "billing")
        self.assertEqual(len(requests), 1)

    def test_second_empty_output_exhausts_repair_budget(self):
        self.create.side_effect = [completion(None), SimpleNamespace(choices=[])]
        with self.assertRaisesRegex(RuntimeError, "invalid after one repair"):
            ai_service.call_model("Classify support messages.", "Payment question")
        self.assertEqual(self.create.call_count, 2)
