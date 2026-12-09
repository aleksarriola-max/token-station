"""Token Station, the station cut: departures board, ticket gates, the rule train, stamped luggage tags. 1280x720, 30 fps, with synthesized sound."""
import math, os, random, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, SR = 1280, 720, 30, 44100
BG, RAISE, TILE, LINE, TEXT, MUTED, AMBER, INK = '#0f1e1a', '#16291f', '#1b3129', '#2b4640', '#ece8d8', '#9bb0a7', '#f4b13c', '#0f1e1a'
def font(n, s): return ImageFont.truetype('fonts/' + n + '.ttf', s)
SIGN7, SIGN6, SIGN5 = (lambda s: font('barlow-condensed-700', s)), (lambda s: font('barlow-condensed-600', s)), (lambda s: font('barlow-condensed-500', s))
UI4, UI6, SERIF = (lambda s: font('barlow-400', s)), (lambda s: font('barlow-600', s)), (lambda s: font('source-serif-4-400', s))
GLYPHS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
LEFT = 80
SOUND = []  # (global_time, kind, param)

def clamp(x): return max(0.0, min(1.0, x))
def ease(x): x = clamp(x); return 1 - (1 - x) ** 3
def smoother(x): x = clamp(x); return x * x * x * (x * (x * 6 - 15) + 10)
def mix(a, b, k): return tuple(int(int(a[i:i+2], 16) * (1 - k) + int(b[i:i+2], 16) * k) for i in (1, 3, 5))
def canvas(): img = Image.new('RGB', (W, H), BG); return img, ImageDraw.Draw(img)
def fade(img, t, d, fin=0.35, fout=0.35):
    a = min(1.0, t / fin if fin else 1, (d - t) / fout if fout else 1)
    return img if a >= 1 else Image.blend(Image.new('RGB', (W, H), BG), img, max(0.0, a))

def flap_char(ch, t, settle, seed):
    if ch == ' ' or t >= settle: return ch, False
    return random.Random(seed * 131 + int(t * FPS)).choice(GLYPHS), True

def flap_row(dr, x, y, text, t, start, cw, chh, f, fg=TEXT, step=0.06, seed=0, tile=TILE):
    """One row of real split-flap tiles: a tile per character, hinge line across the middle."""
    for i, ch in enumerate(text):
        cx = x + i * (cw + 4)
        dr.rectangle([cx, y, cx + cw, y + chh], fill=tile)
        c, moving = flap_char(ch, t, start + i * step, seed + i)
        if c != ' ':
            tw = dr.textlength(c, font=f)
            dr.text((cx + (cw - tw) / 2, y + chh * 0.02), c, font=f, fill=MUTED if moving else fg)
        dr.line([cx, y + chh // 2, cx + cw, y + chh // 2], fill=BG, width=2)
        if moving:  # the falling flap: lower half a shade lighter
            dr.rectangle([cx, y + chh // 2 + 1, cx + cw, y + chh], fill=None, outline=LINE)
    return x + len(text) * (cw + 4)

def stamp_box(dr, x, y, label, kind, size=30):
    f = SIGN6(size); tw = dr.textlength(label, font=f); pad = size * .35; b = [x, y, x + tw + 2 * pad, y + size * 1.25]
    if kind == 'YES': dr.rectangle(b, fill=AMBER); dr.text((x + pad, y + size * .08), label, font=f, fill=INK)
    elif kind == 'NO': dr.rectangle(b, outline=MUTED, width=2); dr.text((x + pad, y + size * .08), label, font=f, fill=MUTED)
    return b

# ---------------- scene 1: departures board ----------------
BOARD = [('BUIDL', 'BLACKROCK', 'QUALIFIED ONLY'), ('BENJI', 'FRANKLIN', 'US INVESTORS'), ('OUSG', 'ONDO', 'QUALIFIED ONLY'),
         ('USDY', 'ONDO', 'NON-US ONLY'), ('USYC', 'CIRCLE', 'NON-US INST'), ('USTB', 'SUPERSTATE', 'ACCREDITED UP')]
def s_board(off):
    d = 7.0
    for i in range(len(BOARD)): SOUND.append((off + 0.9 + i * 0.25, 'clatter', 0.9))
    SOUND.append((off + 0.2, 'clatter', 1.3))
    def draw(t):
        img, dr = canvas()
        flap_row(dr, LEFT, 52, 'TOKEN STATION', t, 0.25, 54, 78, SIGN7(70), step=0.05, seed=7)
        dr.text((LEFT, 150), 'Departures   six tokenized Treasuries', font=SIGN5(30), fill=MUTED)
        hy = 214
        for x, h in [(LEFT, 'PRODUCT'), (LEFT + 250, 'ISSUER'), (LEFT + 640, 'WHO CAN BOARD')]:
            dr.text((x, hy), h, font=UI6(16), fill=MUTED)
        dr.line([LEFT, hy + 28, W - LEFT, hy + 28], fill=TEXT, width=3)
        for r, row in enumerate(BOARD):
            y = hy + 44 + r * 64; st = 0.9 + r * 0.25
            for c, (x, cw, txt) in enumerate([(LEFT, 34, row[0]), (LEFT + 250, 26, row[1]), (LEFT + 640, 26, row[2])]):
                flap_row(dr, x, y, txt, t, st + c * 0.12, cw, 50, SIGN6(42 if c == 0 else 32), fg=AMBER if (c == 2 and row[0] == 'BENJI') else TEXT, step=0.045, seed=r * 50 + c * 9)
        # board is huge; slow push-in
        z = 1 + 0.06 * smoother(t / d)
        if z > 1.001:
            cw_, ch_ = W / z, H / z; x0, y0 = (W - cw_) * 0.35, (H - ch_) * 0.3
            img = img.crop((x0, y0, x0 + cw_, y0 + ch_)).resize((W, H), Image.LANCZOS)
        return fade(img, t, d, 0.01)
    return d, draw

# ---------------- scene 2: ticket and gates ----------------
GATES = [('BUIDL', False), ('BENJI', True), ('OUSG', False), ('USDY', False), ('USYC', False), ('USTB', False)]
def ticket_layer(persona):
    tk = Image.new('RGBA', (520, 230), (0, 0, 0, 0)); d = ImageDraw.Draw(tk)
    d.rectangle([0, 0, 519, 229], fill=TEXT)
    for yy in range(8, 230, 16): d.ellipse([388, yy, 396, yy + 8], fill=BG)
    d.text((24, 18), 'TOKEN STATION', font=SIGN7(34), fill=INK)
    d.text((24, 66), 'Passenger', font=UI4(16), fill='#55635c'); d.text((24, 86), persona, font=SIGN6(46), fill=INK)
    d.text((24, 150), 'From  your brokerage', font=UI4(18), fill=INK); d.text((24, 176), 'To  a tokenized Treasury', font=UI4(18), fill=INK)
    d.text((410, 22), 'ADMIT', font=SIGN6(24), fill=INK); d.text((410, 50), 'ONE', font=SIGN7(56), fill=INK)
    d.rectangle([410, 160, 500, 200], fill=AMBER); d.text((422, 164), 'RULE 1', font=SIGN6(26), fill=INK)
    return tk

def s_gates(off):
    d = 7.5; tk = ticket_layer('US individual')
    SOUND.append((off + 2.3, 'thunk', 1.0)); SOUND.append((off + 2.9, 'chime1', 0.6))
    def draw(t):
        img, dr = canvas()
        dr.text((LEFT, 46), 'First stop: who are you?', font=SIGN6(56), fill=TEXT)
        dr.text((LEFT, 112), 'Most of these funds only let certain investors through the gate.', font=SERIF(26), fill=MUTED)
        # ticket slides in, tilts, drops toward the gates
        k = ease((t - 0.3) / 0.9); drop = smoother((t - 1.6) / 0.7)
        ang = -7 * (1 - k) + 4 * drop
        rt = tk.rotate(ang, expand=True, resample=Image.BICUBIC)
        tx = int(-560 + (LEFT + 300 + 560) * k); ty = int(170 + 110 * drop)
        sc = 1 - 0.55 * drop
        if sc < 0.999: rt = rt.resize((max(1, int(rt.width * sc)), max(1, int(rt.height * sc))), Image.BICUBIC)
        if t < 2.3: img.paste(rt, (tx + int(260 * (1 - sc)), ty), rt)
        # the gates
        gy = 460; gw = (W - 2 * LEFT) / 6
        opened = smoother((t - 2.5) / 0.6)
        for i, (name, ok) in enumerate(GATES):
            gx = LEFT + i * gw
            dr.rectangle([gx + 10, gy - 70, gx + 22, gy + 60], fill=LINE); dr.rectangle([gx + gw - 22, gy - 70, gx + gw - 10, gy + 60], fill=LINE)
            if ok and opened > 0:
                a = math.radians(-80 * opened); L = gw - 44
                dr.line([gx + 22, gy, gx + 22 + L * math.cos(a), gy + L * math.sin(a)], fill=AMBER, width=10)
            else:
                dr.line([gx + 22, gy, gx + gw - 22, gy], fill=TEXT if t < 2.5 else MUTED, width=10)
            f = SIGN6(34); tw = dr.textlength(name, font=f); dr.text((gx + (gw - tw) / 2, gy + 70), name, font=f, fill=TEXT)
            if t > 2.7:
                lab, kind = ('Yes', 'YES') if ok else ('Cannot buy', 'NO')
                f2 = SIGN6(22); w2 = dr.textlength(lab, font=f2) + 16
                stamp_box(dr, gx + (gw - w2) / 2, gy + 116, lab, kind, 22)
        if t > 3.4:
            dr.text((LEFT, 650), 'For a US individual, only BENJI opens. Pick another passenger and other gates open.', font=SERIF(22), fill=mix(BG, TEXT, ease((t - 3.4) / 0.5)))
        return fade(img, t, d)
    return d, draw

# ---------------- scene 3: the rule train ----------------
STOPS = [('R1', 'Allowed?'), ('R2', 'Minimum?'), ('R3', 'Cost, no benefit?'), ('R4', 'Institution benefit?'), ('R5', 'Registered fund?'), ('R6', 'No clear edge')]
def train(dr, x, y):
    for car in range(3):
        cx = x - car * 132
        dr.rounded_rectangle([cx - 124, y - 58, cx, y], radius=10 if car == 0 else 4, fill=TEXT)
        dr.rectangle([cx - 124, y - 22, cx, y - 14], fill=AMBER)
        for wdw in range(3): dr.rectangle([cx - 112 + wdw * 36, y - 48, cx - 88 + wdw * 36, y - 30], fill=BG)
        for wx in (cx - 100, cx - 28): dr.ellipse([wx - 9, y - 6, wx + 9, y + 12], fill=MUTED, outline=BG, width=3)
    dr.polygon([(x, y - 58), (x + 26, y - 30), (x + 26, y), (x, y)], fill=TEXT)

def s_train(off):
    d = 9.5; xs = [LEFT + 70 + i * 205 for i in range(6)]; track_y = 430
    go, stopt = 0.7, 5.6
    def pos(t): return xs[0] - 40 + (xs[3] - xs[0] + 40) * smoother((t - go) / (stopt - go))
    def speed(t): return (pos(t + 0.02) - pos(t)) / 0.02
    SOUND.append((off + go, 'rumble', stopt - go + 0.6)); SOUND.append((off + stopt - 0.6, 'brake', 0.8)); SOUND.append((off + stopt + 0.35, 'chime2', 0.9))
    SOUND.append((off + stopt + 0.25, 'clatter', 0.7))
    passed_at = [go + (stopt - go) * 0 for _ in xs]
    def draw(t):
        img, dr = canvas()
        dr.text((LEFT, 46), 'Then the rules, in order.', font=SIGN6(56), fill=TEXT)
        dr.text((LEFT, 112), 'USYC, for a non-US institution that needs 24/7 collateral. The first rule that matches decides.', font=SERIF(24), fill=MUTED)
        # parallax poles in the distance
        sp = speed(t); shift = (pos(t) * 0.35) % 160
        for px in range(-160, W + 160, 160): dr.line([px - shift, 250, px - shift, 330], fill=RAISE, width=6)
        dr.line([0, 262, W, 262], fill=RAISE, width=2)
        # track and sleepers
        for sx in range(0, W, 26): dr.rectangle([sx, track_y + 12, sx + 12, track_y + 18], fill=LINE)
        dr.line([0, track_y + 12, W, track_y + 12], fill=MUTED, width=3)
        px = pos(t)
        for i, (sid, name) in enumerate(STOPS):
            x = xs[i]; here = i == 3 and t >= stopt; passed = px - 40 > x and not here
            col = AMBER if here else TEXT if passed else MUTED
            dr.rectangle([x - 3, track_y - 150, x + 3, track_y + 10], fill=LINE)
            # station sign flips when the train passes or arrives
            sign_t = 99 if not (passed or here) else 0
            label = 'PASS' if passed else ('YES' if here else sid)
            bw = 104
            dr.rectangle([x - bw / 2, track_y - 196, x + bw / 2, track_y - 150], fill=AMBER if here else TILE, outline=LINE)
            f = SIGN7(32); tw = dr.textlength(label, font=f); dr.text((x - tw / 2, track_y - 192), label, font=f, fill=INK if here else col)
            dr.line([x - bw / 2, track_y - 173, x + bw / 2, track_y - 173], fill=BG if not here else '#d99a2b', width=2)
            f2 = SIGN5(22); dr.text((x - dr.textlength(sid, font=f2) / 2, track_y + 34), sid, font=f2, fill=col)
            f3 = UI4(16); dr.text((x - dr.textlength(name, font=f3) / 2, track_y + 62), name, font=f3, fill=col if (passed or here) else LINE)
        bob = 1.5 * math.sin(t * 40) if sp > 5 else 0
        train(dr, int(px + 28), int(track_y + bob))
        if t > stopt + 0.4:
            k = ease((t - stopt - 0.4) / 0.5)
            dr.text((LEFT, 590), 'R4: a verified 24/7 benefit exists. R5 and R6 never run.', font=SERIF(30), fill=mix(BG, TEXT, k))
        return fade(img, t, d)
    return d, draw

# ---------------- scene 4: stamped luggage tags ----------------
TAGS = [('USTB order cutoff', '1 p.m. ET for USD.', 'USDC is immediate.', 'superstate.com, 2026-12-09', 'CONFIRMED', 'solid'),
        ('BUIDL standard cutoff', '3:00 p.m. ET at the', 'transfer agent.', 'app.rwa.xyz, 2026-12-09', 'UNCONFIRMED', 'dashed'),
        ('USTB auditor', 'Ernst & Young or PwC.', 'Issuer pages disagree.', 'superstate.com, 2026-12-08', 'CONFLICTING', 'amber')]
def stamp_layer(word, style):
    f = SIGN7(54); tmp = ImageDraw.Draw(Image.new('RGB', (1, 1))); tw = tmp.textlength(word, font=f)
    L = Image.new('RGBA', (int(tw + 48), 86), (0, 0, 0, 0)); d = ImageDraw.Draw(L)
    col = AMBER if style == 'amber' else TEXT
    if style == 'dashed':
        for x in range(0, L.width, 16): d.line([x, 3, x + 8, 3], fill=col, width=5); d.line([x, 82, x + 8, 82], fill=col, width=5)
        for y in range(0, 86, 16): d.line([3, y, 3, y + 8], fill=col, width=5); d.line([L.width - 4, y, L.width - 4, y + 8], fill=col, width=5)
    else: d.rectangle([2, 2, L.width - 3, 83], outline=col, width=6)
    d.text((24, 10), word, font=f, fill=col)
    a = np.array(L); rng = np.random.default_rng(len(word)); a[..., 3] = (a[..., 3] * (rng.random(a.shape[:2]) > 0.12)).astype(np.uint8)  # ink wear
    return Image.fromarray(a)

def s_tags(off):
    d = 8.5; hits = [1.4, 2.6, 3.8]; layers = [stamp_layer(t[4], t[5]) for t in TAGS]
    for h in hits: SOUND.append((off + h, 'stamp', 1.0))
    def draw(t):
        img, dr = canvas()
        dr.text((LEFT, 46), 'Every number travels with a tag.', font=SIGN6(56), fill=TEXT)
        dr.text((LEFT, 112), 'A source and a date, and an honest mark for how sure we are.', font=SERIF(26), fill=MUTED)
        shake = 0
        for i, (k, l1, l2, src, word, style) in enumerate(TAGS):
            a = ease((t - 0.3 - i * 0.25) / 0.6)
            if a <= 0: continue
            tx = LEFT + i * 380; swing = 3 * math.sin(t * 2.2 + i) * (1 - clamp((t - 4.5) / 2))
            ty = 180 + (1 - a) * -260
            tag = Image.new('RGBA', (340, 400), (0, 0, 0, 0)); g = ImageDraw.Draw(tag)
            g.polygon([(40, 0), (300, 0), (340, 40), (340, 400), (0, 400), (0, 40)], fill=TEXT)
            g.ellipse([158, 16, 182, 40], fill=BG)
            g.text((24, 60), k, font=UI6(19), fill='#55635c')
            g.text((24, 96), l1, font=SERIF(27), fill=INK); g.text((24, 132), l2, font=SERIF(27), fill=INK)
            g.line([24, 320, 316, 320], fill='#c9c4b2', width=2); g.text((24, 336), src, font=UI4(18), fill='#55635c')
            rt = tag.rotate(swing, expand=True, resample=Image.BICUBIC)
            dr.line([tx + 170, 160 + (1 - a) * -260, tx + 170, ty + 28], fill=MUTED, width=2)
            img.paste(rt, (int(tx), int(ty)), rt)
            ht = t - hits[i]
            if ht > 0:
                sc = 1 + 1.4 * (1 - ease(ht / 0.14)); L = layers[i]
                if style == 'solid': L = Image.fromarray(np.where(np.array(L)[..., 3:4] > 0, np.array([15, 30, 26, 255], np.uint8), 0).astype(np.uint8))
                L = L.resize((int(L.width * sc), int(L.height * sc)), Image.BICUBIC).rotate(-9 + i * 6, expand=True, resample=Image.BICUBIC)
                if style == 'dashed': L = Image.fromarray(np.where(np.array(L)[..., 3:4] > 0, np.array([15, 30, 26, 255], np.uint8), 0).astype(np.uint8))
                cx, cy = tx + 170, ty + 248
                img.paste(L, (int(cx - L.width / 2), int(cy - L.height / 2)), L)
                if ht < 0.12: shake = 6 * (1 - ht / 0.12)
        if shake: img = img.transform(img.size, Image.AFFINE, (1, 0, random.uniform(-shake, shake), 0, 1, random.uniform(-shake, shake)), fillcolor=BG)
        return fade(img, t, d)
    return d, draw

# ---------------- scene 5: last call ----------------
def s_end(off):
    d = 6.5
    SOUND.append((off + 0.2, 'clatter', 1.2)); SOUND.append((off + 1.5, 'chime_end', 1.0))
    def draw(t):
        img, dr = canvas()
        flap_row(dr, LEFT, 170, 'TOKEN STATION', t, 0.2, 70, 104, SIGN7(92), step=0.05, seed=3)
        k = ease((t - 1.3) / 0.6)
        dr.text((LEFT, 312), 'token-station.aleksarriola.workers.dev', font=SIGN5(46), fill=mix(BG, AMBER, k))
        dr.text((LEFT, 380), 'No wallet. No account. No ticket required.', font=SERIF(30), fill=mix(BG, TEXT, ease((t - 1.8) / 0.6)))
        dr.text((LEFT, 620), 'Educational tool. Not investment advice. Yields move with rates; nothing here is guaranteed.', font=UI4(20), fill=MUTED)
        return fade(img, t, d, 0.3, 0.9)
    return d, draw

SCENES = [('a_board', s_board), ('b_gates', s_gates), ('c_train', s_train), ('d_tags', s_tags), ('e_end', s_end)]
ENC = ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', '-pix_fmt', 'yuv420p', '-r', str(FPS)]

# ---------------- sound ----------------
def synth(total):
    out = np.zeros(int(total * SR) + SR); rng = np.random.default_rng(1)
    def add(t0, sig, gain=1.0):
        i = int(t0 * SR); j = min(len(out), i + len(sig)); out[i:j] += gain * sig[:j - i]
    def click():
        n = int(0.012 * SR); env = np.exp(-np.linspace(0, 9, n)); s = rng.normal(0, 1, n) * env
        return np.diff(np.concatenate([[0], s]))  # bright
    def tone(f, dur, decay=4.0):
        x = np.linspace(0, dur, int(dur * SR), False); return (np.sin(2 * np.pi * f * x) + 0.3 * np.sin(4 * np.pi * f * x)) * np.exp(-decay * x)
    for t0, kind, p in SOUND:
        if kind == 'clatter':
            for _ in range(int(40 * p)): add(t0 + rng.uniform(0, p), click(), 0.22 * rng.uniform(0.5, 1))
        elif kind == 'thunk':
            add(t0, tone(110, 0.25, 18), 0.5); add(t0, click(), 0.6)
        elif kind == 'stamp':
            add(t0, tone(70, 0.35, 14), 0.9); n = int(0.06 * SR); add(t0, rng.normal(0, 1, n) * np.exp(-np.linspace(0, 6, n)), 0.35)
        elif kind == 'rumble':
            n = int(p * SR); nz = np.cumsum(rng.normal(0, 1, n)); nz -= np.convolve(nz, np.ones(400) / 400, 'same'); nz /= (np.abs(nz).max() + 1e-9)
            x = np.linspace(0, 1, n); env = np.sin(np.pi * np.clip(x * 1.05, 0, 1)) ** 0.7
            add(t0, nz * env, 0.35)
            k = 0.0
            while k < p - 0.5:  # rail joints, faster in the middle
                v = math.sin(math.pi * k / p); add(t0 + k, click(), 0.25); add(t0 + k + 0.09, click(), 0.2); k += max(0.22, 0.8 - 0.6 * v)
        elif kind == 'brake':
            x = np.linspace(0, p, int(p * SR), False); add(t0, np.sin(2 * np.pi * (2400 - 600 * x / p) * x) * np.sin(np.pi * x / p) * 0.6, 0.06)
        elif kind == 'chime1':
            add(t0, tone(880, 0.6, 6), 0.18)
        elif kind == 'chime2':
            add(t0, tone(659.25, 1.2), 0.22); add(t0 + 0.42, tone(523.25, 1.4), 0.22)
        elif kind == 'chime_end':
            for i, f in enumerate([523.25, 659.25, 783.99, 1046.5]): add(t0 + i * 0.28, tone(f, 1.6, 2.5), 0.17)
    out = out[:int(total * SR)]; out /= max(1.0, np.abs(out).max() / 0.85)
    with wave.open('out/station.wav', 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((out * 32767).astype(np.int16).tobytes())

def build():
    os.makedirs('out', exist_ok=True); off = 0.0; made = []
    for name, sc in SCENES:
        d, draw = sc(off); made.append((name, d, draw)); off += d
    return made, off

if __name__ == '__main__':
    made, total = build()
    if sys.argv[1:2] == ['stills']:
        moments = {'a_board': 4.5, 'b_gates': 4.0, 'c_train': [3.0, 7.5], 'd_tags': 5.0, 'e_end': 3.5}
        for name, d, draw in made:
            for k, m in enumerate(moments[name] if isinstance(moments[name], list) else [moments[name]]): draw(m).save(f'out/st_{name}_{k}.png')
        sys.exit()
    for name, d, draw in made:
        tmp = f'out/{name}.tmp.mp4'; n = int(round(d * FPS))
        p = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', *ENC, tmp], stdin=subprocess.PIPE)
        for i in range(n): p.stdin.write(draw(i / FPS).tobytes())
        p.stdin.close()
        if p.wait() != 0: sys.exit('ffmpeg failed ' + name)
        os.replace(tmp, f'out/{name}.mp4')
    with open('out/slist.txt', 'w') as f: f.writelines(f"file '{n}.mp4'\n" for n, _, _ in made)
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', 'out/slist.txt', '-c', 'copy', 'out/silent.mp4'], check=True)
    synth(total)
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', 'out/silent.mp4', '-i', 'out/station.wav', '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '128k', '-shortest', '-movflags', '+faststart', 'out/token-station-explainer.mp4'], check=True)
    print('ok', round(total, 1))
