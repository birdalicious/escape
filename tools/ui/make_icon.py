#!/usr/bin/env python3
"""tools/ui/make_icon.py RAW.png : blob render (tools/thumbs.sh --what=icon) -> icon.png, icon.ico and the boot picture"""
import sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont
raw = Image.open(sys.argv[1]).convert('RGBA'); N = 1024
mask = Image.new('L', (N, N), 0); ImageDraw.Draw(mask).rounded_rectangle((24, 24, N - 24, N - 24), 210, fill=255)
bg = Image.new('RGBA', (N, N)); px = bg.load()
for y in range(N):
    k = y / N; c = tuple(int(a + (b - a) * k) for a, b in zip((250, 176, 66), (196, 88, 34)))
    for x in range(N): px[x, y] = c + (255,)
d = ImageDraw.Draw(bg)
import math
for i in range(24):                                   # rays behind the head
    if i % 2: continue
    a0 = math.radians(i * 15); a1 = math.radians(i * 15 + 15); c = (N / 2, N * 0.46)
    d.polygon([c, (c[0] + math.cos(a0) * 1100, c[1] + math.sin(a0) * 1100), (c[0] + math.cos(a1) * 1100, c[1] + math.sin(a1) * 1100)], fill=(255, 198, 92, 255))
bg = bg.filter(ImageFilter.GaussianBlur(1.5)); sh = Image.new('RGBA', (N, N), (40, 20, 5, 0)); sh.putalpha(raw.getchannel('A').filter(ImageFilter.GaussianBlur(18)).point(lambda v: int(v * 0.45)))
bg.alpha_composite(sh, (0, 14)); bg.alpha_composite(raw); out = Image.new('RGBA', (N, N), (0, 0, 0, 0)); out.paste(bg, (0, 0), mask)
rim = Image.new('RGBA', (N, N), (0, 0, 0, 0)); ImageDraw.Draw(rim).rounded_rectangle((24, 24, N - 24, N - 24), 210, outline=(58, 34, 14, 255), width=16); out.alpha_composite(rim)
out.resize((256, 256), Image.LANCZOS).save('icon.png'); out.resize((256, 256), Image.LANCZOS).save('icon.ico', sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
W, H = 960, 420; sp = Image.new('RGBA', (W, H), (0, 0, 0, 0)); sp.alpha_composite(out.resize((250, 250), Image.LANCZOS), (355, 10))
f = ImageFont.truetype('assets/ui/fonts/Fredoka-Bold.ttf' if len(sys.argv) < 3 else sys.argv[2], 74); dr = ImageDraw.Draw(sp); t = 'Armoured Assault'; w = dr.textlength(t, font=f); dr.text(((W - w) / 2, 290), t, font=f, fill=(250, 244, 226, 255)); sp.save('assets/ui/splash.png')
