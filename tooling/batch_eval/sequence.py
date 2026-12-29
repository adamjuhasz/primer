"""Matched full-page trials. Each round uses a different scene and the same fictional opening."""
import argparse
import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from statistics import median

from PIL import Image, ImageDraw, ImageFont, ImageOps

from . import live

OUT = Path('bench/results/detail-sequence')
ROUTES = (
    ('Klein 768', live.KLEIN, '768'),
    ('Klein 1.5K', live.KLEIN, '1.5K'),
    ('Muse 1K', 'meta/muse-image-2', '1K'),
    ('Muse 2K', 'meta/muse-image-2', '2K'),
    ('FLUX 3.1 2K', 'black-forest-labs/flux-3-1-image', '2K'),
)
BEATS = (
    'The hedgehog holds a dandelion lantern over a winding trail of three red ladybugs inside a very dark fern tunnel.',
    'The hedgehog stands on tiptoes reaching into a giant open purple flower as a spotted green frog waves from inside.',
    'The hedgehog balances on a giant green lily pad in a storm, raising a pink umbrella with white polka dots.',
    'A yellow duck carries the hedgehog on its back over a bright waterfall; a tiny silver fish leaps next to them.',
    'The hedgehog and duck sit on a sandy shore building a tall castle of wet sand topped with a red pennant.',
    'Beneath the stars the hedgehog and duck sleep curled together in a blue hammock strung between two palms.',
)


def payload(model, resolution, beat, ref):
    prompt = live.STYLE + 'New full-bleed page. Keep only the character design from the reference. ' + beat
    body = json.loads(live.body(model, prompt, ref))
    body['resolution'] = resolution
    if model == 'black-forest-labs/flux-3-1-image':
        body['quality'] = 'low'
    return json.dumps(body, sort_keys=True).encode()


def trial():
    reference = (live.ROOT / 'opening.jpg').read_bytes()
    if hashlib.sha256(reference).hexdigest() != 'b98b7beddf60bdca3e482b1dc58d26fe05632e59a282f87b31d9d072f01c96a1':
        raise ValueError('Expected the original synthetic reference')
    if len(ROUTES)*len(BEATS)*live.RESERVE > Decimal(6):
        raise ValueError('Over limit')
    with ThreadPoolExecutor(max_workers=len(ROUTES)) as pool:
        for i, beat in enumerate(BEATS):
            jobs = [pool.submit(live.call, str(j), payload(model, size, beat, reference), folder=OUT / str(i))
                    for j, (_, model, size) in enumerate(ROUTES)]
            # All launched requests retain their receipts. Halt before the next round on failure.
            for job in jobs:
                job.result()
            print('Completed matched scene', i+1, flush=True)


def review():
    grid = Image.new('RGB', (len(ROUTES)*252+12, len(BEATS)*328+74), '#f9f6eb')
    draw = ImageDraw.Draw(grid)
    font = ImageFont.load_default(size=18)
    for j, (label, _, _) in enumerate(ROUTES):
        x = j*252 + 12
        seconds, costs, sizes = [], [], []
        draw.text((x, 9), label, font=font, fill='#183740')
        for i in range(len(BEATS)):
            path = OUT / str(i)
            if not (path / f'call-{j}.json').exists():
                continue
            row = json.loads((path / f'call-{j}.json').read_text())
            if 'image' not in row:
                continue
            image = path / f'{j}.jpg'
            if hashlib.sha256(image.read_bytes()).hexdigest() != row['image']:
                raise ValueError('Changed image')
            with Image.open(image) as original:
                cell = ImageOps.fit(original.convert('RGB'), (240, 320), method=Image.Resampling.LANCZOS)
                grid.paste(cell, (x, 66+i*328))
            sizes.append(image.stat().st_size)
            seconds.append(row['seconds'])
            costs.append(Decimal(row['cost']))
        if seconds:
            results = f"{median(seconds):.2f} s  ${sum(costs)/len(costs):.3f}"
            print(label, len(seconds), results, 'max', max(seconds), 'mean', round(sum(seconds)/len(seconds),2),
                  'median bytes', median(sizes), 'total', sum(costs))
            draw.text((x, 34), results, font=font, fill='#436467')
    grid.save(OUT / 'comparison.jpg', quality=94, subsampling=0)


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='Allow up to 30 requests reserving $6')
    if parser.parse_args().live:
        trial()
    review()
