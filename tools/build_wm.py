# -*- coding: utf-8 -*-
"""
通用：给 HTML 源文件注入水印层 + 段内小字，输出新的可打印 HTML。

用法: build_wm.py <src.html> <dst.html> <tmp_ascii.html> [zoom]
  zoom  打印时对内容整体的缩放（默认 1），用于抵消 MathJax 版本差异带来的页数漂移
"""
import os
import random
import re
import sys

src, dst, tmp = sys.argv[1], sys.argv[2], sys.argv[3]
zoom = sys.argv[4] if len(sys.argv) > 4 else os.environ.get("WM_ZOOM", "1")

rng = random.Random(20261030)
html = open(src, encoding="utf-8").read()

# 页边距跟着源文件走：各份源里的 @page margin 并不相同，硬编码会把版面挤变形
MARGIN = os.environ.get("WM_MARGIN", "15mm 14mm 16mm")
# 文案可换（GUI 里能改）：名字进斜纹，联系行进页面中间那条，页眉页脚进 margin box
NAME = (os.environ.get("WM_NAME") or "作者名").strip() or "作者名"
CONTACT_TEXT = os.environ.get("WM_CONTACT_TEXT") or "QQ 000000\u3000数学交流群 000000"
HEAD_L = os.environ.get("WM_HEAD_L") or f"编辑：{NAME}"
HEAD_R = os.environ.get("WM_HEAD_R") or "QQ：000000\u3000数学交流群：000000"
FOOT = os.environ.get("WM_FOOT") or "内部学习资料，个人整理不易请勿盗印！"
TAG_TEXT = os.environ.get("WM_TAG_TEXT") or f"{NAME}之作"


def _html(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _css(s):
    return s.replace("\\", "\\\\").replace('"', '\\"')
# 水印浓度与字号：正文密、边距窄的册子要调淡一点，否则看着"花"
OPACITY = os.environ.get("WM_OPACITY", ".16")
WM_SIZE = os.environ.get("WM_SIZE", "46")
# 斜纹密度：默认 12 处（4 行 × 3 列）；传 "6x2" 这类简化写法也行
TILES_SPEC = os.environ.get("WM_TILES", "")

WM_CSS = r"""
/* ================= 水印层（仅打印时生效） ================= */
@page{
  size:A4;
  margin:__MARGIN__;
  @top-left{ content:"__HEAD_L__"; font-size:9pt; color:#a9a9a9; }
  @top-right{ content:"__HEAD_R__"; font-size:9pt; color:#a9a9a9; }
  @bottom-left{ content:"__FOOT__"; font-size:9pt; color:#a9a9a9; }
  @bottom-right{ content:counter(page) " / " counter(pages); font-size:9pt; color:#a9a9a9; }
}

@media print{
  /* html 上白底 = 画布白；body / .sheet 必须透明，否则会把 z-index:-1 的水印整层盖掉 */
  html{ background:#fff !important; }
  body{ background:transparent !important; }
  .sheet,.page,.group,.cover{ background:transparent !important; }
  .sheet,.page,.group{ zoom:__ZOOM__; }

  .wm-layer{
    position:fixed; left:0; top:0; right:0; bottom:0;
    z-index:-1; opacity:__OPACITY__; pointer-events:none; overflow:hidden;
  }
  .wm-big{
    position:absolute; display:block; white-space:nowrap;
    transform:rotate(-45deg);
    font-family:"Noto Serif CJK SC","Source Han Serif SC","Songti SC","SimSun",Georgia,serif;
    font-size:__SIZE__px; line-height:1; letter-spacing:.06em;
    color:#2a2a2a; font-weight:700;
  }
  .wm-contact{
    position:absolute; left:50%; top:50%; transform:translate(-50%,-50%);
    white-space:nowrap; letter-spacing:.04em;
    font-family:"Noto Serif CJK SC","Source Han Serif SC","Songti SC","SimSun",Georgia,serif;
    font-size:__CT_SIZE__px; line-height:1; color:#282828; font-weight:700;
  }
}
@media screen{ .wm-layer{ display:none; } }
""".replace("__ZOOM__", zoom).replace("__MARGIN__", MARGIN) \
   .replace("__OPACITY__", OPACITY).replace("__SIZE__", WM_SIZE) \
   .replace("__CT_SIZE__", os.environ.get("WM_CONTACT_SIZE", "24")) \
   .replace("__HEAD_L__", _css(HEAD_L)).replace("__HEAD_R__", _css(HEAD_R)) \
   .replace("__FOOT__", _css(FOOT))


def tiles_from_spec(spec, rows=4, cols=3):
    """WM_TILES: "行数x列数" 或分号分隔的 "x,y" 坐标列表。"""
    if not spec:
        return [(x, y) for y in (2, 26, 50, 74) for x in (-2, 32, 66)]
    if "x" in spec and "," not in spec:
        r, c = (int(v) for v in spec.lower().split("x"))
        ys = [(i + 0.5) * 100 / r - 6 for i in range(r)]
        xs = [(j + 0.5) * 100 / c - 12 for j in range(c)]
        return [(x, y) for y in ys for x in xs]
    return [tuple(float(v) for v in p.split(",")) for p in spec.split(";") if p.strip()]


WM_TILES = tiles_from_spec(TILES_SPEC)
WM_HTML = "\n<!-- 水印层：45° 平铺大字 -->\n<div class=\"wm-layer\" aria-hidden=\"true\">\n" + "".join(
    f'  <span class="wm-big" style="left:{x + rng.uniform(-2, 2):.1f}%; top:{y + rng.uniform(-2, 2):.1f}%">{_html(NAME)}</span>\n'
    for x, y in WM_TILES)
if os.environ.get("WM_CONTACT") == "1":
    # 打印店版那条横排联系行，摆在页面正中（跟着斜纹走会被页边裁掉，见 §6.8）
    WM_HTML += f'  <span class="wm-contact">{_html(CONTACT_TEXT)}</span>\n'
WM_HTML += "</div>\n"

assert html.count("</style>") >= 1
html = html.replace("</style>", WM_CSS + "\n</style>", 1)

m = re.search(r"<body[^>]*>", html)
html = html[:m.end()] + WM_HTML + html[m.end():]

TAG = f'<span style="font-size:8px; color:#c3c3c3; white-space:nowrap; word-break:keep-all;">{_html(TAG_TEXT)}</span>'
TAG_MIN = int(os.environ.get("WM_TAG_MIN", "2"))
TAG_MAX = int(os.environ.get("WM_TAG_MAX", "3"))


def safe_points(s):
    pts, depth, in_tag, i, n = [], 0, False, 0, len(s)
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
        elif depth == 0 and not in_tag:
            if ch in "。；，":
                pts.append(i + 1)
            elif ch == "." and i + 1 < n and s[i + 1] in " \n":
                pts.append(i + 1)      # 英文句末：句号后必须跟空白，避免劈开 23.6、e.g.
        i += 1
    return pts


out = []
pos = 0
total = 0
for sec in re.finditer(r"<section\b.*?</section>", html, flags=re.S):
    out.append(html[pos:sec.start()])
    body = sec.group(0)
    cands = []
    # 题干在 <div class="text">…</div>，标题说明在 <p>…</p>
    for pat in (r'<div class="text">.*?</div>', r"<p\b[^>]*>.*?</p>"):
        for pm in re.finditer(pat, body, flags=re.S):
            block = pm.group(0)
            open_tag = block.index(">") + 1
            close_tag = block.rindex("</")
            inner = block[open_tag:close_tag]
            pts = safe_points(inner)
            plain = re.sub(r"<[^>]+>", "", inner)
            if len(plain) < 24 or not pts:
                continue
            # 只插在段落中前部：插在末尾的句号后，小字会挤到下一行单独成行，像多余的尾巴
            early = [p for p in pts if p < len(inner) * 0.75]
            cands.append((inner, early or pts))
    rng.shuffle(cands)
    n_want = rng.randint(TAG_MIN, TAG_MAX)
    done = 0
    for inner, pts in cands:
        if done >= n_want:
            break
        idx = rng.choice(pts)
        body = body.replace(inner, inner[:idx] + TAG + inner[idx:], 1)
        done += 1
    total += done
    out.append(body)
    pos = sec.end()
out.append(html[pos:])
html = "".join(out)

open(dst, "w", encoding="utf-8").write(html)
os.makedirs(os.path.dirname(tmp), exist_ok=True)
# 打印用副本：MathJax 换成随附的本地包，避免 CDN 抽风时公式变成 LaTeX 源码
render_html = html
if len(sys.argv) > 5:
    lib = sys.argv[5]
    local_ref = "'%s'" % lib
    render_html, n_tag = re.subn(r'<script[^>]*mathjax[^>]*></script>',
                                 '<script id="MathJax-script" async src="%s"></script>' % lib,
                                 render_html, flags=re.I)
    if n_tag == 0:
        # 源文件用的是「内联 cdns 数组 + 逐个 tryNext」的加载器，没有可替换的 script 标签：
        # 把数组第一项换成与临时 HTML 同目录的本地副本
        render_html, n_tag = re.subn(r"'https?://[^']*tex-svg\.js'", local_ref, render_html, count=1)
        assert n_tag == 1, "MathJax 加载器替换失败"
    assert local_ref in render_html, "MathJax script 替换失败"

    # 离线补丁：tex-svg.js 不含 boldsymbol 扩展，file:// 下 MathJax 会去同目录找
    # input/tex/extensions/boldsymbol.js → 404 → 整个 typeset 中断（一页公式都不出）。
    # 在 MathJax 加载完之前先把 \boldsymbol 定义成加粗正体，避免触发 autoload。
    BOLD_SHIM = r"""<script>
(function () {
  var cfg = window.MathJax = window.MathJax || {};
  var tex = cfg.tex = cfg.tex || {};
  tex.macros = tex.macros || {};
  if (!tex.macros.boldsymbol) tex.macros.boldsymbol = ['{\\mathbf{#1}}', 1];
})();
</script>
"""
    if "\\boldsymbol" in render_html:
        render_html = render_html.replace("</head>", BOLD_SHIM + "</head>", 1)
open(tmp, "w", encoding="utf-8").write(render_html)
print(f"spans={total} zoom={zoom} -> {dst}")
