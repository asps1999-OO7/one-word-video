import fitz, numpy as np, json, sys
sys.path.insert(0, ".")
from extract import extract_labels, SCALE

PDF = "/Users/puneetsaran/Downloads/Hirendra Ji saran Floor Plans Rev 7.pdf"
REGIONS = {0: (200, 1110, 150, 790), 1: (200, 1110, 150, 790)}
MERGE_GAP = 0.75      # pt
MINSEG = 21           # pt (~4 ft) min solid wall piece
RUNMIN = 35           # pt (~6.6 ft) min total run length
INTERSECT_TOL = 24    # pt (~4.5 ft)
OPEN_MIN, OPEN_MAX = 6, 60   # pt -> gap widths that are openings
EDGE_FT = 4.0         # exterior band distance (ft)
WINDOW_W = 3.5        # ft
WINDOW_PITCH = 7.0    # ft
WINDOW_EDGE = 3.5     # ft from run ends / openings
MIN_WIN_PIECE = 9.0   # ft min piece length to hold a window
WALL_H = 9.0          # ft wall height
DOOR_H = 7.0
WIN_H = 4.5
WIN_SILL = 3.0


def raw_segments(pageno):
    doc = fitz.open(PDF)
    page = doc[pageno]
    X0, X1, Y0, Y1 = REGIONS[pageno]
    segs = []
    for d in page.get_drawings():
        for item in d["items"]:
            if item[0] == "l":
                p0, p1 = item[1], item[2]
                x0, y0, x1, y1 = p0.x, p0.y, p1.x, p1.y
                if not (X0 <= x0 <= X1 and X0 <= x1 <= X1 and Y0 <= y0 <= Y1 and Y0 <= y1 <= Y1):
                    continue
                segs.append((x0, y0, x1, y1))
    return np.array(segs)


def build_runs(pageno):
    A = raw_segments(pageno)
    dx = A[:, 2] - A[:, 0]; dy = A[:, 3] - A[:, 1]
    L = np.hypot(dx, dy)
    runs = []

    def axis(mask, is_h):
        B = A[mask]
        pos = np.round((B[:, 1] if is_h else B[:, 0]) * 2) / 2
        for p in np.unique(pos):
            m = np.abs(pos - p) < 0.01
            sl = sorted(zip(B[m][:, 0], B[m][:, 2])) if is_h else sorted(zip(B[m][:, 1], B[m][:, 3]))
            merged = []
            for a, b in sl:
                if not merged or a > merged[-1][1] + MERGE_GAP:
                    merged.append([a, b])
                else:
                    merged[-1][1] = max(merged[-1][1], b)
            merged = [m for m in merged if m[1] - m[0] >= MINSEG]
            if merged and (merged[-1][1] - merged[0][0]) >= RUNMIN:
                runs.append({"p": p, "pieces": merged, "h": is_h, "extent": (merged[0][0], merged[-1][1])})
    axis((np.abs(dy) <= 0.4) & (L >= 3), True)
    axis((np.abs(dx) <= 0.4) & (L >= 3), False)
    return runs


def drop_isolated(runs, tol=INTERSECT_TOL):
    H = [r for r in runs if r["h"]]
    V = [r for r in runs if not r["h"]]
    keep = set()

    def h_crosses_v(h, v):
        x = v["p"]
        if not (h["extent"][0] - tol <= x <= h["extent"][1] + tol):
            return False
        y = h["p"]
        return v["extent"][0] - tol <= y <= v["extent"][1] + tol

    for h in H:
        for v in V:
            if h_crosses_v(h, v):
                keep.add(id(h)); keep.add(id(v))
    return [r for r in runs if id(r) in keep]


def classify_and_emit(runs, level_bbox):
    bx0, by0, bx1, by1 = level_bbox
    walls, doors, windows = [], [], []

    def is_exterior(r):
        if r["h"]:
            return abs(r["p"] * SCALE - by0) < EDGE_FT or abs(r["p"] * SCALE - by1) < EDGE_FT
        return abs(r["p"] * SCALE - bx0) < EDGE_FT or abs(r["p"] * SCALE - bx1) < EDGE_FT

    def subtract(solids, cuts):
        out = []
        for a, b in solids:
            cur = a
            for c in sorted(cuts, key=lambda c: c["a"]):
                if c["b"] <= cur:
                    continue
                if c["a"] >= b:
                    break
                if c["a"] > cur:
                    out.append([cur, min(c["a"], b)])
                cur = max(cur, c["b"])
                if cur >= b:
                    break
            if cur < b:
                out.append([cur, b])
        return [o for o in out if o[1] - o[0] >= 1.5]

    for r in runs:
        ext = is_exterior(r)
        pieces = sorted(r["pieces"])
        solids = [[a * SCALE, b * SCALE] for a, b in pieces]
        cuts = []
        for i in range(len(pieces) - 1):
            a = pieces[i][1]; b = pieces[i + 1][0]
            gap = (b - a) * SCALE
            if OPEN_MIN <= gap <= OPEN_MAX:
                cuts.append({"a": a * SCALE, "b": b * SCALE, "type": "win" if (ext and gap <= 5.0) else "door"})
        if ext:
            for s in solids:
                if s[1] - s[0] >= MIN_WIN_PIECE:
                    cur = s[0] + WINDOW_EDGE
                    end = s[1] - WINDOW_EDGE
                    while cur + WINDOW_W <= end:
                        cuts.append({"a": cur, "b": cur + WINDOW_W, "type": "win"})
                        cur += WINDOW_PITCH
        cuts.sort(key=lambda c: c["a"])
        merged = []
        for c in cuts:
            if merged and c["a"] < merged[-1]["b"] + 0.01:
                merged[-1]["b"] = max(merged[-1]["b"], c["b"])
            else:
                merged.append(dict(c))
        for c in merged:
            if c["type"] == "win":
                windows.append({"h": r["h"], "p": r["p"] * SCALE, "a": c["a"], "b": c["b"]})
            else:
                doors.append({"h": r["h"], "p": r["p"] * SCALE, "a": c["a"], "b": c["b"]})
        for a, b in subtract(solids, merged):
            if r["h"]:
                walls.append({"x1": a, "y1": r["p"] * SCALE, "x2": b, "y2": r["p"] * SCALE})
            else:
                walls.append({"x1": r["p"] * SCALE, "y1": a, "x2": r["p"] * SCALE, "y2": b})
    return walls, doors, windows


def main():
    data = {"levels": []}
    for pageno, name, lvl in [(0, "Ground Floor", 0), (1, "First Floor", 1)]:
        runs = build_runs(pageno)
        runs = drop_isolated(runs)
        # level bbox over kept runs (in pt -> ft)
        xs = []; ys = []
        for r in runs:
            if r["h"]:
                xs += [r["extent"][0], r["extent"][1]]
                ys += [r["p"]]
            else:
                ys += [r["extent"][0], r["extent"][1]]
                xs += [r["p"]]
        bbox = (min(xs) * SCALE, min(ys) * SCALE, max(xs) * SCALE, max(ys) * SCALE)
        walls, doors, windows = classify_and_emit(runs, bbox)
        labels = extract_labels(pageno)
        data["levels"].append({"name": name, "z": lvl * 9.0, "level": lvl,
                               "walls": walls, "doors": doors, "windows": windows,
                               "labels": labels})
        print(f"{name}: runs={len(runs)} walls={len(walls)} doors={len(doors)} windows={len(windows)} labels={len(labels)}")
    with open("house3.json", "w") as f:
        json.dump(data, f)
    print("written house3.json")


if __name__ == "__main__":
    main()
