# -*- coding: utf-8 -*-
"""
干净 HTML 源 → 矢量 PDF → 300 DPI 栅格 → Pillow 画水印层 → alpha_composite 烧进像素 → JPEG(90) 打包 PDF。
水印是“平行行”结构：先在大画布上排好每行文字，再整体旋转 -45°，行与行天然不重叠，
「作者名」大字行和「QQ/群号」行分开，不会互相盖住。无密码、无权限限制。
"""
import io
import os
import re
import subprocess

import pymupdf
from PIL import Image, ImageDraw, ImageFont

NODE = r"C:\Users\yy\.dsh\dsh-runtimes\dsh-primary-runtime\node\bin\node.exe"
NODE = r"C:\Users\yy\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe"
CDP = r"D:\software\ai\work\水印\tools\render_cdp.js"
TMP = r"C:\Users\yy\AppData\Local\Temp\wm_page"
SIMHEI = r"C:\Windows\Fonts\simhei.ttf"
VENDOR = r"D:\software\ai\work\水印\vendor\tex-svg.js"

DPI, QUALITY = 300, 90
ANGLE = -45

NAME_ROW = "作者名"
CONTACT_ROW = "QQ 000000　数学交流群 000000"
HEAD_L = "编辑：作者名"
HEAD_R = "QQ：000000　数学交流群：000000"
FOOT = "内部学习资料，个人整理不易请勿盗印！"

NAME_FILL = (40, 40, 40, 72)      # ≈28% -> 合成约 #C3C3C3
TAG_FILL = (40, 40, 40, 78)       # 联系行稍深，保证一眼能读
HDR_FILL = (50, 50, 50, 92)       # ≈36% -> 合成约 #B5B5B5

NAME_SIZE, NAME_PITCH = 158, 1650  # 大字行：字号 / 行距（再稀疏）
NAME_GAP = 700                     # 同一行内两处「作者名」的间隔
TAG_SIZE = 64                      # 中间那条 QQ / 群号的字号

# 离线渲染补丁：把 \boldsymbol 提前定义成加粗正体，避免 MathJax 去同目录找
# input/tex/extensions/boldsymbol.js（本地没有该文件 → 404 → 整页公式不排版）
BOLD_SHIM = r"""<script>
(function () {
  var cfg = window.MathJax = window.MathJax || {};
  var tex = cfg.tex = cfg.tex || {};
  tex.macros = tex.macros || {};
  if (!tex.macros.boldsymbol) tex.macros.boldsymbol = ['{\\mathbf{#1}}', 1];
})();
</script>
"""


def prepare_clean_html(src, out_html):
    html = open(src, encoding="utf-8").read()
    html = re.sub(r'(<script[^>]*mathjax[^>]*?src=")[^"]+(")',
                  r"\1tex-svg.js\2", html, flags=re.I)
    if "tex-svg.js" not in html:
        # 这份源文件用的是「内联 cdns 数组 + tryNext」，没有可直接改 src 的 script 标签
        html, n = re.subn(r"'https?://[^']*tex-svg\.js'", "'tex-svg.js'", html, count=1)
        assert n == 1, "MathJax 加载器替换失败"
    if "\\boldsymbol" in html:
        # tex-svg.js 不带 boldsymbol 扩展，file:// 下 autoload 404 会让整页公式不排版
        html = html.replace("</head>", BOLD_SHIM + "</head>", 1)
    open(out_html, "w", encoding="utf-8").write(html)


def render_clean(html_path, pdf_path, port):
    r = subprocess.run([NODE, CDP, html_path, pdf_path, str(port)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if not os.path.exists(pdf_path):
        raise RuntimeError("渲染失败: " + (r.stdout or "") + (r.stderr or ""))


def build_canvas(W, H):
    """只排「作者名」平行行，整体旋转 -45°。QQ/群号单独放页面中间，保证完整不被裁。"""
    side = int((W + H) / 1.4142) + 260
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    d = ImageDraw.Draw(canvas)
    f_name = ImageFont.truetype(SIMHEI, NAME_SIZE)

    y, row = 30, 0
    while y < side:
        txt, font, gap = NAME_ROW, f_name, NAME_GAP
        tw = d.textlength(txt, font=font)
        x = -170 + (row % 2) * 140
        while x < side:
            d.text((x, y), txt, font=font, fill=NAME_FILL)
            x += tw + gap
        y += NAME_PITCH
        row += 1
    return canvas.rotate(ANGLE, expand=True, resample=Image.BICUBIC)


def contact_tile():
    """QQ + 群号：单独一块，旋转 -45°，整块落在页面正中，不会被页边裁切。"""
    f = ImageFont.truetype(SIMHEI, TAG_SIZE)
    txt = CONTACT_ROW
    bbox = f.getbbox(txt)
    w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    img = Image.new("RGBA", (w + 16, h + 16), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((8 - bbox[0], 8 - bbox[1]), txt, font=f, fill=TAG_FILL)
    return img  # 水平摆放，完整可读


def compose(base, canvas, c_tile, font_hdr, page_no, total):
    W, H = base.size
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    layer.alpha_composite(canvas, dest=((W - canvas.width) // 2, (H - canvas.height) // 2))

    # QQ / 群号放在页面中间带，左右居中，完整可读
    for fy in (0.50,):
        layer.alpha_composite(c_tile, dest=(int(W / 2 - c_tile.width / 2),
                                            int(H * fy - c_tile.height / 2)))

    # 页眉页脚带清空，保证两行固定信息不被斜纹穿过
    d0 = ImageDraw.Draw(layer)
    d0.rectangle([0, 0, W, int(H * 0.052)], fill=(0, 0, 0, 0))
    d0.rectangle([0, int(H * 0.952), W, H], fill=(0, 0, 0, 0))

    d = ImageDraw.Draw(layer)
    mx = int(W * 0.055)
    d.text((mx, int(H * 0.030)), HEAD_L, font=font_hdr, fill=HDR_FILL)
    rw = d.textlength(HEAD_R, font=font_hdr)
    d.text((W - mx - rw, int(H * 0.030)), HEAD_R, font=font_hdr, fill=HDR_FILL)
    d.text((W / 2, H - int(H * 0.033)), FOOT, font=font_hdr, fill=HDR_FILL, anchor="mm")
    d.text((W - mx, H - int(H * 0.033)), f"{page_no} / {total}",
           font=font_hdr, fill=HDR_FILL, anchor="rm")
    return Image.alpha_composite(base, layer).convert("RGB")


def process(src_html, out_pdf, port, tag):
    os.makedirs(TMP, exist_ok=True)
    if not os.path.exists(os.path.join(TMP, "tex-svg.js")):
        import shutil
        shutil.copy(VENDOR, os.path.join(TMP, "tex-svg.js"))

    clean_html = os.path.join(TMP, f"clean_{tag}.html")
    clean_pdf = os.path.join(TMP, f"clean_{tag}.pdf")
    prepare_clean_html(src_html, clean_html)
    render_clean(clean_html, clean_pdf, port)

    doc = pymupdf.open(clean_pdf)
    total = doc.page_count
    r0 = doc[0].rect
    W0, H0 = int(r0.width * DPI / 72), int(r0.height * DPI / 72)
    canvas = build_canvas(W0, H0)
    c_tile = contact_tile()
    font_hdr = ImageFont.truetype(SIMHEI, 38)
    print(f"  {tag} 画布 {canvas.size} 页面 {W0}x{H0} 联系块 {c_tile.size}", flush=True)

    pages = []
    for i in range(total):
        page = doc[i]
        pix = page.get_pixmap(dpi=DPI, colorspace=pymupdf.csRGB, alpha=False)
        base = Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("RGBA")
        merged = compose(base, canvas, c_tile, font_hdr, i + 1, total)

        buf = io.BytesIO()
        merged.save(buf, "JPEG", quality=QUALITY, subsampling=0, optimize=True)
        pages.append((buf.getvalue(), page.rect))
        print(f"  {tag} p{i+1}/{total} jpeg={len(buf.getvalue())//1024}KB", flush=True)

    out = pymupdf.open()
    for jpg, rect in pages:
        p = out.new_page(width=rect.width, height=rect.height)
        p.insert_image(p.rect, stream=jpg)
    out.save(out_pdf, deflate=True, garbage=3)
    out.close()
    doc.close()
    print(f"{tag} -> {out_pdf}  {os.path.getsize(out_pdf)//1024} KB  pages={total}", flush=True)


if __name__ == "__main__":
    JOBS = [
        (r"D:\software\ai\work\水印\Math_Review_Adjusted.html",
         r"D:\software\ai\work\水印\Final_For_Print_数学分析.pdf", 9361, "math"),
        (r"D:\software\ai\work\水印\Higher_Algebra_Proof_Review.html",
         r"D:\software\ai\work\水印\Final_For_Print_高等代数.pdf", 9362, "alg"),
        (r"D:\software\ai\work\水印\Analytic_Geometry_Midterm_Problems.html",
         r"D:\software\ai\work\水印\Final_For_Print_解析几何.pdf", 9363, "geo"),
    ]
    only = os.environ.get("PRINT_ONLY")          # 只跑某一份：PRINT_ONLY=geo
    if only:
        JOBS = [j for j in JOBS if j[3] == only]
    for src, dst, port, tag in JOBS:
        process(src, dst, port, tag)
