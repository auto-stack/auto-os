#!/usr/bin/env python3
"""Offline LVGL v9.2.2 Noto Sans CJK SC font subsetter for AutoOS Tab5.

Scans one or more `.at` sources (recursively following `// @include "..."`),
collects all unique non-ASCII codepoints (Chinese characters, CJK punctuation,
symbols like ° ℃ ℉), rasterizes them at 4-bit anti-aliased alpha using local
Noto Sans CJK SC Medium, and emits a freestanding C11 LVGL v9 font file
(`lv_font_cjk_{14,16,24,32}`) with `.fallback = &lv_font_montserrat_{14,16,24,32}`
so Latin ASCII and all FontAwesome/Keyboard icons remain built-in with zero duplication.
"""
import argparse
import re
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

DEFAULT_FONT_PATHS = [
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc", 2),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 2),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 2),
    ("/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf", 0),
]

# Match line_height & base_line of lv_font_montserrat_{14,16,24,32} for seamless mixed-script alignment.
SIZE_METRICS = {
    14: (16, 3),
    16: (18, 3),
    24: (28, 5),
    32: (37, 7),
}

INCLUDE_RE = re.compile(r'^\s*//\s*@include\s+"([^"]+)"\s*$')


def read_with_includes(path: Path, seen: set[Path]) -> str:
    path = path.resolve()
    if path in seen:
        return ""
    seen.add(path)
    raw = path.read_text(encoding="utf-8")
    out = [raw]
    for line in raw.splitlines():
        m = INCLUDE_RE.match(line)
        if m:
            inc = (path.parent / m.group(1)).resolve()
            if inc.is_file():
                out.append(read_with_includes(inc, seen))
    return "\n".join(out)


def collect_codepoints(sources: list[Path], extra: str) -> list[int]:
    chars: set[int] = set()
    seen: set[Path] = set()
    # Skip symbols that a2lvgl remaps to LV_SYMBOL_* / ASCII so we don't waste glyphs.
    remapped = {ord(c) for c in "✓✔×–—…•●▶⏸"}
    for src in sources:
        text = read_with_includes(src, seen)
        for ch in text:
            cp = ord(ch)
            if cp >= 0x80 and cp not in remapped and not (0xE000 <= cp <= 0xF8FF):
                chars.add(cp)
    for ch in extra:
        cp = ord(ch)
        if cp >= 0x80 and cp not in remapped:
            chars.add(cp)
    return sorted(chars)


def find_font(override: str | None, index_override: int | None) -> tuple[str, int]:
    if override:
        return override, (index_override if index_override is not None else 0)
    for fpath, fidx in DEFAULT_FONT_PATHS:
        if Path(fpath).is_file():
            return fpath, fidx
    raise SystemExit("No local CJK TrueType/OpenType font found")


def rasterize_glyph(font: ImageFont.FreeTypeFont, ch: str) -> tuple[bytes, int, int, int, int, int]:
    """Return (packed_4bpp_bytes, adv_w_fp4, box_w, box_h, ofs_x, ofs_y)."""
    adv_px = font.getlength(ch)
    adv_w = max(1, min(4095, int(round(adv_px * 16.0))))
    bbox = font.getbbox(ch, anchor="ls")
    if not bbox:
        return b"", adv_w, 0, 0, 0, 0
    left, top, right, bottom = bbox
    box_w = max(0, right - left)
    box_h = max(0, bottom - top)
    if box_w == 0 or box_h == 0:
        return b"", adv_w, 0, 0, 0, 0

    img = Image.new("L", (box_w, box_h), 0)
    draw = ImageDraw.Draw(img)
    draw.text((-left, -top), ch, font=font, fill=255, anchor="ls")
    pixels = list(img.getdata())

    # Pack 4-bit alpha nibbles continuously across rows (matches lv_font_get_bitmap_fmt_txt).
    packed = bytearray()
    for i in range(0, len(pixels), 2):
        hi = min(15, (pixels[i] + 8) // 17)
        lo = min(15, (pixels[i + 1] + 8) // 17) if (i + 1) < len(pixels) else 0
        packed.append((hi << 4) | lo)

    ofs_x = max(-128, min(127, left))
    ofs_y = max(-128, min(127, -bottom))
    return bytes(packed), adv_w, box_w, box_h, ofs_x, ofs_y


def split_cmap_blocks(codepoints: list[int]) -> list[list[int]]:
    blocks: list[list[int]] = []
    cur: list[int] = []
    for cp in codepoints:
        if not cur or (cp - cur[0]) <= 60000:
            cur.append(cp)
        else:
            blocks.append(cur)
            cur = [cp]
    if cur:
        blocks.append(cur)
    return blocks


def emit_font_size(prefix: str, size: int, font_path: str, font_idx: int, codepoints: list[int]) -> tuple[str, int]:
    sym = f"{prefix}_{size}"
    fallback = f"lv_font_montserrat_{size}"
    line_h, base_line = SIZE_METRICS[size]
    # Scale CJK pixel height slightly (~92%) so visual weight balances Montserrat Latin cleanly.
    font = ImageFont.truetype(font_path, size, index=font_idx)

    bitmap = bytearray()
    dscs = [(0, 0, 0, 0, 0, 0)]  # gid 0 reserved
    for cp in codepoints:
        data, adv_w, bw, bh, ox, oy = rasterize_glyph(font, chr(cp))
        bidx = len(bitmap)
        bitmap.extend(data)
        dscs.append((bidx, adv_w, bw, bh, ox, oy))

    if len(bitmap) == 0:
        bitmap.append(0)

    blocks = split_cmap_blocks(codepoints)
    lines: list[str] = []
    lines.append(f"/* === {sym}: {len(codepoints)} CJK glyphs, {len(bitmap)} B bitmap === */")
    lines.append(f"static const uint8_t {sym}_bitmap[{len(bitmap)}] = {{")
    for i in range(0, len(bitmap), 16):
        chunk = ", ".join(f"0x{b:02x}" for b in bitmap[i:i + 16])
        lines.append(f"    {chunk},")
    lines.append("};\n")

    lines.append(f"static const lv_font_fmt_txt_glyph_dsc_t {sym}_glyph_dsc[{len(dscs)}] = {{")
    for bidx, adv_w, bw, bh, ox, oy in dscs:
        lines.append(
            f"    {{.bitmap_index = {bidx}u, .adv_w = {adv_w}u, .box_w = {bw}u, .box_h = {bh}u, .ofs_x = {ox}, .ofs_y = {oy}}},"
        )
    lines.append("};\n")

    cmap_entries = []
    gid_cursor = 1
    for bi, blk in enumerate(blocks):
        rstart = blk[0]
        rlen = blk[-1] - rstart + 1
        ulist = f"{sym}_ulist_{bi}"
        lines.append(f"static const uint16_t {ulist}[{len(blk)}] = {{")
        for i in range(0, len(blk), 12):
            chunk = ", ".join(f"{cp - rstart}u" for cp in blk[i:i + 12])
            lines.append(f"    {chunk},")
        lines.append("};\n")
        cmap_entries.append((rstart, rlen, gid_cursor, ulist, len(blk)))
        gid_cursor += len(blk)

    if cmap_entries:
        lines.append(f"static const lv_font_fmt_txt_cmap_t {sym}_cmaps[{len(cmap_entries)}] = {{")
        for rstart, rlen, gid_start, ulist, llen in cmap_entries:
            lines.append(
                f"    {{.range_start = {rstart}u, .range_length = {rlen}u, .glyph_id_start = {gid_start}u, "
                f".unicode_list = {ulist}, .glyph_id_ofs_list = NULL, .list_length = {llen}u, "
                f".type = LV_FONT_FMT_TXT_CMAP_SPARSE_TINY}},"
            )
        lines.append("};\n")
        cmaps_ref = f"{sym}_cmaps"
    else:
        cmaps_ref = "NULL"

    lines.append(f"static const lv_font_fmt_txt_dsc_t {sym}_dsc = {{")
    lines.append(f"    .glyph_bitmap = {sym}_bitmap,")
    lines.append(f"    .glyph_dsc = {sym}_glyph_dsc,")
    lines.append(f"    .cmaps = {cmaps_ref},")
    lines.append("    .kern_dsc = NULL,")
    lines.append("    .kern_scale = 0,")
    lines.append(f"    .cmap_num = {len(cmap_entries)}u,")
    lines.append("    .bpp = 4u,")
    lines.append("    .kern_classes = 0u,")
    lines.append("    .bitmap_format = 0u,")
    lines.append("};\n")

    lines.append(f"const lv_font_t {sym} = {{")
    lines.append("    .get_glyph_dsc = lv_font_get_glyph_dsc_fmt_txt,")
    lines.append("    .get_glyph_bitmap = lv_font_get_bitmap_fmt_txt,")
    lines.append("    .release_glyph = NULL,")
    lines.append(f"    .line_height = {line_h},")
    lines.append(f"    .base_line = {base_line},")
    lines.append("    .subpx = LV_FONT_SUBPX_NONE,")
    lines.append("    .kerning = LV_FONT_KERNING_NORMAL,")
    lines.append("    .underline_position = -1,")
    lines.append("    .underline_thickness = 1,")
    lines.append(f"    .dsc = &{sym}_dsc,")
    lines.append(f"    .fallback = &{fallback},")
    lines.append("    .user_data = NULL,")
    lines.append("};\n")

    return "\n".join(lines), len(bitmap)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sources", nargs="+", type=Path, required=True, help="AutoUI .at source files")
    ap.add_argument("--out-c", type=Path, required=True, help="Output C file path")
    ap.add_argument("--prefix", default="lv_font_cjk", help="LVGL font symbol prefix")
    ap.add_argument("--sizes", default="14,16,24,32", help="Comma-separated pixel sizes")
    ap.add_argument("--font", default=None, help="Optional TTF/TTC path override")
    ap.add_argument("--font-index", type=int, default=None, help="Optional TTC face index")
    ap.add_argument("--extra", default="°℃℉，。！？：（）【】·", help="Extra symbols to include")
    args = ap.parse_args()

    font_path, font_idx = find_font(args.font, args.font_index)
    cps = collect_codepoints(args.sources, args.extra)
    sizes = [int(s.strip()) for s in args.sizes.split(",") if s.strip()]

    parts = [
        "/* AUTO-GENERATED by gen_cjk_font.py (Noto Sans CJK SC 4-bpp subset) -- DO NOT EDIT. */",
        "#include \"lvgl.h\"",
        "#include <stddef.h>",
        "#include <stdint.h>",
        "",
    ]
    total_bytes = 0
    for sz in sizes:
        code, nbytes = emit_font_size(args.prefix, sz, font_path, font_idx, cps)
        parts.append(code)
        total_bytes += nbytes

    args.out_c.parent.mkdir(parents=True, exist_ok=True)
    args.out_c.write_text("\n".join(parts) + "\n", encoding="utf-8")
    print(
        f"GEN_CJK_FONT_OK glyphs={len(cps)} sizes={sizes} bitmap_bytes={total_bytes} "
        f"font={Path(font_path).name}#{font_idx} out={args.out_c}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
