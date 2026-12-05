# -*- coding: utf-8 -*-
"""把水印注入 HTML 源文件，输出可直接打印成 PDF 的新页面。"""
import random
import re
import io
import os

SRC = r"D:\software\ai\work\水印\Analytic_Geometry_Midterm_Problems.html"
DST = r"D:\software\ai\work\水印\Analytic_Geometry_Midterm_Problems_水印版.html"
TMP = r"C:\Users\yy\AppData\Local\Temp\wm_page\page.html"

rng = random.Random(20261030)

html = open(SRC, encoding="utf-8").read()

# 1) 让可用的 CDN 排在最前（unpkg/cdnjs 在部分网络下超时）
html = html.replace(
    """  var cdns = [
    'https://unpkg.com/mathjax@3/es5/tex-svg.js',
    'https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-svg.js',
    'https://cdnjs.cloudflare.com/ajax/libs/mathjax/3.2.2/es5/tex-svg.js'
  ];""",
    """  var cdns = [
    'https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-svg.js',
    'https://unpkg.com/mathjax@3/es5/tex-svg.js',
    'https://cdnjs.cloudflare.com/ajax/libs/mathjax/3.2.2/es5/tex-svg.js'
  ];""",
)

WM_CSS = r"""
/* ================= 水印层（仅打印时生效） ================= */
/* @page：纸张与页边距；并声明页眉页脚（margin box 语法）。
   注意：Chromium 打印引擎不实现 @page margin box，下面这组 page-header/footer
   由打印流程通过 Chrome 的 headerTemplate/footerTemplate 渲染到同一条页边距里。 */
@page{
  size:A4;
  margin:16mm 18mm 15mm;
  @top-left{ content:"编辑：作者名"; font-size:9pt; color:#a9a9a9; }
  @top-right{ content:"QQ：000000　数学交流群：000000"; font-size:9pt; color:#a9a9a9; }
  @bottom-center{ content:"内部学习资料，个人整理不易请勿盗印！"; font-size:9pt; color:#a9a9a9; }
}

@media print{
  /* 关键：body 背景要“传播到画布”，不能在 body 上再画一层白底，
     否则会把 z-index:-1 的水印整层盖住 */
  body{background:#fff !important;}
  .page{background:transparent !important;}      /* 让固定水印层透出来 */
  .page,.group{zoom:%ZOOM%;}                     /* 抵消 MathJax 版本差异带来的高度膨胀 */

  /* 斜跨大字：fixed + rotate(-45deg) + z-index:-1 + opacity:.1，铺满整页 */
  .wm-layer{
    position:fixed; left:0; top:0; right:0; bottom:0;
    z-index:-1; opacity:.16; pointer-events:none; overflow:hidden;
  }
  .wm-big{
    position:absolute; display:block; white-space:nowrap;
    transform:rotate(-45deg);
    font-family:"Source Han Serif SC","Songti SC","SimSun",Georgia,serif;
    font-size:46px; line-height:1; letter-spacing:.06em;
    color:#2a2a2a; font-weight:700;
  }
}
@media screen{
  .wm-layer{display:none;}
}
""".replace("%ZOOM%", os.environ.get("WM_ZOOM", "1"))

WM_HTML = """
<!-- 水印层：斜跨大字（铺满整页，fixed 随每一页重复） -->
<div class="wm-layer" aria-hidden="true">
  <span class="wm-big" style="left:-2%; top:2%">作者名</span>
  <span class="wm-big" style="left:30%; top:1%">作者名</span>
  <span class="wm-big" style="left:64%; top:4%">作者名</span>
  <span class="wm-big" style="left:2%;  top:26%">作者名</span>
  <span class="wm-big" style="left:38%; top:29%">作者名</span>
  <span class="wm-big" style="left:72%; top:31%">作者名</span>
  <span class="wm-big" style="left:6%;  top:53%">作者名</span>
  <span class="wm-big" style="left:40%; top:56%">作者名</span>
  <span class="wm-big" style="left:74%; top:59%">作者名</span>
  <span class="wm-big" style="left:12%; top:79%">作者名</span>
  <span class="wm-big" style="left:46%; top:82%">作者名</span>
  <span class="wm-big" style="left:78%; top:85%">作者名</span>
</div>
"""

assert html.count("</style>") == 1
html = html.replace("</style>", WM_CSS + "\n</style>")

m = re.search(r"<body[^>]*>", html)
html = html[:m.end()] + WM_HTML + html[m.end():]


# ---------------------------------------------------------------- 段内随机小字
def safe_insert_points(s):
    """返回可以安全插入的字符位置（不在 \(..\) / \[..\] 公式内，也不在标签内）。"""
    pts = []
    depth = 0
    in_tag = False
    i = 0
    n = len(s)
    while i < n:
        if s.startswith("\\(", i) or s.startswith("\\[", i):
            depth += 1
            i += 2
            continue
        if s.startswith("\\)", i) or s.startswith("\\]", i):
            depth = max(0, depth - 1)
            i += 2
            continue
        ch = s[i]
        if ch == "<":
            in_tag = True
        elif ch == ">":
            in_tag = False
        elif depth == 0 and not in_tag and ch in "。；，":
            pts.append(i + 1)
        i += 1
    return pts


TAG = '<span style="font-size:8px; color:#c3c3c3;">作者名之作</span>'

# 按 section 分组处理 <p>
out = []
pos = 0
total_inserted = 0
report = []

for sec_m in re.finditer(r"<section\b.*?</section>", html, flags=re.S):
    chunk = html[pos:sec_m.start()]
    out.append(chunk)
    sec = sec_m.group(0)

    paras = [(pm.start(), pm.end(), pm.group(0)) for pm in re.finditer(r"<p\b[^>]*>.*?</p>", sec, flags=re.S)]
    candidates = []
    for (ps, pe, ptext) in paras:
        inner_start = ptext.index(">") + 1
        inner_end = ptext.rindex("</p>")
        inner = ptext[inner_start:inner_end]
        pts = safe_insert_points(inner)
        plain = re.sub(r"<[^>]+>", "", inner)
        if len(plain) < 24 or not pts:
            continue
        candidates.append((ps + inner_start, pe, pts, inner, plain))

    n_want = rng.choice([2, 3])
    rng.shuffle(candidates)
    inserted = 0
    for (abs_inner_start, abs_p_end, pts, inner, plain) in candidates:
        if inserted >= n_want:
            break
        idx = rng.choice(pts)
        # 用相对段落的偏移重建该段落
        new_inner = inner[:idx] + TAG + inner[idx:]
        sec = sec.replace(inner, new_inner, 1)
        inserted += 1
    total_inserted += inserted
    report.append(inserted)
    out.append(sec)
    pos = sec_m.end()

out.append(html[pos:])
html = "".join(out)

open(DST, "w", encoding="utf-8").write(html)
os.makedirs(os.path.dirname(TMP), exist_ok=True)
open(TMP, "w", encoding="utf-8").write(html)
print("sections:", len(report), "per-section:", report, "total spans:", total_inserted)
print("html ->", DST, len(html))
