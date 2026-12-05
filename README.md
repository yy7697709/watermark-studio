# Watermark Studio · 水印工坊

> Drag in your exercise books or PDFs, get them back with a proper watermark — searchable text, or
> burned into the pixels so nobody can lift it. Windows, no install, no cloud.

![Windows](https://img.shields.io/badge/platform-Windows%2010%2F11-0078D4?logo=windows)
![Python](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)
![PowerShell](https://img.shields.io/badge/PowerShell-5.1-5391FE?logo=powershell&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-2ea44f)

![Watermark Studio, English UI](docs/screenshot-en.png)

## Why

Study material gets passed around, photographed, re-uploaded. A line of small print in the footer
does nothing. This tool stamps **every page** with a diagonal name, a contact line and a page
number — and gives you two very different flavours:

- **Searchable** — the watermark is real text on top of the page. `Ctrl+F` still works, formulas stay
  vector, file size stays small. Good for reading and sharing.
- **Burned** — the page is rasterised at 300 dpi and the watermark is composited into the pixels.
  `get_text()` returns nothing. No "Remove watermark" button, no `qpdf` trick. Good for print shops.

Same source, two outputs, one window.

## Features

| | |
|---|---|
| **Drag & drop** | HTML, PDF, or whole folders. Batch as many as you like. |
| **Two outputs** | `*_水印版.pdf` (text layer) and `*_打印版.pdf` (300 dpi, burned). |
| **Density** | 3 %–45 %, remembered, plus a "recent" list. |
| **Size** | 24–90 px for the diagonal type. |
| **Pattern** | Auto / sparse 3×2 / dense 3×3, optional contact row in the middle. |
| **Text** | Name, contact line, header left/right, footer — all editable and persisted. |
| **Preview** | A page mock-up before you commit to rendering. |
| **PDF in** | Drops straight onto an existing PDF as a text-layer watermark. |
| **Bilingual** | English / 中文, follows Windows, toggle top-right. |

## Quick start

```powershell
git clone https://github.com/yy7697709/watermark-studio.git
cd watermark-studio
pip install -r requirements.txt
```

Double-click **`watermark-studio.bat`** (English) or **`水印工坊.bat`** (follows Windows language).
Drop files onto the window, pick a density, press a button.

> Needs Python 3.9+ (`pymupdf`, `pillow`), Microsoft Edge (the print engine) and Node.js 18+ (drives
> Edge over the DevTools protocol). Everything runs locally.

### CLI

```powershell
python wm_batch.py book.html                      # searchable watermark
python wm_batch.py book.html --burn               # burned-in print copy
python wm_batch.py paper.pdf --opacity 0.18       # PDF, text-layer watermark
python wm_batch.py book.html --opacity 0.22 --size 60 --tiles 3x3 --contact-row ^
        --name "Some Name" --contact "QQ 123456"
```

Output lands next to the source: `book_水印版.pdf` or `book_打印版.pdf`.

## How it works

```
HTML source ──► build_wm.py        (inject CSS watermark layer + header/footer)
            ──► render_cdp.js      (Edge headless prints to PDF)
            ──► verify             (every page has the mark, page numbers, no password)

PDF source  ──► watermark_pdf.py   (PyMuPDF text overlay, keeps it searchable)

--burn      ──► render → 300 dpi raster → Pillow composite → JPEG q90 → PDF
```

Page margins are read from each source's own `@page` rule, so the header/footer land inside the
existing margin instead of squashing the layout. MathJax sources render offline from a bundled
`tex-svg.js`.

## Project layout

```
watermark-studio.bat / 水印工坊.bat   launchers
watermark-studio.ps1                  the GUI (PowerShell + WinForms)
wm_batch.py                           CLI engine: detect, build, render, verify
tools/
  build_wm.py                         inject watermark CSS + text into HTML
  render_cdp.js                       HTML -> PDF via Edge DevTools protocol
  watermark_pdf.py                    overlay watermark on an existing PDF
  make_print_pdf.py                   rasterize + burn watermark (300 dpi)
vendor/tex-svg.js                     local MathJax for offline formulas
inbox/                                drop-zone for batch mode
docs/                                 screenshots
```

## Notes

- The burned mode has no text layer: you cannot search or copy from it. That is the point.
- The PDF mode is a text overlay — it keeps the PDF searchable, so it can also be stripped.
- A PDF has no source HTML, so "burn" on a PDF falls back to the text watermark with a warning.
- All processing is local. There is no telemetry and no upload.

## 中文简介

Windows 小工具：把 HTML 习题册或 PDF 拖进窗口，加一道 45° 斜纹水印 + 页眉页脚 + 页码，出 PDF。

- **可搜索版**：水印是文字层，正文照样能搜能复制，公式仍是矢量；
- **烧像素版**：300 dpi 栅格，水印烧进像素，`get_text()` 为空，删不掉；
- 浓度 3%–45%、字号 24–90px 都能调，常用值会记住；名字 / 联系行 / 页眉页脚都能改；
- 点「预览…」先看一页示意，满意再批量跑；
- 拖 PDF 进来直接叠文字水印（不需要源文件）；
- 中英文界面，右上角切换。

双击 `watermark-studio.bat` 或 `水印工坊.bat`，依赖见上文。

## License

MIT — see [LICENSE](LICENSE).
