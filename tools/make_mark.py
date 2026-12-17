#!/usr/bin/env python3
"""YMBIKE OPS 헤더용 로고 마크 생성.

assets/icon-512.png(흰 바탕 + 검정 YM 크랭크)에서 글자 부분만 잘라
배경을 투명하게 만든 assets/mark.png 를 만든다.
헤더·레일·잠금 화면처럼 아이콘 타일 없이 로고만 얹는 자리에 쓴다.

실행: cd tools && python3 make_mark.py
"""
import os

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
SRC = os.path.join(ROOT, "assets", "icon-512.png")
OUT = os.path.join(ROOT, "assets", "mark.png")

im = Image.open(SRC).convert("RGB")
px = np.asarray(im).astype(np.float32)

# 흰 바탕 → 알파 0, 검정 → 알파 255 (가장자리는 휘도로 부드럽게)
lum = px.mean(axis=2)
alpha = np.clip(255.0 - lum, 0, 255).astype(np.uint8)

ink = alpha > 10
ys, xs = np.where(ink)
x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1

# 아주 살짝 여백(잉크 긴 변의 2%)
pad = int(round(max(x1 - x0, y1 - y0) * 0.02))
x0, y0 = max(0, x0 - pad), max(0, y0 - pad)
x1, y1 = min(im.width, x1 + pad), min(im.height, y1 + pad)

alpha = alpha[y0:y1, x0:x1]
# 로고 잉크 색은 원본에서 가장 어두운 픽셀을 그대로 쓴다
dark = px[lum <= lum[ink].min() + 6].mean(axis=0)
rgb = np.zeros(alpha.shape + (3,), dtype=np.uint8)
rgb[:, :] = np.clip(np.round(dark), 0, 255).astype(np.uint8)

Image.fromarray(np.dstack([rgb, alpha]), "RGBA").save(OUT, "PNG")
print("saved", OUT, Image.open(OUT).size)
