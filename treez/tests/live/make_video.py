"""Makes plant.mjpeg, a pretend phone camera, by moving over one photo. Needs ffmpeg."""

import io
import itertools
import pathlib

from PIL import Image

HERE = pathlib.Path(__file__).parent
FPS, SIZE = 10, 640
# second, then the middle of the picture and how wide it is: whole plant, socket, around, soil, leaves, floor
STOPS = [(0, 614, 384, 768), (12, 614, 384, 768), (15, 850, 400, 340), (25, 850, 400, 340), (28, 614, 384, 768), (36, 614, 384, 768),
         (39, 560, 640, 250), (49, 560, 640, 250), (52, 420, 250, 260), (61, 420, 250, 260), (64, 330, 610, 316), (80, 330, 610, 316)]  # fmt: skip

photo = Image.open(HERE / "plant.jpg").convert("RGB")
with (HERE / "plant.mjpeg").open("wb") as video:
    for frame in range(STOPS[-1][0] * FPS):
        t = frame / FPS
        a, b = next((a, b) for a, b in itertools.pairwise(STOPS) if a[0] <= t < b[0])
        x, y, w = (p + (q - p) * (t - a[0]) / (b[0] - a[0]) for p, q in zip(a[1:], b[1:], strict=True))
        box = (x - w / 2, y - w / 2, x + w / 2, y + w / 2)
        out = io.BytesIO()
        photo.resize((SIZE, SIZE), Image.BICUBIC, box).save(out, "JPEG", quality=85)
        video.write(out.getvalue())
