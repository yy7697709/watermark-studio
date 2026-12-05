# -*- coding: utf-8 -*-
"""watermark_pdf.py —— 给现成 PDF 叠水印（页眉页脚 + 45° 斜纹 + 独立页码）"""
from __future__ import annotations

import argparse
import os

import pymupdf

FONT_FILE = r"C:\Windows\Fonts\simhei.ttf"
NAME = "\u67ab\u67f3\u8046\u9e22"
HEAD_L = "\u7f16\u8f91\uff1a\u67ab\u67f3\u8046\u9e22"
HEAD_R = "QQ\uff1a000000\u3000\u6570\u5b66\u4ea4\u6d41\u7fa4\uff1a000000"
FOOT = "\u5185\u90e8\u5b66\u4e60\u8d44\u6599\uff0c\u4e2a\u4eba\u6574\u7406\u4e0d\u6613\u8bf7\u52ff\u76d7\u5370\uff01"
CONTACT = "QQ 000000\u3000\u6570\u5b66\u4ea4\u6d41\u7fa4 000000"

GRAY_LIGHT = (0.866, 0.866, 0.866)
GRAY_DARK = (0.75, 0.75, 0.75)
GRAY_HDR = (0.66, 0.66, 0.66)


def parse_tiles(spec: str):
    if "x" in spec and "," not in spec:
        r, c = (int(v) for v in spec.lower().split("x"))
        ys = [(i + 0.5) * 100 / r - 6 for i in range(r)]
        xs = [(j + 0.5) * 100 / c - 12 for j in range(c)]
        return [(x, y) for y in ys for x in xs]
    return [tuple(float(v) for v in p.split(",")) for p in spec.split(";") if p.strip()]


def draw_page(page, total, idx, tiles, size, color, contact, page_no, font, fontobj,
              name, contact_text, head_l, head_r, foot):
    W, H = page.rect.width, page.rect.height
    page.insert_font(fontname=font, fontfile=FONT_FILE)
    fs = size * H / 842.0

    for tx, ty in tiles:
        p = pymupdf.Point(W * tx / 100.0, H * ty / 100.0)
        page.insert_text(p, name, fontsize=fs, fontname=font, color=color,
                         morph=(p, pymupdf.Matrix(45)))

    if contact:
        page.insert_text(pymupdf.Point(W / 2 - 105, H * 0.53), contact_text,
                         fontsize=10.5 * H / 842.0, fontname=font, color=color)

    hdr = 8.4 * H / 842.0
    page.insert_text(pymupdf.Point(36, 22), head_l, fontsize=hdr, fontname=font, color=GRAY_HDR)
    rw = fontobj.text_length(head_r, fontsize=hdr)
    page.insert_text(pymupdf.Point(W - 36 - rw, 22), head_r, fontsize=hdr,
                     fontname=font, color=GRAY_HDR)

    page.insert_text(pymupdf.Point(W / 2 - 88, H - 18), foot, fontsize=hdr,
                     fontname=font, color=GRAY_HDR)
    if page_no:
        page.insert_text(pymupdf.Point(W - 46, H - 18), f"{idx} / {total}",
                         fontsize=hdr, fontname=font, color=GRAY_HDR)


def watermark(src: str, dst: str, tiles_spec="4x3", size=34.5, dark=False,
              contact=False, page_no=True, name=None, contact_text=None,
              head_l=None, head_r=None, foot=None, opacity=None):
    doc = pymupdf.open(src)
    font, fontobj = "simhei", pymupdf.Font(fontfile=FONT_FILE)
    tiles = parse_tiles(tiles_spec)

    nm = (name or NAME).strip() or NAME
    ct = contact_text or CONTACT
    hl = head_l or f"\u7f16\u8f91\uff1a{nm}"
    hr = head_r or HEAD_R
    ft = foot or FOOT
    if opacity is not None:
        g = max(0.0, min(1.0, 1.0 - 0.835 * float(opacity)))
        color = (g, g, g)
    else:
        color = GRAY_DARK if dark else GRAY_LIGHT

    for i in range(doc.page_count):
        draw_page(doc[i], doc.page_count, i + 1, tiles, size, color, contact, page_no,
                  font, fontobj, nm, ct, hl, hr, ft)
    doc.subset_fonts()
    doc.save(dst, deflate=True, garbage=3)
    doc.close()
    return os.path.getsize(dst) // 1024, pymupdf.open(dst).page_count


def main() -> None:
    ap = argparse.ArgumentParser(description="给 PDF 叠水印")
    ap.add_argument("src")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--tiles", default="4x3")
    ap.add_argument("--size", type=float, default=34.5)
    ap.add_argument("--dark", action="store_true")
    ap.add_argument("--contact", action="store_true")
    ap.add_argument("--no-page-number", action="store_true")
    ap.add_argument("--name", default=None, help="斜纹大字，默认 作者名")
    ap.add_argument("--contact", dest="contact_text", default=None, help="中间联系行文案")
    ap.add_argument("--head-left", default=None)
    ap.add_argument("--head-right", default=None)
    ap.add_argument("--foot", default=None)
    ap.add_argument("--opacity", type=float, default=None, help="0-1，例如 0.14；不给就按 --dark 走老档")
    a = ap.parse_args()
    out = a.out or os.path.splitext(a.src)[0] + "_\u6c34\u5370\u7248.pdf"
    kb, pages = watermark(a.src, out, a.tiles, a.size, a.dark, a.contact, not a.no_page_number,
                          name=a.name, contact_text=a.contact_text, head_l=a.head_left,
                          head_r=a.head_right, foot=a.foot, opacity=a.opacity)
    print(f"{a.src} -> {out}  {pages} pages {kb} KB")


if __name__ == "__main__":
    main()