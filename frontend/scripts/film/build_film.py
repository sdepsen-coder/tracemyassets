"""Splice the long and short TraceMyAssets films and export scroll frames.

Long film: frames 0..195 kept, then a 12-frame smoothstep crossfade into the
short film from frame 56, then the short film to its end (clean wordmark).
"""
import os, sys, cv2, numpy as np

long_p, short_p, out = sys.argv[1], sys.argv[2], sys.argv[3]

def load(p):
    c = cv2.VideoCapture(p); fr = []
    while True:
        ok, f = c.read()
        if not ok: break
        fr.append(f)
    return fr

L, S = load(long_p), load(short_p)
LC, SS, N = 196, 56, 12
seq = L[:LC]
for k in range(N):
    a = (k + 1) / (N + 1); a = a * a * (3 - 2 * a)
    seq.append(cv2.addWeighted(L[LC + k], 1 - a, S[SS + k], a, 0))
seq += S[SS + N:]
print("frames", len(seq))

d_dir, m_dir = os.path.join(out, "d"), os.path.join(out, "m")
os.makedirs(d_dir, exist_ok=True); os.makedirs(m_dir, exist_ok=True)
dq, mq = int(sys.argv[4]), int(sys.argv[5])
total_d = total_m = 0
for i, f in enumerate(seq):
    d = cv2.resize(f, (1440, 810), interpolation=cv2.INTER_AREA)
    p = os.path.join(d_dir, "%03d.webp" % i)
    cv2.imwrite(p, d, [cv2.IMWRITE_WEBP_QUALITY, dq]); total_d += os.path.getsize(p)
    if i % 2 == 0:
        sq = f[:, 420:1500]  # 1080x1080 centre crop, keeps cube and wordmark
        m = cv2.resize(sq, (720, 720), interpolation=cv2.INTER_AREA)
        p = os.path.join(m_dir, "%03d.webp" % (i // 2))
        cv2.imwrite(p, m, [cv2.IMWRITE_WEBP_QUALITY, mq]); total_m += os.path.getsize(p)
print("desktop MB %.1f, mobile MB %.1f (%d mobile frames)" % (total_d / 1e6, total_m / 1e6, (len(seq) + 1) // 2))

# Clean plate behind the idle cube: inpaint the cube out of frame 0, blur.
f0 = seq[0]
small = cv2.resize(f0, (480, 270), interpolation=cv2.INTER_AREA)
mask = np.zeros(small.shape[:2], np.uint8)
cv2.rectangle(mask, (120, 12), (340, 222), 255, -1)
plate = cv2.inpaint(small, mask, 25, cv2.INPAINT_TELEA)
plate = cv2.GaussianBlur(plate, (0, 0), 9)
plate = cv2.resize(plate, (1600, 900), interpolation=cv2.INTER_CUBIC)
cv2.imwrite(os.path.join(out, "plate.webp"), plate, [cv2.IMWRITE_WEBP_QUALITY, 80])
pm = plate[:, int(420/1920*1600):int(1500/1920*1600)]
cv2.imwrite(os.path.join(out, "plate-m.webp"), cv2.resize(pm, (720, 720)), [cv2.IMWRITE_WEBP_QUALITY, 80])

# Texture for the CSS glass cube faces: the light ribbon inside the cube.
tex = f0[235:755, 610:1130]
cv2.imwrite(os.path.join(out, "cube-face.webp"), cv2.resize(tex, (512, 512), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_WEBP_QUALITY, 82])
