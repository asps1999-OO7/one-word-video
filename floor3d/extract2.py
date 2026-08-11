import fitz, numpy as np, json

PDF = "/Users/puneetsaran/Downloads/Hirendra Ji saran Floor Plans Rev 7.pdf"
SCALE = 0.1875
REGIONS = {0: (200, 1110, 150, 800), 1: (200, 1110, 150, 800)}
MERGE_GAP = 0.75   # pt - merge segments closer than this (CAD export noise)
MINSEG = 6         # pt - min solid piece length
OPEN_MIN = 6       # pt (~1.1 ft) - min gap treated as opening
OPEN_MAX = 60      # pt (~11 ft) - max gap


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
    dx = A[:, 2] - A[:, 0]
    dy = A[:, 3] - A[:, 1]
    L = np.hypot(dx, dy)

    def per_axis(mask, is_h):
        B = A[mask]
        pos = np.round((B[:, 1] if is_h else B[:, 0]) * 2) / 2
        runs = []
        for p in np.unique(pos):
            m = np.abs(pos - p) < 0.01
            seglist = sorted(zip(B[m][:, 0], B[m][:, 2])) if is_h else sorted(zip(B[m][:, 1], B[m][:, 3]))
            # merge touching segments
            merged = []
            for a, b in seglist:
                if not merged or a > merged[-1][1] + MERGE_GAP:
                    merged.append([a, b])
                else:
                    merged[-1][1] = max(merged[-1][1], b)
            # drop tiny pieces
            merged = [m for m in merged if m[1] - m[0] >= MINSEG]
            if len(merged) >= 2 and (merged[-1][1] - merged[0][0]) >= 20:
                pieces = [(a, b) for a, b in merged]
                runs.append({"pos": p, "pieces": pieces, "h": is_h})
        return runs

    runs = per_axis((np.abs(dy) <= 0.4) & (L >= 3), True)
    runs += per_axis((np.abs(dx) <= 0.4) & (L >= 3), False)
    return runs


def openings_from_runs(runs):
    out = []
    for r in runs:
        pieces = sorted(r["pieces"])
        for i in range(len(pieces) - 1):
            gap = pieces[i + 1][0] - pieces[i][1]
            if OPEN_MIN <= gap <= OPEN_MAX:
                a = pieces[i][1]
                b = pieces[i + 1][0]
                mid = (a + b) / 2
                if r["h"]:
                    out.append({"x": mid, "y": r["pos"], "w": gap, "h_axis": True})
                else:
                    out.append({"x": r["pos"], "y": mid, "w": gap, "h_axis": False})
    return out


def main():
    data = {"levels": []}
    for pageno, name in [(0, "Ground Floor"), (1, "First Floor")]:
        runs = build_runs(pageno)
        walls = []
        for r in runs:
            for a, b in r["pieces"]:
                if r["h"]:
                    walls.append({"x1": a * SCALE, "y1": r["pos"] * SCALE,
                                  "x2": b * SCALE, "y2": r["pos"] * SCALE})
                else:
                    walls.append({"x1": r["pos"] * SCALE, "y1": a * SCALE,
                                  "x2": r["pos"] * SCALE, "y2": b * SCALE})
        opn = openings_from_runs(runs)
        for o in opn:
            o["x"] *= SCALE
            o["y"] *= SCALE
            o["w"] *= SCALE
        data["levels"].append({"name": name, "z": 0 if pageno == 0 else 10,
                               "walls": walls, "openings": opn})
        print(f"{name}: wall pieces={len(walls)} openings={len(opn)}")
    with open("house2.json", "w") as f:
        json.dump(data, f)
    print("written house2.json")


if __name__ == "__main__":
    main()
