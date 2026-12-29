"""Opt-in full-page resolution trial on the original fictional hedgehog reference."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from . import live

OUT = Path('bench/results/detail-eval')
MODELS = {
    'Klein': (live.KLEIN, ('768', '1K', '1.5K', '2K')),
    'FLUX 3.1': ('black-forest-labs/flux-3-1-image', ('1K', '2K')),
    'Muse 2': ('meta/muse-image-2', ('1K', '2K', '4K')),
    'Seedream 5 Flash': ('bytedance-seed/seedream-5-0-flash', ('2K',)),
    'MiniMax H3 Fast': ('minimax/minimax-h3-image-highspeed', ('2K',)),
    'Riverflow 2.7 Pro': ('sourceful/riverflow-v2.7-pro', ('2K',)),
}
SCENE = live.STYLE + (
    'New page, full bleed portrait. Change the pose and setting. The hedgehog kneels and offers '
    'a bright yellow duckling a tiny blue umbrella on a mossy log across a shallow woodland stream. '
    'A red paper boat sails under the log. A small ladybug with black spots sits on the open umbrella. '
    'Three white daisies with gold centers bloom beside the log. Make the hedgehog and duck large, '
    'lovable, and easy to read. Show stitched edges on the scarf. No borders or captions.'
)


def requests(reference):
    for label, (model, sizes) in MODELS.items():
        for resolution in sizes:
            payload = json.loads(live.body(model, SCENE, reference))
            payload['resolution'] = resolution
            name = label.replace(' ', '-') + '-' + resolution
            yield name, json.dumps(payload, sort_keys=True).encode()


def trial():
    reference = (live.ROOT / 'opening.jpg').read_bytes()
    if hashlib.sha256(reference).hexdigest() != 'b98b7beddf60bdca3e482b1dc58d26fe05632e59a282f87b31d9d072f01c96a1':
        raise ValueError('Expected the original synthetic reference')
    jobs = list(requests(reference))
    if len(jobs) * live.RESERVE > live.BUDGET:
        raise ValueError('Too many jobs')
    # The per-request ledger prevents re-submission even after a partial run.
    def one(job):
        name, body = job
        try:
            live.call(name, body, folder=OUT)
            print(name, 'OK', flush=True)
        except Exception as error:
            print(name, type(error).__name__, flush=True)
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        list(pool.map(one, jobs))


def review():
    # Same center crop as the reader. Keep full originals separately.
    grid = Image.new('RGB', (4*359 + 15, 3*522 + 14), '#fcfaf4')
    font = ImageFont.load_default(size=17)
    draw = ImageDraw.Draw(grid)
    for i, (name, _) in enumerate(requests(b'x')):
        path = OUT / f'call-{name}.json'
        row = json.loads(path.read_text()) if path.exists() else {}
        x, y = 14 + (i % 4)*359, 14 + (i // 4)*522
        draw.text((x, y), name.replace('-', ' '), font=font, fill='#173e47')
        if 'image' not in row:
            print(name, row.get('error', 'missing'))
            continue
        file = OUT / f'{name}.jpg'
        if hashlib.sha256(file.read_bytes()).hexdigest() != row['image']:
            raise ValueError('Changed result')
        with Image.open(file) as source:
            picture = ImageOps.fit(source.convert('RGB'), (480, 640), method=Image.Resampling.LANCZOS)
            picture.save(OUT / f'{name}-screen.png')
            size = f'{source.width} × {source.height}'
        grid.paste(picture.resize((345, 460), Image.Resampling.LANCZOS), (x, y + 48))
        timing = f"{size}   {row['seconds']:.2f} s   ${float(row['cost']):.5f}"
        print(name, timing, file.stat().st_size)
        draw.text((x, y+22), timing, font=font, fill='#395f65')
    grid.save(OUT / 'comparison.jpg', quality=93, subsampling=0)


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='Authorize 12 synthetic image calls, $2.40 reserved')
    if parser.parse_args().live:
        trial()
    review()
