"""Pixel versions of the Landnám mark and wordmark, as crisp SVG (rects), from the same shapes as before."""
import io, os, sys
import numpy as np, cairosvg
from PIL import Image
from scipy.ndimage import label
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
GOLD = "#e8b45a"
LOGO = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><circle cx="16" cy="16" r="11.5" fill="none" '
        'stroke="#e8b45a" stroke-width="2"/><path d="M5.6 20.5 Q11 13.5 16 18 T26.4 17.5 A11.5 11.5 0 0 1 5.6 20.5Z" '
        'fill="#e8b45a"/><circle cx="20.5" cy="10.5" r="2.3" fill="#e8b45a"/></svg>')


def logo_mask(n, thr=90):
    png = cairosvg.svg2png(bytestring=LOGO.encode(), output_width=n, output_height=n)
    m = np.array(Image.open(io.BytesIO(png)).convert("RGBA"))[..., 3] > thr
    lab, k = label(~m)
    for i in range(1, k + 1):
        if (lab == i).sum() < max(3, n // 7):
            m[lab == i] = True
    return m


G = {
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "M": ["10001", "11011", "10101", "10001", "10001", "10001", "10001"],
}


def word_mask(s="LANDNÁM"):
    cols = []
    for ch in s:
        rows = (["00010", "00100"] + G["A"]) if ch == "Á" else (["00000"] * 2 + G[ch])
        cols += [np.array([[c == "1" for c in r] for r in rows]), np.zeros((9, 1), bool)]
    return np.hstack(cols[:-1])


def svg(mask, color=GOLD, height=None, label=None):
    h, w = mask.shape
    rects = []
    for y in range(h):  # one rect per run of lit pixels in a row
        x = 0
        while x < w:
            if mask[y, x]:
                x0 = x
                while x < w and mask[y, x]:
                    x += 1
                rects.append(f'<rect x="{x0}" y="{y}" width="{x - x0}" height="1"/>')
            else:
                x += 1
    size = f' height="{height}" width="{round(height * w / h, 2)}"' if height else ""
    aria = f' role="img" aria-label="{label}"' if label else ' aria-hidden="true"'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}"{size} shape-rendering="crispEdges"'
            f' fill="{color}"{aria}>{"".join(rects)}</svg>')


if __name__ == "__main__":
    for n in (14, 16, 18):
        m = logo_mask(n)
        print(n)
        print("\n".join("".join("#" if v else "." for v in row) for row in m))

MARK = ["......####......",
        "....##....##....",
        "...#........#...",
        "..#..........#..",
        ".#.......##...#.",
        ".#.......##...#.",
        "#..............#",
        "#..............#",
        "#...####.......#",
        "#.#######.....##",
        "###########..###",
        ".##############.",
        "..############..",
        "...##########...",
        "....########....",
        "......####......"]


def mark():
    return np.array([[c == "#" for c in r] for r in MARK])
