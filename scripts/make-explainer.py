"""Token Station explainer: 1280x720, 30 fps, drawn frame by frame with Pillow, piped to ffmpeg per scene."""
import math, os, random, subprocess, sys
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1280, 720, 30
BG, RAISE, LINE, TEXT, MUTED, AMBER, INK = '#0f1e1a', '#16291f', '#2b4640', '#ece8d8', '#9bb0a7', '#f4b13c', '#0f1e1a'
F = 'fonts/'
def font(name, size): return ImageFont.truetype(F + name + '.ttf', size)
SIGN7, SIGN6, SIGN5 = (lambda s: font('barlow-condensed-700', s)), (lambda s: font('barlow-condensed-600', s)), (lambda s: font('barlow-condensed-500', s))
UI4, UI6, SERIF = (lambda s: font('barlow-400', s)), (lambda s: font('barlow-600', s)), (lambda s: font('source-serif-4-400', s))
GLYPHS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
LEFT = 96

def ease(x): x = max(0.0, min(1.0, x)); return 1 - (1 - x) ** 3
def flap(text, t, start, step=0.045, seed=0):
    rnd = random.Random(seed + int(t * FPS))
    return ''.join(c if c == ' ' or t >= start + i * step else rnd.choice(GLYPHS) for i, c in enumerate(text))

def fade(img, t, d, fin=0.4, fout=0.4):
    a = min(1.0, t / fin if fin else 1, (d - t) / fout if fout else 1)
    if a >= 1: return img
    return Image.blend(Image.new('RGB', (W, H), BG), img, max(0.0, a))

def stamp(dr, x, y, label, outcome, size=34):
    f = SIGN6(size); tw = dr.textlength(label, font=f); pad = size * 0.35
    box = [x, y, x + tw + pad * 2, y + size * 1.25]
    if outcome == 'YES':
        dr.rectangle(box, fill=AMBER); dr.text((x + pad, y + size * 0.08), label, font=f, fill=INK)
    elif outcome == 'CANNOT_BUY':
        for i in range(int(box[0]), int(box[2]), 10):
            dr.line([i, box[1], min(i + 5, box[2]), box[1]], fill=MUTED, width=2); dr.line([i, box[3], min(i + 5, box[2]), box[3]], fill=MUTED, width=2)
        for j in range(int(box[1]), int(box[3]), 10):
            dr.line([box[0], j, box[0], min(j + 5, box[3])], fill=MUTED, width=2); dr.line([box[2], j, box[2], min(j + 5, box[3])], fill=MUTED, width=2)
        dr.text((x + pad, y + size * 0.08), label, font=f, fill=MUTED)
    else:
        dr.rectangle(box, outline=AMBER, width=3); dr.text((x + pad, y + size * 0.08), label, font=f, fill=AMBER)
    return box

def canvas():
    img = Image.new('RGB', (W, H), BG); return img, ImageDraw.Draw(img)

# ---------- scenes: each returns (duration, draw(t)) ----------
def s_title():
    d = 4.5
    def draw(t):
        img, dr = canvas()
        dr.text((LEFT, 210), flap('TOKEN STATION', t, 0.3, 0.06), font=SIGN7(132), fill=TEXT)
        k = ease((t - 1.4) / 0.6)
        dr.line([LEFT, 372, LEFT + 1088 * k, 372], fill=TEXT, width=3)
        if t > 1.8:
            a = ease((t - 1.8) / 0.6); c = tuple(int(int(BG[i:i+2], 16) * (1 - a) + int(MUTED[i:i+2], 16) * a) for i in (1, 3, 5))
            dr.text((LEFT, 396), 'Six tokenized Treasury products, each checked against the plain Treasury ETF.', font=SERIF(30), fill=c)
        return fade(img, t, d, 0.01)
    return d, draw

def s_question():
    d = 4.5
    lines = ['Is a Treasury on a blockchain', 'better than the plain ETF', 'you can already buy?']
    def draw(t):
        img, dr = canvas()
        for i, ln in enumerate(lines):
            a = ease((t - 0.2 - i * 0.35) / 0.5)
            if a <= 0: continue
            dr.text((LEFT, 190 + i * 92 + (1 - a) * 20), ln, font=SIGN6(84), fill=TEXT if i < 2 else AMBER)
        if t > 2.2:
            dr.text((LEFT, 500), 'Depends who you are. So we ask that first.', font=SERIF(30), fill=MUTED)
        return fade(img, t, d)
    return d, draw

ROWS = [('BUIDL', 'BlackRock / Securitize', 'Cannot buy', 'CANNOT_BUY', 'Rule 1  Not open to US individuals'),
        ('BENJI', 'Franklin Templeton', 'Yes', 'YES', 'Rule 5  Registered fund, low minimum, on-chain'),
        ('OUSG', 'Ondo Finance', 'Cannot buy', 'CANNOT_BUY', 'Rule 1  Qualified purchasers only'),
        ('USDY', 'Ondo Finance', 'Cannot buy', 'CANNOT_BUY', 'Rule 1  Not offered to US persons'),
        ('USYC', 'Circle / Hashnote', 'Cannot buy', 'CANNOT_BUY', 'Rule 1  Non-US institutions only'),
        ('USTB', 'Superstate', 'Cannot buy', 'CANNOT_BUY', 'Rule 1  Accredited and up')]
PERSONAS = ['US individual', 'US accredited', 'US qualified purchaser', 'Non-US individual', 'Non-US institution']

def s_board():
    d = 8.0
    def draw(t):
        img, dr = canvas()
        x = LEFT
        for i, p in enumerate(PERSONAS):
            f = SIGN5(30); dr.text((x, 52), p, font=f, fill=TEXT if i == 0 else MUTED)
            w = dr.textlength(p, font=f)
            if i == 0: dr.rectangle([x, 94, x + w * ease(t / 0.5), 99], fill=AMBER)
            x += w + 30
        dr.line([LEFT, 104, W - LEFT, 104], fill=LINE, width=1)
        dr.line([LEFT, 132, W - LEFT, 132], fill=TEXT, width=3)
        for i, (sym, iss, lab, out, why) in enumerate(ROWS):
            y = 146 + i * 86
            dr.text((LEFT, y), sym, font=SIGN7(56), fill=TEXT)
            dr.text((LEFT, y + 58), iss, font=UI4(16), fill=MUTED)
            st = 0.6 + i * 0.32
            shown = flap(lab, t, st, 0.05, seed=i * 97)
            settled = t >= st + len(lab) * 0.05
            stamp(dr, 380, y + 8, shown, out if settled else 'NO_CLEAR_EDGE', 30)
            if settled:
                a = ease((t - st - len(lab) * 0.05) / 0.4)
                c = tuple(int(int(BG[k:k+2], 16) * (1 - a) + int(TEXT[k:k+2], 16) * a) for k in (1, 3, 5))
                dr.text((600, y + 14), why, font=SERIF(24), fill=c)
            dr.line([LEFT, y + 82, W - LEFT, y + 82], fill=LINE, width=1)
        return fade(img, t, d)
    return d, draw

STOPS = [('R1', 'Allowed to buy?'), ('R2', 'Meets minimum?'), ('R3', 'Cost, no benefit?'), ('R4', 'Institution benefit?'), ('R5', 'Registered fund?'), ('R6', 'No clear edge')]

def s_ruleline():
    d = 8.5; stop = 3
    def draw(t):
        img, dr = canvas()
        dr.text((LEFT, 70), 'USYC for a non-US institution that needs 24/7 collateral', font=SIGN5(38), fill=MUTED)
        dr.text((LEFT, 120), 'Six rules, in order. The first one that matches decides.', font=SERIF(28), fill=TEXT)
        x0, x1, y = LEFT + 30, W - LEFT - 30, 330
        gap = (x1 - x0) / 5
        prog = min(stop, max(0.0, (t - 1.0) / 0.7))
        for xx in range(int(x0), int(x1), 14): dr.line([xx, y, xx + 4, y], fill=LINE, width=5)
        dr.line([x0, y, x0 + gap * prog, y], fill=TEXT, width=6)
        for i, (sid, name) in enumerate(STOPS):
            cx = x0 + gap * i
            here = prog >= stop and i == stop
            if i < prog and not here: dr.ellipse([cx - 11, y - 11, cx + 11, y + 11], fill=TEXT)
            elif here:
                r = 16 + 6 * ease((t - 1.0 - stop * 0.7) / 0.3)
                dr.ellipse([cx - r, y - r, cx + r, y + r], fill=AMBER)
            else: dr.ellipse([cx - 11, y - 11, cx + 11, y + 11], fill=BG, outline=LINE, width=4)
            col = AMBER if here else TEXT if i < prog else MUTED
            f = SIGN6(30); dr.text((cx - dr.textlength(sid, font=f) / 2, y + 34), sid, font=f, fill=col)
            f2 = UI4(17); dr.text((cx - dr.textlength(name, font=f2) / 2, y + 72), name, font=f2, fill=col if i <= prog else LINE)
        if prog >= stop:
            a = t - 1.0 - stop * 0.7
            if a > 0.4:
                b = stamp(dr, LEFT, 500, flap('Yes', t, 1.0 + stop * 0.7 + 0.4, 0.07, 5), 'YES', 64)
                dr.text((b[2] + 28, 520), 'A verified 24/7 benefit exists. Rules after R4 never run.', font=SERIF(28), fill=TEXT)
        return fade(img, t, d)
    return d, draw

FACTS = [('USTB  order cutoff', '1 p.m. ET for USD; USDC is immediate', 'confirmed', 'superstate.com  2026-12-09'),
         ('BUIDL  standard cutoff', '3:00 p.m. ET at the transfer agent', 'unconfirmed', 'app.rwa.xyz  2026-12-09'),
         ('USTB  auditor', 'Ernst & Young or PwC: two issuer pages disagree', 'conflicting', 'superstate.com  2026-12-08')]

def s_sources():
    d = 7.5
    def draw(t):
        img, dr = canvas()
        dr.text((LEFT, 70), 'No number without a source and a date.', font=SIGN6(64), fill=TEXT)
        dr.line([LEFT, 170, W - LEFT, 170], fill=TEXT, width=3)
        for i, (k, v, st, src) in enumerate(FACTS):
            a = ease((t - 0.6 - i * 0.7) / 0.5)
            if a <= 0: continue
            y = 196 + i * 130 + (1 - a) * 16
            dr.text((LEFT, y), k, font=UI4(20), fill=MUTED)
            dr.text((LEFT, y + 30), v, font=SERIF(32), fill=TEXT)
            lab = {'confirmed': '   confirmed', 'unconfirmed': '? unconfirmed', 'conflicting': '! conflicting'}[st]
            f = UI6(18); tw = dr.textlength(lab, font=f); bx = [LEFT, y + 82, LEFT + tw + 18, y + 108]
            if st == 'conflicting': dr.rectangle(bx, fill=AMBER); dr.text((LEFT + 9, y + 84), lab, font=f, fill=INK)
            elif st == 'unconfirmed':
                for xx in range(int(bx[0]), int(bx[2]), 8): dr.line([xx, bx[1], xx + 4, bx[1]], fill=TEXT, width=1); dr.line([xx, bx[3], xx + 4, bx[3]], fill=TEXT, width=1)
                dr.line([bx[0], bx[1], bx[0], bx[3]], fill=TEXT); dr.line([bx[2], bx[1], bx[2], bx[3]], fill=TEXT)
                dr.text((LEFT + 9, y + 84), lab, font=f, fill=TEXT)
            else:
                dr.rectangle(bx, outline=LINE, width=1); dr.text((LEFT + 9, y + 84), lab, font=f, fill=MUTED)
                dr.line([LEFT + 9, y + 96, LEFT + 13, y + 101, LEFT + 21, y + 89], fill=MUTED, width=2)
            dr.text((bx[2] + 16, y + 85), src, font=UI4(18), fill=MUTED)
        return fade(img, t, d)
    return d, draw

def s_end():
    d = 5.0
    def draw(t):
        img, dr = canvas()
        dr.text((LEFT, 200), 'TOKEN STATION', font=SIGN7(96), fill=TEXT)
        dr.text((LEFT, 320), 'token-station.aleksarriola.workers.dev', font=SIGN5(44), fill=AMBER)
        dr.text((LEFT, 392), 'No wallet. No account. Read-only.', font=SERIF(28), fill=TEXT)
        dr.text((LEFT, 600), 'Educational tool. Not investment advice. Yields move with rates; nothing here is guaranteed.', font=UI4(20), fill=MUTED)
        return fade(img, t, d, 0.4, 0.8)
    return d, draw

SCENES = [('01_title', s_title), ('02_question', s_question), ('03_board', s_board), ('04_rules', s_ruleline), ('05_sources', s_sources), ('06_end', s_end)]
ENC = ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', '-pix_fmt', 'yuv420p', '-r', str(FPS)]

def render(name, sc):
    d, draw = sc(); n = int(round(d * FPS)); tmp = f'out/{name}.tmp.mp4'
    p = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', *ENC, tmp], stdin=subprocess.PIPE)
    for i in range(n): p.stdin.write(draw(i / FPS).tobytes())
    p.stdin.close()
    if p.wait() == 0: os.replace(tmp, f'out/{name}.mp4')
    else: sys.exit(f'ffmpeg failed on {name}')

if __name__ == '__main__':
    os.makedirs('out', exist_ok=True)
    if sys.argv[1:] == ['stills']:
        for name, sc in SCENES:
            d, draw = sc(); draw(d * 0.82).save(f'out/still_{name}.png')
    else:
        for name, sc in SCENES: render(name, sc)
        with open('out/list.txt', 'w') as f: f.writelines(f"file '{n}.mp4'\n" for n, _ in SCENES)
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', 'out/list.txt', '-c', 'copy', '-movflags', '+faststart', 'out/token-station-explainer.mp4'], check=True)
        print('ok')
