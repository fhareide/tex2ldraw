"""Draws packaging/splash.png, what Windows shows while the one-file app unpacks itself: the logo as pixels,
that a wave of light turns into the sharp logo, and back. Drawn beforehand, since the splash's own canvas has
no smooth edges or light. One picture holds it all: the card at the top, the frames in rows below it
(splash.tcl plays them). Run again after a change, with Inter's variable font (SIL Open Font License, from
https://github.com/google/fonts/tree/main/ofl/inter): python packaging/make_splash.py Inter.ttf"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 520, 340  # the card; these seven are in splash.tcl too
A, AX, AY = 208, 156, 26  # the animation's side and its place on the card
FRAMES, COLS = 110, 10
X = 3  # drawn X times as large, then scaled down
LOGO = 140  # the logo's side on the card
WAVE, SHARP, BACK = 8, 54, 84  # the frames the wave starts at, has passed, and the pixels start to come back
WIDTH = .5  # how much of the way across the wave is, from where it begins to where it is done
TOP, BOTTOM = np.array((41, 45, 51.)), np.array((25, 28, 32.))  # the card, from its top down
TILE, BLUE, LIGHT, WHITE = (np.array(c, float) for c in ((56, 56, 56), (91, 151, 247), (170, 205, 255), (255, 255, 255)))
# the logo in pixels: # blue, o white; its frame is as wide as one of them
PIXELS = """
############
#..........#
#.##.##....#
#.##.##....#
#..........#
#.##.....o.#
#.##....##.#
#......#.#.#
#.....#..#.#
#....o###o.#
#..........#
############""".split()
DOTS = ((178, 114), (178, 178), (114, 178))  # its points, in the 256 of icon.svg
K, OFF = LOGO * X / 256, (A - LOGO) / 2 * X


def ease(t):
    t = np.clip(t, 0, 1)
    return t * t * t * (t * (6 * t - 15) + 10)


def pop(t):
    """0 to 1, a little past it and back."""
    t = np.clip(t, 0, 1) - 1
    return 1 + 2.9 * t ** 3 + 1.9 * t ** 2


def over(im, colour, alpha):
    return im + (colour - im) * alpha[..., None]


def mask(side, draw):
    """What draw(d, k) paints on a canvas k times as large, as 0 to 1."""
    k = 2
    im = Image.new("L", (side * k, side * k), 0)
    draw(ImageDraw.Draw(im), k)
    return np.asarray(im.resize((side, side), Image.BOX), float) / 255


def main(font: str) -> None:
    def face(size, weight):
        f = ImageFont.truetype(font, size * X)
        f.set_variation_by_axes([min(32, max(14, size)), weight])  # its letters for large or small text
        return f
    n = A * X
    at = lambda v: OFF + v * K  # noqa: E731  a place in icon.svg, on the canvas
    yy, xx = np.mgrid[0:n, 0:n] + .5

    def box(d, k, x0, y0, x1, y1, r, fill=255):
        d.rounded_rectangle([at(v) * k for v in (x0, y0, x1, y1)], radius=r * K * k, fill=fill)

    def lines(d, k):
        box(d, k, 45, 45, 211, 211, 17)
        box(d, k, 59, 59, 197, 197, 3, 0)
        for x, y in ((78, 78), (113, 78), (78, 113)):
            box(d, k, x, y, x + 30, y + 30, 3)
        d.polygon([at(v) * k for v in (174.1, 110.1, 183.5, 114, 183.5, 178, 178, 183.5, 114, 183.5, 110.1, 174.1)], fill=255)
        d.polygon([at(v) * k for v in (172.5, 127.3, 172.5, 172.5, 127.3, 172.5)], fill=0)
    vector = mask(n, lines)
    soft = gaussian_filter(vector, .45 * X)
    edge = np.clip(4.4 * soft * (1 - soft), 0, 1)
    glow = gaussian_filter(edge, 4 * X)
    glow /= glow.max()

    # the card: light from above, a blue glow behind the logo and its shadow
    gy, gx = np.mgrid[0:H, 0:W] + .5
    card = TOP + (BOTTOM - TOP) * ease(gy / H)[..., None]
    cx, cy = AX + A / 2, AY + A / 2
    card = over(card, BLUE, .13 * np.exp(-(((gx - cx) / 150) ** 2 + ((gy - cy) / 105) ** 2)))
    tile = mask(n, lambda d, k: box(d, k, 0, 0, 256, 256, 56))
    ground = np.asarray(Image.fromarray(np.uint8(np.round(card[AY:AY + A, AX:AX + A]))).resize((n, n), Image.BICUBIC), float)
    shade = gaussian_filter(np.roll(tile, 5 * X, 0), 7 * X)
    fade = ease(np.minimum.reduce((xx, yy, n - xx, n - yy)) / (12 * X))  # nothing ends at the frame's sides
    ground = over(ground, np.zeros(3), .42 * shade * fade)
    lit = TILE + ((1 - yy / n) * 14 - 5)[..., None]
    ground = over(ground, lit, tile)
    rim = np.clip(tile - np.roll(tile, X, 0), 0, 1)  # light on its upper side
    ground = over(ground, LIGHT, .16 * rim)

    def along(x, y):
        """How far across the logo a place is for the wave, 0 to 1: from the upper left to the lower right."""
        return ((x - at(45)) + (y - at(45))) / (2 * 166 * K)
    s, cell = along(xx, yy), 166 * K / 12

    def frame(f):
        fwd = f < BACK
        reach = (f - WAVE) / (SHARP - WAVE) if fwd else (f - BACK) / (FRAMES - BACK)
        reach = .5 - .5 * math.cos(math.pi * min(1, max(0, reach))) if fwd else min(1, reach)
        front = reach * (1 + WIDTH)
        how = lambda s: np.clip((front - s) / WIDTH, 0, 1) if fwd else 1 - np.clip((front - s) / WIDTH, 0, 1)  # noqa: E731
        v = how(s)  # 0 pixels, 1 sharp
        im = ground
        bump = np.sin(np.pi * v) ** 2
        # the sharp logo comes out of its own outline
        im = over(im, BLUE, vector * ease((v - .35) / .55))
        im = im + (LIGHT - TILE)[None, None] * (.42 * glow * bump * tile)[..., None]
        im = over(im, LIGHT, edge * bump * .95)
        for j, row in enumerate(PIXELS):  # each pixel lights up, then draws together and is gone
            for i, c in enumerate(row):
                if c == ".":
                    continue
                x, y = at(45) + (i + .5) * cell, at(45) + (j + .5) * cell
                p = float(how(along(x, y)))
                size, shine = 1 - float(ease(p / .62)), math.sin(math.pi * min(1, p / .6)) ** 2
                if size < .03:
                    continue
                r, rc = size * cell * .46, size * cell * .1
                a, b = int(max(0, y - cell)), int(y + cell)
                l, t = int(max(0, x - cell)), int(x + cell)
                qx, qy = np.abs(xx[a:b, l:t] - x) - r + rc, np.abs(yy[a:b, l:t] - y) - r + rc
                far = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - rc
                base = WHITE if c == "o" else BLUE
                im = im.copy() if im is ground else im
                im[a:b, l:t] = over(im[a:b, l:t], base + (WHITE - base) * .55 * shine, np.clip(.5 - far, 0, 1) * min(1, size * 3))
        for x, y in DOTS:  # the points spring out, each with a ring that spreads
            x, y = at(x), at(y)
            d = np.hypot(xx - x, yy - y)
            p = (front - along(x, y)) / WIDTH
            size = pop((p - .45) / .55) if fwd else 1 - float(ease(p / .6))
            if size > .02:
                im = over(im, WHITE, np.clip(10 * K * size - d + .5, 0, 1))
            if fwd and .55 < (t := p) < 1.5:
                t = (t - .55) / .95
                ring = np.exp(-((d - (10 + 20 * ease(t) ** .6) * K) / (1.1 * X)) ** 2)
                im = over(im, LIGHT, .55 * (1 - t) ** 1.5 * ring * tile)
        if SHARP < f < BACK:  # a glint over the finished logo
            g = (f - SHARP) / (BACK - SHARP - 6)
            band = np.exp(-((along(xx, yy) - (-.45 + 1.9 * g)) / .09) ** 2)
            im = over(im, WHITE, band * (.34 * vector + .035) * tile)
        return Image.fromarray(np.uint8(np.clip(np.round(im), 0, 255))).resize((A, A), Image.LANCZOS)

    big = Image.fromarray(np.uint8(np.round(card))).resize((W * X, H * X), Image.BICUBIC)
    d = ImageDraw.Draw(big)
    d.rectangle((0, 0, W * X - 1, H * X - 1), outline=(62, 67, 74), width=X)
    d.text((W * X / 2, 270 * X), "Tex2LDraw", font=face(34, 600), fill=(240, 242, 245), anchor="ms")
    d.text((W * X / 2, 298 * X), "Starting…", font=face(14, 400), fill=(150, 157, 167), anchor="ms")
    sheet = Image.new("RGB", (A * COLS, H + A * -(-FRAMES // COLS)), (25, 28, 32))
    sheet.paste(big.resize((W, H), Image.LANCZOS), (0, 0))
    for f in range(FRAMES):
        sheet.paste(frame(f), (f % COLS * A, H + f // COLS * A))
    sheet.paste(sheet.crop((0, H, A, H + A)), (AX, AY))
    sheet.save(os.path.join(HERE, "splash.png"), optimize=True)


if __name__ == "__main__":
    main(sys.argv[1])
