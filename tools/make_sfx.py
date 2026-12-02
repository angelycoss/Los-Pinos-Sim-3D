#!/usr/bin/env python3
"""Genera los efectos de sonido (WAV) de app/src/main/assets/sfx/. Uso: python3 tools/make_sfx.py"""
import math, os, random, struct, wave
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "src", "main", "assets", "sfx")
os.makedirs(OUT, exist_ok=True)
random.seed(7)
def save(name, samples, rate=22050):
    with wave.open(os.path.join(OUT, name), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, s)) * 32000)) for s in samples))
def shot():
    rate = 22050; n = int(rate * 0.30); out = []; lp = 0.0
    for i in range(n):
        t = i / rate
        noise = random.uniform(-1, 1)
        lp += (noise - lp) * 0.35                               # ruido algo suavizado
        crack = noise * math.exp(-t * 90) * 0.9                 # chasquido inicial
        body = lp * math.exp(-t * 16) * 0.8                     # cuerpo del disparo
        thump = math.sin(2 * math.pi * (110 - 60 * t) * t) * math.exp(-t * 20) * 0.7
        out.append(math.tanh((crack + body + thump) * 1.6) * 0.9)
    return out
save("shot.wav", shot())
print("ok")
