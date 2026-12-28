"""Slice and save the 18 plushie character portraits into dist/characters/<id>.webp (418x418 RGBA).

Uses connected-component island extraction on the 4x4 sheet so ears/tails are never clipped
and neighboring characters (or the red X mark) never bleed into adjacent crops.
"""

from __future__ import annotations

from collections import deque
from pathlib import Path
from shutil import copy2

from PIL import Image, ImageFilter

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "dist" / "characters"
SOURCES_DIR = REPO_ROOT / "assets" / "characters" / "sources"

UPLOAD_DIR = Path("/home/antigravity/upload/b4643539-ea6c-44bf-bc0a-17112abc355d")
GRID_SRC = UPLOAD_DIR / "photo-20261228-151956-ztfggc.jpg"
OWL_SRC = UPLOAD_DIR / "photo-20261228-151956-0spguo.jpg"
PAIR_SRC = UPLOAD_DIR / "photo-20261228-151956-sd5u32.jpg"

# 4x4 grid mapping (row, col) -> character id; (2, 2) is crossed out and replaced by OWL_SRC.
GRID_MAP: dict[tuple[int, int], str] = {
    (0, 0): "dodo",    # Blue Elephant
    (0, 1): "bambo",   # Panda
    (0, 2): "koko",    # Koala
    (0, 3): "otto",    # Brown Otter
    (1, 0): "spiky",   # Hedgehog
    (1, 1): "rocky",   # Raccoon
    (1, 2): "bambi",   # Fawn / Deer
    (1, 3): "tigo",    # Orange Tiger
    (2, 0): "puffy",   # Pink Piglet
    (2, 1): "wally",   # Blue Whale
    # (2, 2) skipped — brown owl crossed out with red X
    (2, 3): "momo",    # Brown Monkey
    (3, 0): "lolo",    # Cream Llama
    (3, 1): "shelly",  # Green Turtle
    (3, 2): "corgi",   # Orange & White Corgi
    (3, 3): "hippo",   # Lavender Hippo
}


def remove_white_background(img: Image.Image, threshold: int = 242) -> Image.Image:
    """Flood-fill outer near-white background to transparent RGBA with soft edge anti-aliasing."""
    rgba = img.convert("RGBA")
    w, h = rgba.size
    px = rgba.load()
    visited = [[False] * w for _ in range(h)]
    q: deque[tuple[int, int]] = deque()

    def is_bg(r: int, g: int, b: int) -> bool:
        return r >= threshold and g >= threshold and b >= threshold

    for x in range(w):
        for y in (0, h - 1):
            r, g, b, _ = px[x, y]
            if is_bg(r, g, b) and not visited[y][x]:
                visited[y][x] = True
                q.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            r, g, b, _ = px[x, y]
            if is_bg(r, g, b) and not visited[y][x]:
                visited[y][x] = True
                q.append((x, y))

    while q:
        cx, cy = q.popleft()
        px[cx, cy] = (255, 255, 255, 0)
        for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
            if 0 <= nx < w and 0 <= ny < h and not visited[ny][nx]:
                r, g, b, _ = px[nx, ny]
                if is_bg(r, g, b):
                    visited[ny][nx] = True
                    q.append((nx, ny))

    alpha = rgba.split()[3].filter(ImageFilter.GaussianBlur(radius=0.6))
    rgba.putalpha(alpha)
    return rgba


def extract_largest_island(img: Image.Image, threshold: int = 240) -> Image.Image:
    """Keep only the single largest connected non-white component (eliminates neighbor/red-X bleed)."""
    rgba = remove_white_background(img, threshold=threshold)
    w, h = rgba.size
    px = rgba.load()
    visited = [[False] * w for _ in range(h)]
    best_pixels: list[tuple[int, int]] = []

    for y in range(h):
        for x in range(w):
            if visited[y][x] or px[x, y][3] < 24:
                continue
            comp: list[tuple[int, int]] = []
            q: deque[tuple[int, int]] = deque([(x, y)])
            visited[y][x] = True
            while q:
                cx, cy = q.popleft()
                comp.append((cx, cy))
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if 0 <= nx < w and 0 <= ny < h and not visited[ny][nx] and px[nx, ny][3] >= 24:
                        visited[ny][nx] = True
                        q.append((nx, ny))
            if len(comp) > len(best_pixels):
                best_pixels = comp

    out = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    out_px = out.load()
    for x, y in best_pixels:
        out_px[x, y] = px[x, y]
    return out


def frame_square(clean: Image.Image, size: int = 418, pad_ratio: float = 0.08) -> Image.Image:
    """Crop tightly to alpha bbox, preserve aspect ratio, and center on a square RGBA canvas."""
    bbox = clean.getbbox()
    if bbox:
        clean = clean.crop(bbox)
    cw, ch = clean.size
    inner = int(size * (1.0 - 2 * pad_ratio))
    scale = min(inner / max(1, cw), inner / max(1, ch))
    nw = max(1, int(round(cw * scale)))
    nh = max(1, int(round(ch * scale)))
    resized = clean.resize((nw, nh), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    canvas.paste(resized, ((size - nw) // 2, (size - nh) // 2), resized)
    return canvas


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    SOURCES_DIR.mkdir(parents=True, exist_ok=True)

    for src, dst_name in (
        (GRID_SRC, "sheet_grid_16.jpg"),
        (OWL_SRC, "sheet_owl.jpg"),
        (PAIR_SRC, "sheet_cat_husky.jpg"),
    ):
        dst = SOURCES_DIR / dst_name
        if src.exists():
            copy2(src, dst)

    grid_img = Image.open(SOURCES_DIR / "sheet_grid_16.jpg").convert("RGB")
    gw, gh = grid_img.size

    # Use generous overlapping windows around each cell center, then keep only the main plushie island.
    # For row 3 (bottom row), start slightly higher (y=720) so tall ears (llama/corgi/hippo) are never clipped.
    row_bounds = [(0, 265), (240, 515), (485, 755), (725, gh)]
    col_bounds = [(0, 275), (245, 520), (495, 765), (745, gw)]

    saved: list[str] = []
    for (row, col), char_id in GRID_MAP.items():
        x0, x1 = col_bounds[col]
        y0, y1 = row_bounds[row]
        crop = grid_img.crop((x0, y0, x1, y1))
        # For bambi (1, 2), mask out the bottom-right corner tip of the red X before island extraction
        if char_id == "bambi":
            crop_px = crop.load()
            cw, ch = crop.size
            for y in range(ch - 45, ch):
                for x in range(cw - 45, cw):
                    r, g, b = crop_px[x, y]
                    if r > 170 and g < 110 and b < 110:
                        crop_px[x, y] = (255, 255, 255)
        island = extract_largest_island(crop)
        portrait = frame_square(island)
        portrait.save(OUT_DIR / f"{char_id}.webp", format="WEBP", quality=92, method=4)
        saved.append(char_id)

    owl_img = Image.open(SOURCES_DIR / "sheet_owl.jpg").convert("RGB")
    frame_square(extract_largest_island(owl_img)).save(
        OUT_DIR / "noor.webp", format="WEBP", quality=92, method=4
    )
    saved.append("noor")

    pair_img = Image.open(SOURCES_DIR / "sheet_cat_husky.jpg").convert("RGB")
    pw, ph = pair_img.size
    mid = pw // 2
    frame_square(extract_largest_island(pair_img.crop((0, 0, mid - 4, ph)))).save(
        OUT_DIR / "mishi.webp", format="WEBP", quality=92, method=4
    )
    frame_square(extract_largest_island(pair_img.crop((mid + 4, 0, pw, ph)))).save(
        OUT_DIR / "husky.webp", format="WEBP", quality=92, method=4
    )
    saved.extend(["mishi", "husky"])

    print(f"Saved {len(saved)} clean character portraits -> {OUT_DIR}")


if __name__ == "__main__":
    main()
