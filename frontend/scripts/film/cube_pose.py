"""Fit the film cube's 3D pose from frame 0 and cut its faces as textures.

Model coordinates follow CSS: x right, y down, z toward the viewer, cube
half-size 1. OpenCV's camera looks down +z, so model points are flipped in
z for solvePnP and the rotation is flipped back for CSS.
"""
import json, sys, cv2, numpy as np

video, out_dir = sys.argv[1], sys.argv[2]
cap = cv2.VideoCapture(video); ok, f0 = cap.read()
H, W = f0.shape[:2]
F = np.diag([1.0, 1.0, -1.0])

css = {  # model corner (CSS coords) -> measured image point
    (-1, -1, 1): (568, 188), (1, -1, 1): (1155, 72), (1, 1, 1): (1120, 747),
    (-1, 1, 1): (512, 768), (1, -1, -1): (1318, 290), (1, 1, -1): (1301, 850),
}
obj = np.array([F @ np.array(k, float) for k in css], np.float64)
img = np.array(list(css.values()), np.float64)

best = None
for fl in np.arange(900, 9000, 50):
    K = np.array([[fl, 0, W / 2], [0, fl, H / 2], [0, 0, 1]])
    ok, rv, tv = cv2.solvePnP(obj, img, K, None, flags=cv2.SOLVEPNP_ITERATIVE)
    if not ok or tv[2] <= 0: continue
    proj, _ = cv2.projectPoints(obj, rv, tv, K, None)
    err = np.sqrt(((proj.reshape(-1, 2) - img) ** 2).sum(1)).mean()
    if best is None or err < best[0]: best = (err, fl, rv, tv, K)
err, fl, rv, tv, K = best
R, _ = cv2.Rodrigues(rv)
print("focal %.0f  mean reprojection error %.1f px  t=%s" % (fl, err, tv.ravel().round(2)))

def project(p_css):
    p = (R @ (F @ np.array(p_css, float)) + tv.ravel())
    return (fl * p[0] / p[2] + W / 2, fl * p[1] / p[2] + H / 2)

centre = project((0, 0, 0))
R_css = F @ R @ F
edge = 2 * fl / tv.ravel()[2]
# Which faces point at the camera (CSS: normal z after rotation > 0, roughly).
faces = {
    "front": [(-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)],
    "right": [(1, -1, 1), (1, -1, -1), (1, 1, -1), (1, 1, 1)],
    "bottom": [(-1, 1, 1), (1, 1, 1), (1, 1, -1), (-1, 1, -1)],
    "top": [(-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)],
    "left": [(-1, -1, -1), (-1, -1, 1), (-1, 1, 1), (-1, 1, -1)],
    "back": [(1, -1, -1), (-1, -1, -1), (-1, 1, -1), (1, 1, -1)],
}
S = 512
dst = np.float32([[0, 0], [S, 0], [S, S], [0, S]])
for name, corners in faces.items():
    q = np.array([project(c) for c in corners], np.float32)
    # facing test: signed area in image space (clockwise = facing us)
    a = 0.0
    for i in range(4):
        x1, y1 = q[i]; x2, y2 = q[(i + 1) % 4]; a += x1 * y2 - x2 * y1
    print("%-6s area %+.0f %s" % (name, a / 2, q.round(0).tolist()))
    if name in ("front", "right", "bottom"):
        M = cv2.getPerspectiveTransform(q, dst)
        tex = cv2.warpPerspective(f0, M, (S, S), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        cv2.imwrite("%s/cube-%s.webp" % (out_dir, name), tex, [cv2.IMWRITE_WEBP_QUALITY, 80])

m = R_css
matrix3d = [m[0][0], m[1][0], m[2][0], 0, m[0][1], m[1][1], m[2][1], 0, m[0][2], m[1][2], m[2][2], 0, 0, 0, 0, 1]
print(json.dumps({
    "centre": [round(centre[0], 1), round(centre[1], 1)],
    "focal": round(float(fl), 1),
    "edge": round(float(edge), 1),
    "matrix3d": [round(float(v), 5) for v in matrix3d],
}))
