#!/usr/bin/env python3
"""YMBike OPS 아이콘 세트 생성 — 최종 자전거 심볼(흰 바탕 + 검정 YM 자전거) 기준.

원본: downloads/ymbike_final_emblem_square.png (1024x1024, 흰 바탕)
결과: assets/icon-192.png, icon-512.png, icon-maskable-512.png,
      apple-touch-icon.png, favicon-32.png

흰 바탕을 알파로 바꿔(휘도 = 진하기) 경계를 부드럽게 살린 뒤,
아이콘 크기마다 심볼 폭 비율만 맞춰 흰 타일 위에 가운데로 얹는다.
실행: cd tools && python3 make_icons.py
"""
import os

import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
SRC = os.path.join(ROOT, "..", "..", "downloads", "ymbike_final_emblem_square.png")
ASSETS = os.path.join(ROOT, "assets")

# (파일, 크기, 심볼 폭 비율, 알파 감마)
#  - maskable 은 80% 안전 영역(지름 410px) 안에 들어오도록 66%
#  - favicon 32px 은 획이 뭉개지지 않게 조금 크고 진하게
# (파일, 크기, 심볼 폭 비율, 알파 감마, 획 굵게)
#  - maskable 은 80% 안전 영역(지름 410px) 안에 들어오도록 66%
#  - favicon 32px 은 획이 뭉개지지 않게 조금 크게, 획을 살짝 불린 뒤 줄인다
TARGETS = [
    ("icon-192.png", 192, 0.84, 1.0, False),
    ("icon-512.png", 512, 0.84, 1.0, False),
    ("icon-maskable-512.png", 512, 0.66, 1.0, False),
    ("apple-touch-icon.png", 180, 0.84, 1.0, False),
    ("favicon-32.png", 32, 0.98, 0.8, True),
]

src = Image.open(SRC).convert("RGB")
px = np.asarray(src).astype(np.float32)
lum = px.mean(axis=2)

# 흰 바탕 → 알파 0, 검정 → 알파 255 (가장자리는 휘도로 부드럽게)
alpha = np.clip(255.0 - lum, 0, 255)
# 스캔 노이즈(253~255)는 완전 투명으로 정리
alpha[alpha < 12] = 0.0

ys, xs = np.where(alpha > 0)
x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
alpha = alpha[y0:y1, x0:x1]
print("emblem crop", (x1 - x0, y1 - y0))

# 검정 잉크 + 부드러운 알파
emblem = Image.fromarray(
    np.dstack([np.zeros(alpha.shape, dtype=np.uint8)] * 3 + [alpha.astype(np.uint8)]),
    "RGBA",
)
ew, eh = emblem.size

for name, size, ratio, gamma, thicken in TARGETS:
    w = int(round(size * ratio))
    h = int(round(w * eh / ew))
    base = emblem
    if thicken:
        # 목표 크기의 7배로 줄인 뒤 알파를 1px 불려 작은 크기에서 획이 사라지지 않게
        bw = w * 7
        t = emblem.resize((bw, round(bw * eh / ew)), Image.LANCZOS)
        al = np.asarray(t)[..., 3]
        al = np.asarray(Image.fromarray(al).filter(ImageFilter.MaxFilter(3)))
        base = Image.fromarray(
            np.dstack([np.zeros(al.shape, dtype=np.uint8)] * 3 + [al]), "RGBA"
        )
    art = base.resize((w, h), Image.LANCZOS)
    if gamma != 1.0:
        a = np.asarray(art).astype(np.float32)
        a[..., 3] = np.clip(((a[..., 3] / 255.0) ** gamma) * 255.0, 0, 255)
        art = Image.fromarray(a.astype(np.uint8), "RGBA")
    canvas = Image.new("RGBA", (size, size), (255, 255, 255, 255))
    canvas.alpha_composite(art, ((size - w) // 2, (size - h) // 2))
    out = os.path.join(ASSETS, name)
    canvas.convert("RGB").save(out, "PNG", optimize=True)
    print("saved", name, canvas.size, "art", (w, h))

# 헤더·레일·잠금 화면용 투명 마크 — 자른 심볼에 1% 여백만 두고 그대로
pad = int(round(max(ew, eh) * 0.01))
mark = Image.new("RGBA", (ew + pad * 2, eh + pad * 2), (0, 0, 0, 0))
mark.alpha_composite(emblem, (pad, pad))
mark.save(os.path.join(ASSETS, "mark.png"), "PNG", optimize=True)
print("saved mark.png", mark.size)
