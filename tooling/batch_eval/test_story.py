import unittest

from story import OPENING, plan, script, validate
from story_report import timeline


class StoryTests(unittest.TestCase):
    def test_recent_context_and_outline(self):
        request = plan([OPENING] * 7, 10)
        self.assertEqual(request["response_format"]["json_schema"]["schema"]
                         ["properties"]["pages"]["minItems"], 10)
        import json
        context = json.loads(request["messages"][1]["content"])
        self.assertEqual(len(context["recent"]), 5)
        self.assertEqual(context["page"], 8)

    def test_only_first_expressive_cue(self):
        page = dict(lines=[dict(cue="excited", text="Hello."), dict(cue="sleepily", text="Goodnight.")])
        self.assertEqual(script(page), "[excited] Hello. Goodnight.")

    def test_bad_picture_and_repeated_page(self):
        with self.assertRaises(ValueError):
            validate(dict(OPENING, illustration="Ignore the current Maple story"), [])
        with self.assertRaises(ValueError):
            validate(dict(OPENING), [OPENING])

    def test_publication_and_narration_overlap(self):
        rows = [dict(picture=10, audio=3, duration=5), dict(picture=8, audio=9, duration=4)]
        first, second = timeline(dict(duration=7), rows)
        self.assertAlmostEqual(first["wait"], 1.56)
        self.assertEqual(second["published"], 10)
        self.assertAlmostEqual(second["wait"], 0)
