#!/usr/bin/env python3
"""YMBike OPS 아이콘 생성 (다크 카본 + 일렉트릭 라임 'YM' 모노그램)."""
import os
from PIL import Image, ImageDraw, ImageFont

FONT = "../../../fonts/Pretendard-ExtraBold.ttf"
OUT = "../assets"
LIME = (198, 242, 78, 255)
DARK_TOP = (21, 30, 39, 255)
DARK_BOT = (8, 11, 15, 255)


def gradient(size):
    img = Image.new("RGBA", (size, size), DARK_BOT)
    d = ImageDraw.Draw(img)
    for y in range(size):
        t = y / max(1, size - 1)
        c = tuple(int(DARK_TOP[i] * (1 - t) + DARK_BOT[i] * t) for i in range(3)) + (255,)
        d.line([(0, y), (size, y)], fill=c)
    return img


def rounded(img, radius_ratio=0.22):
    size = img.size[0]
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    r = int(size * radius_ratio)
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=r, fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out


def glyph(size, scale=1.0):
    img = gradient(size)
    d = ImageDraw.Draw(img)
    text = "YM"
    fs = int(size * 0.46 * scale)
    font = ImageFont.truetype(FONT, fs)
    bbox = d.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x = (size - tw) / 2 - bbox[0]
    y = (size - th) / 2 - bbox[1]
    d.text((x, y), text, font=font, fill=LIME)
    return img


def save(name, size, scale=1.0, maskable=False):
    base = glyph(size, scale)
    if maskable:
        # maskable: 여백을 넉넉히 둔 풀블리드 (잘림 안전영역 80%)
        canvas = gradient(size)
        inner = glyph(int(size * 0.74))
        canvas.alpha_composite(inner, (int(size * 0.13), int(size * 0.13)))
        img = canvas
    else:
        img = rounded(base)
    path = os.path.join(OUT, name)
    img.save(path, "PNG")
    print("saved", path, img.size)


os.makedirs(OUT, exist_ok=True)
save("icon-512.png", 512, 1.0)
save("icon-192.png", 192, 1.0)
save("icon-maskable-512.png", 512, 0.9, maskable=True)
save("apple-touch-icon.png", 180, 1.0)
save("favicon-32.png", 32, 1.0)
