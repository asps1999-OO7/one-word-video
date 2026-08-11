import fitz, numpy as np, json, re, sys

PDF = "/Users/puneetsaran/Downloads/Hirendra Ji saran Floor Plans Rev 7.pdf"
SCALE = 0.1875  # ft per pdf point

REGIONS = {0: (200, 1110, 150, 790), 1: (200, 1110, 150, 790)}
MINLEN = 30  # pt  (~5.6 ft)
GAP = 2.0
CLUSTER = 3.0  # pt  - merge parallel lines this close (hatching/double walls)

ROOM_NAMES = [
    "ENTRY LOBBY", "DRAWING ROOM", "LIVING ROOM", "BEDROOM 1", "BEDROOM 2",
    "BEDROOM 3", "BEDROOM 4", "BEDROOM 5", "A.TOILET", "C.TOILET", "DRESSING",
    "STAIRCASE", "FOYER", "PASSAGE", "CUT OUT", "DINING AREA", "DECK",
    "AMPHITHEATRE", "BASIN", "STORE", "STORE ROOM", "KITCHEN", "UTILITY",
    "KITCHEN GARDEN", "GARDEN", "POOJA", "DOUBLE HEIGHT", "DINING BELOW",
    "BALCONY", "EXTENDED SEATING", "BAY WINDOW", "STUDY ROOM", "BOOK SHELF",
    "STUDY DESK", "PLANTER", "DUCT", "VEHICULAR PARKING", "PEDESTRIAN WALKWAY",
]


def extract_walls(pageno):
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
    A = np.array(segs)
    dx = A[:, 2] - A[:, 0]
    dy = A[:, 3] - A[:, 1]
    L = np.hypot(dx, dy)

    def merge_axis(mask, is_h):
        B = A[mask]
        pos = np.round(B[:, 1] * 2) / 2 if is_h else np.round(B[:, 0] * 2) / 2
        lines = []
        for p in np.unique(pos):
            m = np.abs(pos - p) < 0.01
            seglist = sorted(zip(B[m][:, 0], B[m][:, 2])) if is_h else sorted(zip(B[m][:, 1], B[m][:, 3]))
            merged = []
            for a, b in seglist:
                if not merged or a > merged[-1][1] + GAP:
                    merged.append([a, b])
                else:
                    merged[-1][1] = max(merged[-1][1], b)
            for a, b in merged:
                if b - a >= MINLEN:
                    lines.append((p, a, b))
        return lines

    H = merge_axis((np.abs(dy) <= 0.4) & (L >= 3), True)
    V = merge_axis((np.abs(dx) <= 0.4) & (L >= 3), False)
    doc.close()
    return H, V


def clean_walls(H, V, tol=2.5):
    def drop_hatching(lines, is_h):
        # drop lines that belong to dense families of >=4 near-parallel lines
        # (shaded regions / paving hatching). Keep real double-line walls.
        out = []
        for ln in lines:
            p = ln[0]
            a, b = ln[1], ln[2]
            n = 0
            for o in lines:
                if is_h and abs(o[0] - p) < 5:
                    oa, ob = o[1], o[2]
                elif not is_h and abs(o[0] - p) < 5:
                    oa, ob = o[1], o[2]
                else:
                    continue
                inter = min(b, ob) - max(a, oa)
                if inter > 0.7 * min(b - a, ob - oa):
                    n += 1
            if n < 4:
                out.append(ln)
        return out

    def cluster(lines, is_h):
        groups = []
        for seg in sorted(lines, key=lambda t: t[0]):
            p, a, b = seg
            for g in groups:
                if abs(g["pos"] - p) < CLUSTER:
                    g["ext"][0] = min(g["ext"][0], a)
                    g["ext"][1] = max(g["ext"][1], b)
                    break
            else:
                groups.append({"pos": p, "ext": [a, b]})
        return [(g["pos"], g["ext"][0], g["ext"][1]) for g in groups]

    H = drop_hatching(H, True)
    V = drop_hatching(V, False)
    H = cluster(H, True)
    V = cluster(V, False)
    H = [ln for ln in H if ln[2] - ln[1] >= MINLEN]
    V = [ln for ln in V if ln[2] - ln[1] >= MINLEN]
    return H, V


def extract_labels(pageno):
    doc = fitz.open(PDF)
    page = doc[pageno]
    words = page.get_text("words")
    doc.close()

    # In this CAD export, multi-word labels are VERTICALLY STACKED
    # (e.g. "LIVING" above "ROOM"). Group words whose x-ranges overlap
    # into column stacks, joining only vertically-adjacent words.
    stacks = []
    for w in words:
        x0, y0, x1, y1, text = w[0], w[1], w[2], w[3], w[4]
        best = None
        for s in stacks:
            if x0 <= s["x1"] + 4 and x1 >= s["x0"] - 4:
                if y1 >= s["ymin"] - 8 and y0 <= s["ymax"] + 8:
                    best = s
                    break
        if best is None:
            stacks.append({"x0": x0, "x1": x1, "words": [(text, (y0 + y1) / 2, x0, x1, y0, y1)],
                           "ymin": y0, "ymax": y1})
        else:
            best["x0"] = min(best["x0"], x0)
            best["x1"] = max(best["x1"], x1)
            best["words"].append((text, (y0 + y1) / 2, x0, x1, y0, y1))
            best["ymin"] = min(best["ymin"], y0)
            best["ymax"] = max(best["ymax"], y1)

    out = []
    for s in stacks:
        s["words"].sort(key=lambda t: t[1])
        wset = set(t[0] for t in s["words"])
        for name in sorted(ROOM_NAMES, key=len, reverse=True):
            toks = name.split()
            if all(tok in wset for tok in toks):
                matched = [t for t in s["words"] if t[0] in toks]
                x0 = min(t[2] for t in matched)
                x1 = max(t[3] for t in matched)
                y0 = min(t[4] for t in matched)
                y1 = max(t[5] for t in matched)
                out.append({"name": name, "x": (x0 + x1) / 2 * SCALE,
                            "y": (y0 + y1) / 2 * SCALE})
                break
    return out


def main():
    data = {"levels": []}
    for pageno, lname in [(0, "Ground Floor"), (1, "First Floor")]:
        H, V = extract_walls(pageno)
        H, V = clean_walls(H, V)
        walls = []
        for y, a, b in H:
            walls.append({"x1": a * SCALE, "y1": y * SCALE, "x2": b * SCALE, "y2": y * SCALE})
        for x, a, b in V:
            walls.append({"x1": x * SCALE, "y1": a * SCALE, "x2": x * SCALE, "y2": b * SCALE})
        labels = extract_labels(pageno)
        data["levels"].append({
            "name": lname,
            "level": pageno,
            "z": 0 if pageno == 0 else 10,
            "walls": walls,
            "labels": labels,
        })
        print(f"{lname}: walls={len(walls)} labels={len(labels)}")
    with open("/Users/puneetsaran/AndroidProjects/aivid/floor3d/house.json", "w") as f:
        json.dump(data, f)
    print("written house.json")


if __name__ == "__main__":
    main()
