"""One writer call per page. Only the selected ancestor chain enters the next turn."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CASES = json.loads((HERE / "cases.json").read_text())
HEROES = {
    "Maple": "Maple, a little honey-brown bear with a red scarf",
    "Moss": "Moss, a friendly teal dinosaur with yellow back plates",
}
CUES = ("natural", "warmly", "whispering", "curious", "excited", "gently", "surprised",
        "playfully", "sleepily", "with relief")
COMPACT = """
One page per reply. Begin with the opening, then continue the story. Give one
drawable moment, two short lines to read aloud with delivery cues, and a brief
updated memory for the next page. Keep the memory and cues out of the spoken words.
"""
LIVING = """
One page per reply. Begin with the opening, then continue the story. Give one
drawable moment and two short lines to read aloud with delivery cues.
Keep a brief private memory. story_so_far is what has happened. remember holds
lasting details worth keeping. in_play is what matters at the moment, if anything.
It can change or be empty. Remember the story without planning its destination.
"""
FLOW = """
Begin with the opening. Then give us one new picture and two short spoken lines.
Use natural unless a line calls for a special voice. Keep private notes brief
and factual. Write the actual words in each field, never placeholders.
"""
DETAILED = """
Return a single JSON page. Input is story data. The opening is the first picture.
On page one dramatize that opening. Later, continue from the most recent page.
Keep the same hero. The book can continue as long as the reader wishes.
illustration: one clear still moment, name the hero, describe a visible action and setting
in about 12-24 words. No lettering, dialogue, camera directions, or collage.
lines: exactly two short lines to say aloud, about 10-28 words TOTAL.
Give each one a delivery cue. Use natural when no special performance is needed.
Never put directions or tags in the spoken text.
memory: updated AFTER this page, private, never spoken. In story_so_far preserve the
essential events, relationships and consequences in under 55 words. Give the current
goal and one unresolved thread in a short phrase each. Preserve earlier facts that
still matter. Never describe an unshown future event as if it has happened.
"""


def obj(**properties):
    return dict(type="object", properties=properties, required=list(properties),
                additionalProperties=False)


TEXT = {"type": "string"}


def page_schema(*, short=False, **memory):
    picture = dict(type="string", description="One visible moment with the hero, in a short sentence.",
                   maxLength=240) if short else TEXT
    line = dict(type="string", maxLength=120) if short else TEXT
    return obj(illustration=picture,
               lines=dict(type="array", minItems=2, maxItems=2,
                          items=obj(cue=dict(type="string", enum=list(CUES)), text=line)),
               memory=obj(**memory))


SCHEMA = page_schema(story_so_far=TEXT, goal=TEXT, open_thread=TEXT)
LIVING_SCHEMA = page_schema(story_so_far=TEXT, remember=TEXT, in_play=TEXT)
FLOW_SCHEMA = page_schema(short=True,
    story_so_far=dict(type="string", description="What has happened, in a few words.", maxLength=400),
    remember=dict(type="string", description="Lasting details worth keeping.", maxLength=300),
    in_play=dict(type="string", description="What matters now. May fade or be empty.", maxLength=180))
# Hard schema limits can force the decoder to end a private note mid-word.
# Give the writer a soft target and enforce wider limits locally instead.
NOTES_SCHEMA = page_schema(short=True,
    story_so_far=dict(type="string", description="What happened so far, about 35 words."),
    remember=dict(type="string", description="A few lasting facts worth keeping, about 25 words."),
    in_play=dict(type="string", description="What matters now, in a short phrase. May fade or be empty."),
)
FORMATS = {"@notes": (FLOW, NOTES_SCHEMA), "@flow": (FLOW, FLOW_SCHEMA),
           "@living": (LIVING, LIVING_SCHEMA), "@detailed": (DETAILED, SCHEMA)}


def request(prompt, case, pages):
    hero, opening = case
    data = dict(hero=HEROES[hero], opening=opening, page=len(pages) + 1,
                memory=pages[-1]["memory"] if pages else None,
                recent=[dict(illustration=p["illustration"], lines=p["lines"]) for p in pages[-5:]])
    contract, schema = COMPACT, SCHEMA
    if prompt.startswith("@"):
        marker, _, prompt = prompt.partition("\n")
        if marker not in FORMATS:
            raise ValueError("Unknown prompt format")
        contract, schema = FORMATS[marker]
    instructions = prompt.strip()
    if not instructions:
        raise ValueError("Empty prompt")
    system = instructions + "\n" + contract
    return dict(messages=[dict(role="system", content=system),
                          dict(role="user", content=json.dumps(data, ensure_ascii=False))],
                response_format=dict(type="json_schema",
                                     json_schema=dict(name="page", strict=True, schema=schema)))


def decode(receipt):
    schema = receipt["request"]["response_format"]["json_schema"]["schema"]
    return validate(json.loads(receipt["output"]), schema)


def validate(page, schema=SCHEMA):
    def fields(value, keys):
        if not isinstance(value, dict) or value.keys() != set(keys):
            raise ValueError("fields")

    def text(value, size):
        if not isinstance(value, str) or not value.strip() or len(value) > size:
            raise ValueError("empty or oversized string")

    if schema not in (SCHEMA, LIVING_SCHEMA, FLOW_SCHEMA, NOTES_SCHEMA):
        raise ValueError("Unknown page schema")
    properties = schema["properties"]
    fields(page, properties)
    text(page["illustration"], properties["illustration"].get("maxLength", 500))
    memory = page["memory"]
    specs = properties["memory"]["properties"]
    fields(memory, specs)
    # Preserve empty memory verbatim and count omissions separately in the report.
    # Reject malformed types and oversized fields even in an otherwise usable page.
    for field, value in memory.items():
        if value != "":
            limit = {"story_so_far": 900, "remember": 500}.get(field, 300)
            text(value, specs[field].get("maxLength", limit))
    if not isinstance(page["lines"], list) or len(page["lines"]) != 2:
        raise ValueError("line count")
    for line in page["lines"]:
        fields(line, ("text", "cue"))
        text(line["text"], properties["lines"]["items"]["properties"]["text"].get("maxLength", 300))
        if line["cue"] not in CUES or any(c in line["text"] for c in "[]<>"):
            raise ValueError("invalid cue or embedded direction")
    if schema in (FLOW_SCHEMA, NOTES_SCHEMA):
        required = [page["illustration"], memory["story_so_far"], *(l["text"] for l in page["lines"])]
        if not all(any(c.isalpha() for c in value) for value in required):
            raise ValueError("Missing words")
    return page
