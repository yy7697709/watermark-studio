# -*- coding: utf-8 -*-
"""
丢进去就出水印：批量给 HTML 注水印层并打印成 *_水印版.pdf。
用法：
  python wm_batch.py                 处理 inbox 下的全部 .html（没有 inbox 会自动建）
  python wm_batch.py a.html b.html   处理指定文件/文件夹（也可以直接把文件拖到 加水印.bat 上）
  python wm_batch.py --watch         守着 inbox，丢进来就处理（Ctrl+C 退出）

常用选项：
  --out DIR        输出到指定目录（默认跟源文件放一起）
  --preset NAME    auto（默认，按页边距猜）/ english / light / dark
  --zoom 0.97      排版整体缩放，页数漂移时用
  --force          已存在同名 _水印版 也重做
  --dry-run        只打印将要做什么，不执行
  --burn           烧成像素（打印店版）：无文字层、水印删不掉，产出 *_打印版.pdf
  --no-verify      跳过 PDF 质检
  --verbose        显示 build_wm.py / 浏览器渲染的原始输出

水印参数（预设）：
  light    14% 浓度、每页 6 处、无中间联系行  ← 数学/习题册
  english  10% 浓度、每页 6 处、无中间联系行  ← 密排的英语题册
  dark     30% 浓度、每页 9 处 + 中间联系行   ← 解析几何那种打印店观感

边距、MathJax 加载方式都是从源文件里自动识别的，不用再手设 WM_MARGIN。
"""
import argparse
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
INBOX = HERE / "inbox"
TMP = Path(os.environ.get("TEMP", r"C:\Users\yy\AppData\Local\Temp")) / "wm_page"


def find_tool(name):
    """build_wm.py / render_cdp.js 可能被收进子目录（比如 成品\\），挨个找一遍。"""
    env_dir = os.environ.get("WM_TOOLS")
    cands = [Path(env_dir) / name] if env_dir else []
    cands += [HERE / name, HERE / "成品" / name, HERE / "tools" / name]
    for p in cands:
        if p.exists():
            return p
    hits = sorted(HERE.rglob(name))
    return hits[0] if hits else HERE / name


BUILD_WM = find_tool("build_wm.py")
RENDER_CDP = find_tool("render_cdp.js")
VENDOR = next((p for p in (HERE / "vendor" / "tex-svg.js",
                           HERE / "成品" / "vendor" / "tex-svg.js") if p.exists()),
              HERE / "vendor" / "tex-svg.js")

DEFAULT_MARGIN = "15mm 14mm 16mm"
LANG = (os.environ.get("WM_LANG") or "zh").lower()


def T(zh, en):
    return en if LANG.startswith("en") else zh


_STATUS_EN = {"完成": "done", "完成(有疑点)": "done (warn)", "跳过": "skipped",
              "失败": "failed", "预览": "preview"}


def tr(status):
    return _STATUS_EN.get(status, status) if LANG.startswith("en") else status


PRESETS = {
    "light":   dict(op=".14", size="46", tiles="3x2", contact="0", tag_min="2", tag_max="3"),
    "english": dict(op=".10", size="46", tiles="3x2", contact="0", tag_min="1", tag_max="1"),
    "dark":    dict(op=".30", size="50", tiles="3x3", contact="1", tag_min="2", tag_max="3"),
}


# ---------------------------------------------------------------- 小工具
def say(msg="", **kw):
    print(msg, flush=True, **kw)


def wide(s):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def pad(s, n):
    return s + " " * max(0, n - wide(s))


def human(nbytes):
    for unit in ("B", "KB", "MB", "GB"):
        if nbytes < 1024 or unit == "GB":
            return f"{nbytes:.0f} {unit}" if unit == "B" else f"{nbytes:.1f} {unit}"
        nbytes /= 1024


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def find_node():
    cands = [
        Path(r"C:\Users\yy\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe"),
        Path(r"C:\Users\yy\.dsh\dsh-runtimes\dsh-primary-runtime\node\bin\node.exe"),
    ]
    for c in cands:
        if c.exists():
            return str(c)
    found = shutil.which("node")
    if found:
        return found
    raise SystemExit("找不到 node.exe：渲染 PDF 需要它（render_cdp.js）")


# ---------------------------------------------------------------- 源文件探测
def detect_margin(html):
    """从 @page 里抠出 margin 值；取最后一条（打印规则通常写在后面）。"""
    best = None
    for m in re.finditer(r"@page\s*\{", html):
        chunk = html[m.end(): m.end() + 500]
        mm = re.search(r"margin\s*:\s*([^;}]+)", chunk)
        if mm:
            val = mm.group(1).strip()
            val = re.sub(r"\s+", " ", val)
            if val and "auto" not in val:
                best = val
    return best


def detect_preset(margin):
    """10mm 那种窄边距 = 英语题册的密排版式。"""
    first = (margin or DEFAULT_MARGIN).split()[0]
    num = re.match(r"([\d.]+)\s*(mm|cm|in|pt)?", first)
    if not num:
        return "light"
    v, unit = float(num.group(1)), num.group(2) or "mm"
    mm = {"mm": v, "cm": v * 10, "in": v * 25.4, "pt": v * 25.4 / 72}.get(unit, v)
    return "english" if mm <= 11 else "light"


def detect_mathjax(html):
    """返回 tag / url / inline / none —— 决定要不要给 build_wm.py 传本地 tex-svg.js。"""
    if re.search(r"<script[^>]*mathjax[^>]*></script>", html, re.I):
        return "tag"
    if re.search(r"'https?://[^']*tex-svg\.js'", html):
        return "url"
    if re.search(r"window\.MathJax|MathJax\s*=", html):
        return "inline"
    return "none"


def already_done(html):
    return 'class="wm-layer"' in html or "wm-big" in html


# ---------------------------------------------------------------- 主流程
def build_html(src, dst_html, tmp_html, preset, zoom, mjx_mode, args=None):
    env = os.environ.copy()
    env.update({
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUTF8": "1",
        "WM_OPACITY": (f"{args.opacity:.3f}".rstrip("0").rstrip(".")
                       if (args and args.opacity is not None) else PRESETS[preset]["op"]),
        "WM_SIZE": (str(args.size) if (args and args.size) else PRESETS[preset]["size"]),
        "WM_TILES": (args.tiles if (args and args.tiles) else PRESETS[preset]["tiles"]),
        "WM_CONTACT": "1" if ((args and args.contact_row) or PRESETS[preset]["contact"] == "1") else "0",
        "WM_TAG_MIN": PRESETS[preset]["tag_min"],
        "WM_TAG_MAX": PRESETS[preset]["tag_max"],
    })
    for env_key, val in (("WM_NAME", args.name if args else None),
                         ("WM_CONTACT_TEXT", args.contact if args else None),
                         ("WM_HEAD_L", args.head_left if args else None),
                         ("WM_HEAD_R", args.head_right if args else None),
                         ("WM_FOOT", args.foot if args else None)):
        if val:
            env[env_key] = val
    # 边距已经写进源文件的 @page 里，这里仍传一遍，保证注入的 @page 与源一致
    margin = detect_margin(src.read_text(encoding="utf-8", errors="replace"))
    env["WM_MARGIN"] = margin or DEFAULT_MARGIN
    cmd = [sys.executable, str(BUILD_WM), str(src), str(dst_html), str(tmp_html), str(zoom)]
    if mjx_mode in ("tag", "url"):
        cmd.append("tex-svg.js")          # 换成同目录的本地副本，断网也能排版
    r = subprocess.run(cmd, env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r


def render_pdf(tmp_html, tmp_pdf, node, no_math=False, retries=2):
    last = ""
    env = os.environ.copy()
    if no_math:
        # 源里根本没有 MathJax，正文里的 \( 只是普通文字：别让它去等一个永远不会来的排版
        env["SKIP_MATHJAX"] = "1"
    for attempt in range(retries + 1):
        port = str(free_port())
        r = subprocess.run([node, str(RENDER_CDP), str(tmp_html), str(tmp_pdf), port],
                           env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        last = (r.stdout or "") + (r.stderr or "")
        if tmp_pdf.exists() and tmp_pdf.stat().st_size > 500:
            return True, last
        if attempt < retries:
            say(f"    渲染失败，重试（{r.returncode}）…")
            time.sleep(1.5)
    return False, last


def verify_pdf(path, want="作者名"):
    import pymupdf
    d = pymupdf.open(str(path))
    issues = []
    if d.page_count == 0:
        issues.append("0 页")
    for i, page in enumerate(d):
        t = page.get_text()
        if want not in t:
            issues.append(f"p{i+1} 无水印文字")
        if f"{i + 1} / {d.page_count}" not in t:
            issues.append(f"p{i+1} 页码缺失")
    if d.metadata.get("encryption"):
        issues.append("带了密码")
    return d.page_count, issues


def load_module(path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def prepare_clean(src_build, mjx, key):
    """给烧像素用：源文件保持干净（没有水印层），只把 MathJax 换成同目录本地副本。"""
    html = src_build.read_text(encoding="utf-8", errors="replace")
    if mjx == "tag":
        html = re.sub(r"<script[^>]*mathjax[^>]*></script>",
                      '<script id="MathJax-script" async src="tex-svg.js"></script>',
                      html, count=1, flags=re.I)
    elif mjx == "url":
        html = re.sub(r"'https?://[^']*tex-svg\.js'", "'tex-svg.js'", html, count=1)
    out = TMP / f"clean_{key}.html"
    out.write_text(html, encoding="utf-8")
    return out


def burn_pdf(clean_html, tmp_pdf, dst_pdf, node, mjx, quality=None,
             name=None, contact=None, head_l=None, head_r=None, foot=None, opacity=None,
             size=None):
    """300 DPI 栅格 + Pillow 烧字 → JPEG → PDF：整页只剩像素，水印删不掉。"""
    ok, log = render_pdf(clean_html, tmp_pdf, node, no_math=(mjx == "none"))
    if not ok:
        return 0, log
    import io

    import pymupdf
    from PIL import Image, ImageFont

    mpp = load_module(find_tool("make_print_pdf.py"))
    # 文案 / 浓度跟着命令行走（改的是 make_print_pdf 的模块级常量）
    if name:
        mpp.NAME_ROW = name
        if not head_l:
            mpp.HEAD_L = f"编辑：{name}"
    if contact:
        mpp.CONTACT_ROW = contact
    if head_l:
        mpp.HEAD_L = head_l
    if head_r:
        mpp.HEAD_R = head_r
    if foot:
        mpp.FOOT = foot
    if size:
        px = max(20, int(size * 300 / 96))       # CSS px -> 300dpi 像素
        mpp.NAME_SIZE = px
        mpp.TAG_SIZE = max(24, int(px * 0.4))
    if opacity:
        a = max(8, min(255, int(round(float(opacity) * 255))))
        mpp.NAME_FILL = (40, 40, 40, a)
        mpp.TAG_FILL = (40, 40, 40, min(255, a + 6))
        mpp.HDR_FILL = (50, 50, 50, min(255, int(a * 1.3)))
    doc = pymupdf.open(str(tmp_pdf))
    total = doc.page_count
    r0 = doc[0].rect
    canvas = mpp.build_canvas(int(r0.width * mpp.DPI / 72), int(r0.height * mpp.DPI / 72))
    c_tile = mpp.contact_tile()
    font_hdr = ImageFont.truetype(mpp.SIMHEI, 38)

    pages = []
    for i in range(total):
        page = doc[i]
        pix = page.get_pixmap(dpi=mpp.DPI, colorspace=pymupdf.csRGB, alpha=False)
        base = Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("RGBA")
        merged = mpp.compose(base, canvas, c_tile, font_hdr, i + 1, total)
        buf = io.BytesIO()
        merged.save(buf, "JPEG", quality=quality or mpp.QUALITY, subsampling=0, optimize=True)
        pages.append((buf.getvalue(), page.rect))
        if total > 12 and (i + 1) % 6 == 0:
            say(f"    烧页 {i + 1}/{total}")
    out = pymupdf.open()
    for jpg, rect in pages:
        p = out.new_page(width=rect.width, height=rect.height)
        p.insert_image(p.rect, stream=jpg)
    dst_pdf.parent.mkdir(parents=True, exist_ok=True)
    out.save(str(dst_pdf), deflate=True, garbage=3)
    out.close()
    doc.close()
    return total, ""


def verify_burned(path):
    import pymupdf
    d = pymupdf.open(str(path))
    issues = []
    for i, p in enumerate(d):
        if p.get_text().strip():
            issues.append(f"p{i+1} 还有文字层")
        imgs = p.get_images(full=True)
        if len(imgs) != 1:
            issues.append(f"p{i+1} 图数={len(imgs)}")
        elif imgs[0][2] < 2400:
            issues.append(f"p{i+1} 宽 {imgs[0][2]}px 不足 300dpi")
    return d.page_count, issues


def process_pdf(src: Path, out_dir: Path, args):
    """阉割版：直接给现成 PDF 叠文字水印（不烧像素、可搜索）。"""
    import pymupdf  # noqa: F401  （只是确认依赖在）
    t0 = time.time()
    target = out_dir or src.parent
    dst = target / f"{src.stem}_水印版.pdf"
    target.mkdir(parents=True, exist_ok=True)
    if dst.exists() and not args.force and dst.stat().st_mtime >= src.stat().st_mtime:
        return dict(src=src, status="跳过", note=T("已存在（--force 覆盖）", "exists (use --force)"), pages="-", size="-",
                    margin="-", preset="-")

    preset = args.preset if args.preset != "auto" else "light"
    tiles = args.tiles or {"light": "3x2", "english": "3x2", "dark": "3x3"}[preset]
    plan = f"pdf tiles={tiles} preset={preset} opacity={args.opacity if args.opacity else '默认'}"
    if args.burn:
        plan += "（PDF 无源，只做文字水印）"
    if args.dry_run:
        say(f"  [dry-run] {src.name}: {plan} -> {dst.name}")
        return dict(src=src, status="预览", note=plan, pages="-", size="-",
                    margin="PDF", preset=preset)

    wp = load_module(find_tool("watermark_pdf.py"))
    kb, pages = wp.watermark(
        str(src), str(dst), tiles_spec=tiles, size=(args.size * 0.75 if args.size else 34.5),
        dark=(preset == "dark"), contact=(preset == "dark" or args.contact_row),
        name=args.name or None, contact_text=args.contact or None,
        head_l=args.head_left or None, head_r=args.head_right or None,
        foot=args.foot or None, opacity=args.opacity)

    issues = []
    if not args.no_verify:
        try:
            _, issues = verify_pdf(dst, want=(args.name or "作者名"))
        except Exception as e:
            issues = [f"质检跳过：{e}"]
    status = "完成" if not issues else "完成(有疑点)"
    note = f"{plan}  {time.time() - t0:.0f}s"
    if issues:
        note = "；".join(issues[:3])
    return dict(src=src, status=status, note=note, pages=pages,
                size=human(dst.stat().st_size), margin="PDF", preset=preset)


def process(src: Path, out_dir: Path, args, node):
    t0 = time.time()
    if src.suffix.lower() == ".pdf":
        return process_pdf(src, out_dir, args)
    # 源可能是 GBK 存的（Windows 上很常见），统一转成 UTF-8 再注水印，否则 build_wm.py 直接解码失败
    raw = src.read_bytes()
    try:
        html = raw.decode("utf-8-sig")
        src_build = src
    except UnicodeDecodeError:
        html = raw.decode("gbk", errors="replace")
        html = re.sub(r'(<meta[^>]*charset=)["\']?[^"\'> ]+', r'\1"utf-8', html, count=1, flags=re.I)
        TMP.mkdir(parents=True, exist_ok=True)
        src_build = TMP / f"utf8_{abs(hash(str(src.resolve()))) % 10**8}.html"
        src_build.write_text(html, encoding="utf-8")
        say("  ! 源文件不是 UTF-8，已自动转码后再处理")
    if already_done(html):
        return dict(src=src, status="跳过", note=T("源文件已注过水印", "already watermarked"), pages="-", size="-",
                    margin="-", preset="-")

    target_dir = out_dir or src.parent
    if args.burn:
        dst_html = None
        dst_pdf = target_dir / f"{src.stem}_打印版.pdf"
    else:
        dst_html = target_dir / f"{src.stem}_水印版.html"
        dst_pdf = target_dir / f"{src.stem}_水印版.pdf"
    dst_pdf.parent.mkdir(parents=True, exist_ok=True)
    if dst_pdf.exists() and not args.force and dst_pdf.stat().st_mtime >= src.stat().st_mtime:
        return dict(src=src, status="跳过", note=T("已存在（--force 覆盖）", "exists (use --force)"), pages="-", size="-",
                    margin="-", preset="-")

    margin = detect_margin(html) or DEFAULT_MARGIN
    preset = args.preset if args.preset != "auto" else detect_preset(margin)
    mjx = detect_mathjax(html)

    key = abs(hash(str(src.resolve()))) % 10**8
    tmp_html = TMP / f"src_{key}.html"
    tmp_pdf = TMP / f"src_{key}.pdf"
    TMP.mkdir(parents=True, exist_ok=True)
    if not VENDOR.exists():
        say(f"  ! 缺少 {VENDOR}，断网时公式可能排不出来")
    else:
        shutil.copy(VENDOR, TMP / "tex-svg.js")

    plan = (f"margin={margin} preset={preset if not args.burn else 'burn(30%)'}"
            f" mathjax={mjx} zoom={args.zoom}"
            f"{' 烧像素' if args.burn else ''}")
    if args.dry_run:
        say(f"  [dry-run] {src.name}: {plan} -> {dst_pdf.name}")
        return dict(src=src, status="预览", note=plan, pages="-", size="-", margin=margin,
                    preset=preset)

    if args.burn:
        clean = prepare_clean(src_build, mjx, key)
        total, log = burn_pdf(clean, tmp_pdf, dst_pdf, node, mjx, args.quality,
                               args.name, args.contact, args.head_left,
                               args.head_right, args.foot, args.opacity, args.size)
        if not total:
            return dict(src=src, status="失败",
                        note=log.strip().splitlines()[-1] if log.strip() else "渲染失败",
                        pages="-", size="-", margin=margin, preset=preset)
        pages, issues = total, []
        if not args.no_verify:
            try:
                pages, issues = verify_burned(dst_pdf)
            except Exception as e:
                issues = [f"质检跳过：{e}"]
        status = "完成" if not issues else "完成(有疑点)"
        note = f"{plan}  {time.time() - t0:.0f}s"
        if issues:
            note = "；".join(issues[:3])
        return dict(src=src, status=status, note=note, pages=pages,
                    size=human(dst_pdf.stat().st_size), margin=margin, preset=preset)

    b = build_html(src_build, dst_html, tmp_html, preset, args.zoom, mjx, args)
    if not dst_html.exists():
        raw = ((b.stdout or "") + (b.stderr or "")).strip().splitlines()
        return dict(src=src, status="失败", note=raw[-1] if raw else T("注水印失败", "watermark failed"),
                    pages="-", size="-", margin=margin, preset=preset)

    ok, log = render_pdf(tmp_html, tmp_pdf, node, no_math=(mjx == "none"))
    if not ok:
        return dict(src=src, status="失败", note=log.strip().splitlines()[-1] if log.strip() else "渲染失败",
                    pages="-", size="-", margin=margin, preset=preset)

    dst_pdf.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(tmp_pdf, dst_pdf)

    pages, issues = "-", []
    if not args.no_verify:
        try:
            pages, issues = verify_pdf(dst_pdf, want=(args.name or "作者名"))
        except Exception as e:                       # pymupdf 没装也不该挡住出件
            issues = [f"质检跳过：{e}"]

    status = "完成" if not issues else "完成(有疑点)"
    note = f"{plan}  {time.time() - t0:.0f}s"
    if issues:
        note = "；".join(issues[:3])
    return dict(src=src, status=status, note=note, pages=pages,
                size=human(dst_pdf.stat().st_size), margin=margin, preset=preset)


def collect(paths, force):
    files = []
    for p in paths:
        p = Path(p)
        if not p.exists():
            say(f"  ? not found: {p}" if LANG.startswith("en") else f"  ? 找不到：{p}")
            continue
        if p.is_dir():
            files += sorted(x for x in p.rglob("*")
                            if x.suffix.lower() in (".html", ".htm", ".pdf"))
        elif p.suffix.lower() in (".html", ".htm", ".pdf"):
            files.append(p)
        else:
            say(f"  ? 不是 HTML：{p}")
    seen, out = set(), []
    for f in files:
        key = str(f.resolve()).lower()
        if key in seen:
            continue
        seen.add(key)
        if "_水印版" in f.stem:
            continue
        out.append(f)
    return out


def report(rows):
    if not rows:
        return
    head = [T("源文件", "file"), T("状态", "status"), T("页数", "pages"),
            T("体积", "size"), T("边距", "margin"), T("预设", "preset"),
            T("备注", "note")]
    body = [[r["src"].name, tr(r["status"]), str(r["pages"]), r["size"],
             r["margin"], r["preset"], r["note"]] for r in rows]
    widths = [max(wide(x) for x in col) for col in zip(*([head] + body))]
    widths = [min(w, 46) for w in widths]
    say("")
    say("  ".join(pad(h, w) for h, w in zip(head, widths)))
    say("  ".join("-" * w for w in widths))
    for row in body:
        say("  ".join(pad(c, w) for c, w in zip(row, widths)))


def run_once(targets, out_dir, args, node):
    rows = []
    files = collect(targets, args.force)
    if not files:
        say(T("没找到可处理的 .html。把文件拖到 加水印.bat 上，或丢进 inbox 再双击。",
              "No .html / .pdf found. Drop files onto the .bat, or put them in inbox and double-click."))
    for f in files:
        say(f"· {f.name}")
        row = process(f, out_dir, args, node)
        if args.verbose and row["status"] == "失败":
            say("  " + row["note"])
        say(f"  -> {tr(row['status'])}  {row['note']}")
        rows.append(row)
    report(rows)
    done = sum(1 for r in rows if r["status"].startswith("完成"))
    failed = sum(1 for r in rows if r["status"] == "失败")
    say(T(f"\n合计 {len(rows)} 份：完成 {done}，失败 {failed}，其余跳过。（中间文件在 {TMP}，可随时删）",
          f"\nTotal {len(rows)}: {done} done, {failed} failed, rest skipped. (temp: {TMP})"))
    say(f"__WM_DONE__ total={len(rows)} ok={done} fail={failed}")
    return failed


def is_console():
    """真控制台窗口才算——`< nul` 这种重定向 isatty() 也会返回 True，会卡住。"""
    if os.name != "nt":
        return sys.stdin.isatty()
    try:
        import ctypes
        import msvcrt
        handle = msvcrt.get_osfhandle(0)
        mode = ctypes.c_uint32()
        return bool(ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode)))
    except Exception:
        return False


def pause_menu():
    """不让窗口随任意键关掉：只认 R / Q。"""
    say("")
    say("  " + "-" * 58)
    say("   处理结束。窗口不会自动关，可以慢慢看上面的结果。")
    say("     [R] 再跑一次（比如又往 inbox 里丢了几份）")
    say("     [Q] 退出")
    say("  " + "-" * 58)
    console = is_console()
    while True:
        say("  请选择 R / Q：", end="")
        try:
            if console:
                import msvcrt
                ch = msvcrt.getwch()
            else:
                ch = (input() or "q")[:1]       # 被重定向时按行读，方便脚本调用
        except Exception:
            ch = "q"
        ch = ch.lower()
        say(ch)
        if ch == "q":
            return "q"
        if ch == "r":
            return "r"
        say("  （只认 R 或 Q，按别的键不会关窗口）")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    ap = argparse.ArgumentParser(add_help=True, description="HTML 批量加水印")
    ap.add_argument("paths", nargs="*", help="文件或文件夹；留空则处理 inbox\\")
    ap.add_argument("--out", default=None, help="输出目录（默认跟源文件同目录）")
    ap.add_argument("--preset", default="auto", choices=["auto", "light", "english", "dark"])
    ap.add_argument("--zoom", default="1")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-verify", action="store_true")
    ap.add_argument("--name", default=None, help="斜纹大字 / 段内小字用的名字，默认 作者名")
    ap.add_argument("--contact", default=None, help="页面中间那条联系行文案")
    ap.add_argument("--head-left", default=None, help="页眉左")
    ap.add_argument("--head-right", default=None, help="页眉右")
    ap.add_argument("--foot", default=None, help="页脚")
    ap.add_argument("--opacity", type=float, default=None,
                    help="水印浓度 0-1，例如 0.14 / 0.3；不给就按 preset")
    ap.add_argument("--tiles", default=None, help="斜纹密度，如 3x2 / 3x3；不给就按 preset")
    ap.add_argument("--size", type=int, default=None, help="水印字号（CSS px，默认 46）")
    ap.add_argument("--contact-row", action="store_true",
                    help="强制在页面正中加一条联系行（粗版那种）")
    ap.add_argument("--quality", type=int, default=90,
                    help="烧像素时的 JPEG 质量（默认 90，85 约省 20%%）")
    ap.add_argument("--burn", action="store_true",
                    help="烧成像素（打印店版）：300dpi 重打包、无文字层、水印删不掉，体积大")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--watch", action="store_true")
    ap.add_argument("--interval", type=float, default=5.0)
    ap.add_argument("--lang", default=None, choices=["zh", "en"], help="界面/日志语言")
    ap.add_argument("--pause", action="store_true",
                    help="跑完不关窗口，等 R（再跑）/ Q（退出）；加水印.bat 会带这个开关")
    args = ap.parse_args()
    global LANG
    if args.lang:
        LANG = args.lang

    node = find_node()
    out_dir = Path(args.out).resolve() if args.out else None

    if args.paths:
        targets = [Path(x) for x in args.paths]
    else:
        if not args.watch:
            INBOX.mkdir(exist_ok=True)
        targets = [INBOX]
        if not args.watch:
            say(f"没有指定文件，处理 {INBOX}（把 HTML 丢进去就行）")

    if args.watch:
        say(f"看守 {INBOX}，每 {args.interval:g}s 扫一次，Ctrl+C 退出")
        seen = {}
        while True:
            for f in collect(targets, args.force):
                st = f.stat()
                sig = (st.st_mtime_ns, st.st_size)
                if seen.get(str(f)) == sig:
                    continue
                seen[str(f)] = sig
                say(f"\n· 发现 {f.name}")
                row = process(f, out_dir, args, node)
                say(f"  -> {row['status']}  {row['note']}")
            time.sleep(args.interval)

    while True:
        failed = run_once(targets, out_dir, args, node)
        interactive = args.pause and is_console()
        if not interactive:
            return 0 if failed == 0 else 1
        if pause_menu() == "q":
            return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        say("\n已退出")
