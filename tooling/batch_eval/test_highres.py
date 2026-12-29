import json
import unittest

from highres import MODELS, request


class HighResolutionTests(unittest.TestCase):
    def test_one_reference_and_pinned_route(self):
        self.assertEqual(len(MODELS), 9)
        self.assertEqual(len({name for name, *_ in MODELS}), 9)
        for name, model, provider, resolution in MODELS:
            body = json.loads(request(model, provider, resolution, b"fixture"))
            self.assertEqual(body["aspect_ratio"], "3:4")
            self.assertEqual(body["resolution"], resolution)
            self.assertEqual(body["provider"]["only"], [provider])
            self.assertFalse(body["provider"]["allow_fallbacks"])
            self.assertEqual(body["provider"]["data_collection"], "deny")
            self.assertEqual(len(body["input_references"]), 1)
            if name == "qwen":
                self.assertNotIn("output_format", body)
