param(
  [string]$AutoRun = "",
  [switch]$Burn,
  [string]$UiLang = ""
)

# ---------- 高 DPI：先声明再建窗体，否则 Windows 会把整个窗口位图放大，字发虚 ----------
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class WmDpi {
  [DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr ctx);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern uint GetDpiForSystem();
}
"@
try {
  if (-not [WmDpi]::SetProcessDpiAwarenessContext([IntPtr](-4))) { [void][WmDpi]::SetProcessDPIAware() }
} catch {
  try { [void][WmDpi]::SetProcessDPIAware() } catch { }
}
[System.Windows.Forms.Application]::EnableVisualStyles()
[System.Windows.Forms.Application]::SetCompatibleTextRenderingDefault($false)

$ErrorActionPreference = 'Stop'
$HERE = Split-Path -Parent $MyInvocation.MyCommand.Definition
$BATCH = Join-Path $HERE 'wm_batch.py'
$CFG_FILE = Join-Path $HERE 'watermark_studio.cfg.json'
$LEGACY_CFG = Join-Path $HERE '水印工坊.cfg.json'
$WORKTMP = Join-Path $env:TEMP 'wm_gui'
New-Item -ItemType Directory -Force -Path $WORKTMP | Out-Null

# ---------- 找 Python ----------
$PY = $null
$bundled = 'C:\Users\yy\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
if (Test-Path -LiteralPath $bundled) { $PY = $bundled }
if (-not $PY -and (Get-Command py -ErrorAction SilentlyContinue)) {
  & py -c "import sys" 2>$null | Out-Null
  if ($LASTEXITCODE -eq 0) { $PY = 'py' }
}
if (-not $PY -and (Get-Command python -ErrorAction SilentlyContinue)) {
  & python -c "import sys" 2>$null | Out-Null
  if ($LASTEXITCODE -eq 0) { $PY = 'python' }
}

# ---------- 文案（中英） ----------
$STR = @{
  zh = @{
    title = '水印工坊'
    sub = 'HTML / PDF 拖进来；浓度、文案都能改，界面会记住。'
    drop = '把 HTML / PDF 拖到这里'
    dropHint = '可多选，文件夹会递归找。PDF 只能叠文字水印（不烧像素）'
    colFile = '文件'; colType = '类型'; colStatus = '状态'; colSize = '大小'
    add = '添加文件…'; remove = '移除选中'; clear = '清空'; none = '还没有文件'
    count = '{0} 份 · {1:N1} MB'
    opacity = '浓度'; pct = '%'; fav = '常用'; tiles = '版式'; size = '字号'
    tilesAuto = '自动'; tilesSparse = '疏 3×2'; tilesDense = '密 3×3'
    contactRow = '中间联系行'; quality = '烧像素质量'
    force = '覆盖已有'; outDir = '输出到 成品\'; textBtn = '水印文案…'
    textDefault = '默认文案'; textCurrent = '当前：{0}'
    search = '加水印 · 可搜索版'; burn = '烧像素 · 打印版'
    log = '运行日志'; openDir = '打开输出目录'; ready = '就绪'
    processing = '处理中…'; busy = '处理中…'; busyBurn = '烧像素中…（17 页约 15 秒）'
    done = '完成 · 用时 {0:N0} 秒'; someFailed = '有文件失败，看上面的日志'
    statusOk = '完成'; statusFail = '失败'; statusWait = '待处理'
    needFiles = '先把 HTML 或 PDF 拖进来，或点「添加文件…」。'
    pdfBurnTitle = '水印工坊'
    pdfBurnMsg = "PDF 没有源文件，只能叠文字水印（不做烧像素）。`n继续吗？"
    textDlg = '水印文案'
    fName = '名字（斜纹大字）'; fContact = '中间联系行'; fHeadL = '页眉左'
    fHeadR = '页眉右'; fFoot = '页脚'
    hint = '页眉左留空 = 自动用「编辑：名字」；其余留空 = 用默认。'
    reset = '恢复默认'; save = '保存'; cancel = '取消'
    closeBusy = '还在处理，真的关掉？'
    errPython = "没找到 Python 3。`n装一个，或把 python.exe 加进 PATH。"
    preview = '预览…'; previewTitle = '预览 · 当前设置'
    previewNote = '示意图，实际排版以源文件为准'
    close = '关闭'
    previewSampleTitle = '示例标题 · 第一章'
    previewLine = '这一段是示例正文，用来演示水印压在文字上的疏密和大小。'
    langBtn = 'EN'
  }
  en = @{
    title = 'Watermark Studio'
    sub = 'Drop HTML / PDF files; density and text are adjustable and remembered.'
    drop = 'Drop HTML / PDF here'
    dropHint = 'Multiple files or folders. PDFs get a text-layer watermark only.'
    colFile = 'File'; colType = 'Type'; colStatus = 'Status'; colSize = 'Size'
    add = 'Add files…'; remove = 'Remove'; clear = 'Clear'; none = 'No files yet'
    count = '{0} file(s) · {1:N1} MB'
    opacity = 'Density'; pct = '%'; fav = 'Recent'; tiles = 'Pattern'; size = 'Size'
    tilesAuto = 'Auto'; tilesSparse = 'Sparse 3×2'; tilesDense = 'Dense 3×3'
    contactRow = 'Contact row'; quality = 'Burn quality'
    force = 'Overwrite'; outDir = 'Save to 成品\'; textBtn = 'Text…'
    textDefault = 'default text'; textCurrent = 'text: {0}'
    search = 'Watermark · searchable'; burn = 'Burn · print copy'
    log = 'Log'; openDir = 'Open output folder'; ready = 'Ready'
    processing = 'working…'; busy = 'Working…'; busyBurn = 'Burning… (~15 s for 17 pages)'
    done = 'Done · {0:N0}s'; someFailed = 'Some files failed — see the log'
    statusOk = 'done'; statusFail = 'failed'; statusWait = 'queued'
    needFiles = 'Drop HTML or PDF files first, or click "Add files…".'
    pdfBurnTitle = 'Watermark Studio'
    pdfBurnMsg = "PDFs have no source HTML, so only a text-layer watermark is possible.`nContinue?"
    textDlg = 'Watermark text'
    fName = 'Name (diagonal)'; fContact = 'Contact row'; fHeadL = 'Header left'
    fHeadR = 'Header right'; fFoot = 'Footer'
    hint = 'Header left empty = "编辑：name"; other empty fields = defaults.'
    reset = 'Reset'; save = 'Save'; cancel = 'Cancel'
    closeBusy = 'Still working — close anyway?'
    errPython = "Python 3 not found.`nInstall it, or put python.exe on PATH."
    preview = 'Preview…'; previewTitle = 'Preview · current settings'
    previewNote = 'Approximate; the real layout comes from the source file.'
    close = 'Close'
    previewSampleTitle = 'Sample heading · Chapter 1'
    previewLine = 'Sample body text, showing how dense and how large the watermark looks.'
    langBtn = '中文'
  }
}

# ---------- 配置 ----------
$DEFAULTS = [ordered]@{
  name = '作者名'; contact = 'QQ 000000　数学交流群 000000'
  head_l = ''; head_r = ''; foot = ''
  opacity = 14; tiles = 'auto'; contact_row = $false; size = 46
  opacities = @(10, 14, 30); lang = ''
}

function Load-Cfg {
  $out = [pscustomobject]$DEFAULTS
  $path = if (Test-Path -LiteralPath $CFG_FILE) { $CFG_FILE } elseif (Test-Path -LiteralPath $LEGACY_CFG) { $LEGACY_CFG } else { $null }
  if ($path) {
    try {
      $o = Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json
      foreach ($k in $DEFAULTS.Keys) {
        if ($null -ne $o.PSObject.Properties[$k] -and $null -ne $o.$k) { $out.$k = $o.$k }
      }
    } catch { }
  }
  if (-not $out.opacities -or @($out.opacities).Count -eq 0) { $out.opacities = @(10, 14, 30) }
  return $out
}

function Save-Cfg {
  try { ($script:cfg | ConvertTo-Json -Depth 4) | Set-Content -LiteralPath $CFG_FILE -Encoding UTF8 } catch { }
}

$script:cfg = Load-Cfg

# 语言：参数 > 配置 > 系统
$sysLang = [System.Globalization.CultureInfo]::CurrentUICulture.TwoLetterISOLanguageName
$script:lang = ''
if ($UiLang -in 'zh', 'en') { $script:lang = $UiLang }
elseif ($script:cfg.lang -in 'zh', 'en') { $script:lang = $script:cfg.lang }
else { $script:lang = if ($sysLang -eq 'zh') { 'zh' } else { 'en' } }
$script:L = $STR[$script:lang]

if (-not $PY) {
  [System.Windows.Forms.MessageBox]::Show($script:L.errPython, $script:L.title) | Out-Null
  exit 1
}

# ---------- 主题 ----------
$ink = [System.Drawing.Color]::FromArgb(28, 36, 48)
$navy = [System.Drawing.Color]::FromArgb(30, 58, 95)
$copper = [System.Drawing.Color]::FromArgb(160, 106, 59)
$muted = [System.Drawing.Color]::FromArgb(116, 124, 136)
$paper = [System.Drawing.Color]::FromArgb(247, 249, 252)
$fontUI = New-Object System.Drawing.Font('Microsoft YaHei UI', 9)
$fontHi = New-Object System.Drawing.Font('Microsoft YaHei UI', 18, [System.Drawing.FontStyle]::Bold)
$fontMono = New-Object System.Drawing.Font('SimSun', 9)

$form = New-Object System.Windows.Forms.Form
$form.Text = $script:L.title
$form.ClientSize = New-Object System.Drawing.Size(880, 700)
$form.StartPosition = 'CenterScreen'
$form.FormBorderStyle = 'FixedSingle'
$form.MaximizeBox = $false
$form.BackColor = $paper
$form.Font = $fontUI

$title = New-Object System.Windows.Forms.Label
$title.Text = $script:L.title
$title.Font = $fontHi
$title.ForeColor = $navy
$title.AutoSize = $true
$title.Location = New-Object System.Drawing.Point(24, 14)
$form.Controls.Add($title)

$langBtn = New-Object System.Windows.Forms.Button
$langBtn.Text = $script:L.langBtn
$langBtn.Location = New-Object System.Drawing.Point(796, 18)
$langBtn.Size = New-Object System.Drawing.Size(60, 26)
$langBtn.FlatStyle = 'System'
$langBtn.Font = New-Object System.Drawing.Font('Microsoft YaHei UI', 8.5)
$form.Controls.Add($langBtn)

$sub = New-Object System.Windows.Forms.Label
$sub.Text = $script:L.sub
$sub.ForeColor = $muted
$sub.AutoSize = $true
$sub.Location = New-Object System.Drawing.Point(26, 56)
$form.Controls.Add($sub)

# ---------- 拖放区 ----------
$drop = New-Object System.Windows.Forms.Panel
$drop.Location = New-Object System.Drawing.Point(24, 84)
$drop.Size = New-Object System.Drawing.Size(832, 80)
$drop.BackColor = [System.Drawing.Color]::White
$drop.AllowDrop = $true
$drop.Cursor = [System.Windows.Forms.Cursors]::Hand
$drop.Add_Paint({
  param($s, $e)
  $pen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(150, 170, 200), 2)
  $pen.DashStyle = [System.Drawing.Drawing2D.DashStyle]::Dash
  $e.Graphics.DrawRectangle($pen, 3, 3, $s.Width - 8, $s.Height - 8)
  $pen.Dispose()
})
$form.Controls.Add($drop)

$dropTitle = New-Object System.Windows.Forms.Label
$dropTitle.Text = $script:L.drop
$dropTitle.Font = New-Object System.Drawing.Font('Microsoft YaHei UI', 11.5, [System.Drawing.FontStyle]::Bold)
$dropTitle.ForeColor = $navy
$dropTitle.AutoSize = $true
$dropTitle.Location = New-Object System.Drawing.Point(296, 18)
$drop.Controls.Add($dropTitle)

$dropHint = New-Object System.Windows.Forms.Label
$dropHint.Text = $script:L.dropHint
$dropHint.ForeColor = $muted
$dropHint.AutoSize = $true
$dropHint.Location = New-Object System.Drawing.Point(230, 48)
$drop.Controls.Add($dropHint)

# ---------- 文件列表 ----------
$lv = New-Object System.Windows.Forms.ListView
$lv.Location = New-Object System.Drawing.Point(24, 174)
$lv.Size = New-Object System.Drawing.Size(832, 158)
$lv.View = 'Details'
$lv.FullRowSelect = $true
$lv.GridLines = $false
$lv.MultiSelect = $true
$lv.AllowDrop = $true
$lv.BorderStyle = 'FixedSingle'
[void]$lv.Columns.Add($script:L.colFile, 548)
[void]$lv.Columns.Add($script:L.colType, 70)
[void]$lv.Columns.Add($script:L.colStatus, 110)
[void]$lv.Columns.Add($script:L.colSize, 100)
$form.Controls.Add($lv)

function Update-Count {
  $n = $lv.Items.Count
  $mb = 0.0
  foreach ($it in $lv.Items) { $mb += (Get-Item -LiteralPath $it.Tag).Length }
  $countLabel.Text = if ($n -eq 0) { $script:L.none } else { ($script:L.count -f $n, ($mb / 1MB)) }
}

function Add-Path([string]$p) {
  if ([string]::IsNullOrWhiteSpace($p)) { return }
  $item = Get-Item -LiteralPath $p -ErrorAction SilentlyContinue
  if (-not $item) { return }
  $files = @()
  if ($item.PSIsContainer) {
    $files = Get-ChildItem -LiteralPath $item.FullName -Recurse -File -ErrorAction SilentlyContinue |
      Where-Object { $_.Extension -in '.html', '.htm', '.pdf' }
  } elseif ($item.Extension -in '.html', '.htm', '.pdf') {
    $files = @($item)
  }
  foreach ($f in $files) {
    if ($f.Name -match '_水印版|_打印版') { continue }
    if ($script:seenFiles.ContainsKey($f.FullName)) { continue }
    $script:seenFiles[$f.FullName] = $true
    $it = New-Object System.Windows.Forms.ListViewItem($f.Name)
    $kind = if ($f.Extension -eq '.pdf') { 'PDF' } else { 'HTML' }
    [void]$it.SubItems.Add($kind)
    [void]$it.SubItems.Add($script:L.statusWait)
    [void]$it.SubItems.Add(('{0:N0} KB' -f ($f.Length / 1KB)))
    $it.Tag = $f.FullName
    [void]$lv.Items.Add($it)
  }
  Update-Count
}

$script:seenFiles = @{}

function Enable-Drop($ctrl) {
  $ctrl.AllowDrop = $true
  $ctrl.Add_DragEnter({
    param($s, $e)
    if ($e.Data.GetDataPresent([System.Windows.Forms.DataFormats]::FileDrop)) { $e.Effect = 'Copy' }
  })
  $ctrl.Add_DragDrop({
    param($s, $e)
    foreach ($p in $e.Data.GetData([System.Windows.Forms.DataFormats]::FileDrop)) { Add-Path $p }
  })
}

Enable-Drop $drop
Enable-Drop $dropTitle
Enable-Drop $dropHint
Enable-Drop $lv
Enable-Drop $form

# ---------- 第一行 ----------
$btnAdd = New-Object System.Windows.Forms.Button
$btnAdd.Text = $script:L.add
$btnAdd.Location = New-Object System.Drawing.Point(24, 340)
$btnAdd.Size = New-Object System.Drawing.Size(96, 28)
$form.Controls.Add($btnAdd)

$btnDel = New-Object System.Windows.Forms.Button
$btnDel.Text = $script:L.remove
$btnDel.Location = New-Object System.Drawing.Point(128, 340)
$btnDel.Size = New-Object System.Drawing.Size(88, 28)
$form.Controls.Add($btnDel)

$btnClear = New-Object System.Windows.Forms.Button
$btnClear.Text = $script:L.clear
$btnClear.Location = New-Object System.Drawing.Point(224, 340)
$btnClear.Size = New-Object System.Drawing.Size(64, 28)
$form.Controls.Add($btnClear)

$countLabel = New-Object System.Windows.Forms.Label
$countLabel.Text = $script:L.none
$countLabel.ForeColor = $muted
$countLabel.AutoSize = $true
$countLabel.Location = New-Object System.Drawing.Point(302, 346)
$form.Controls.Add($countLabel)

# ---------- 第二行：浓度 / 常用 / 版式 / 联系行 ----------
$lblOpacity = New-Object System.Windows.Forms.Label
$lblOpacity.Text = $script:L.opacity
$lblOpacity.AutoSize = $true
$lblOpacity.Location = New-Object System.Drawing.Point(24, 382)
$form.Controls.Add($lblOpacity)

$numOpacity = New-Object System.Windows.Forms.NumericUpDown
$numOpacity.Minimum = 3
$numOpacity.Maximum = 45
$numOpacity.Value = [math]::Max(3, [math]::Min(45, [int]$script:cfg.opacity))
$numOpacity.Location = New-Object System.Drawing.Point(62, 378)
$numOpacity.Size = New-Object System.Drawing.Size(54, 26)
$form.Controls.Add($numOpacity)

$lblPct = New-Object System.Windows.Forms.Label
$lblPct.Text = $script:L.pct
$lblPct.AutoSize = $true
$lblPct.Location = New-Object System.Drawing.Point(120, 382)
$form.Controls.Add($lblPct)

$lblFav = New-Object System.Windows.Forms.Label
$lblFav.Text = $script:L.fav
$lblFav.AutoSize = $true
$lblFav.Location = New-Object System.Drawing.Point(148, 382)
$form.Controls.Add($lblFav)

$comboFav = New-Object System.Windows.Forms.ComboBox
$comboFav.DropDownStyle = 'DropDownList'
$comboFav.Location = New-Object System.Drawing.Point(190, 378)
$comboFav.Size = New-Object System.Drawing.Size(104, 26)
$form.Controls.Add($comboFav)

$lblSize = New-Object System.Windows.Forms.Label
$lblSize.Text = $script:L.size
$lblSize.AutoSize = $true
$lblSize.Location = New-Object System.Drawing.Point(300, 382)
$form.Controls.Add($lblSize)

$numSize = New-Object System.Windows.Forms.NumericUpDown
$numSize.Minimum = 24
$numSize.Maximum = 90
$numSize.Value = [math]::Max(24, [math]::Min(90, [int]$script:cfg.size))
$numSize.Location = New-Object System.Drawing.Point(338, 378)
$numSize.Size = New-Object System.Drawing.Size(54, 26)
$form.Controls.Add($numSize)

$lblTiles = New-Object System.Windows.Forms.Label
$lblTiles.Text = $script:L.tiles
$lblTiles.AutoSize = $true
$lblTiles.Location = New-Object System.Drawing.Point(308, 382)
$form.Controls.Add($lblTiles)

$comboTiles = New-Object System.Windows.Forms.ComboBox
$comboTiles.DropDownStyle = 'DropDownList'
$comboTiles.Location = New-Object System.Drawing.Point(348, 378)
$comboTiles.Size = New-Object System.Drawing.Size(116, 26)
[void]$comboTiles.Items.AddRange(@($script:L.tilesAuto, $script:L.tilesSparse, $script:L.tilesDense))
$comboTiles.SelectedIndex = switch ($script:cfg.tiles) { '3x2' { 1 } '3x3' { 2 } default { 0 } }
$form.Controls.Add($comboTiles)

$chkContact = New-Object System.Windows.Forms.CheckBox
$chkContact.Text = $script:L.contactRow
$chkContact.AutoSize = $true
$chkContact.Location = New-Object System.Drawing.Point(478, 380)
$chkContact.Checked = [bool]$script:cfg.contact_row
$form.Controls.Add($chkContact)

# ---------- 第三行 ----------
$lblQ = New-Object System.Windows.Forms.Label
$lblQ.Text = $script:L.quality
$lblQ.AutoSize = $true
$lblQ.ForeColor = $muted
$lblQ.Location = New-Object System.Drawing.Point(24, 418)
$form.Controls.Add($lblQ)

$numQuality = New-Object System.Windows.Forms.NumericUpDown
$numQuality.Minimum = 70
$numQuality.Maximum = 95
$numQuality.Value = 90
$numQuality.Location = New-Object System.Drawing.Point(112, 414)
$numQuality.Size = New-Object System.Drawing.Size(50, 26)
$form.Controls.Add($numQuality)

$chkForce = New-Object System.Windows.Forms.CheckBox
$chkForce.Text = $script:L.force
$chkForce.AutoSize = $true
$chkForce.Location = New-Object System.Drawing.Point(178, 416)
$form.Controls.Add($chkForce)

$chkOut = New-Object System.Windows.Forms.CheckBox
$chkOut.Text = $script:L.outDir
$chkOut.AutoSize = $true
$chkOut.Location = New-Object System.Drawing.Point(290, 416)
$form.Controls.Add($chkOut)

$btnPreview = New-Object System.Windows.Forms.Button
$btnPreview.Text = $script:L.preview
$btnPreview.Location = New-Object System.Drawing.Point(360, 412)
$btnPreview.Size = New-Object System.Drawing.Size(78, 28)
$form.Controls.Add($btnPreview)

$btnText = New-Object System.Windows.Forms.Button
$btnText.Text = $script:L.textBtn
$btnText.Location = New-Object System.Drawing.Point(430, 412)
$btnText.Size = New-Object System.Drawing.Size(104, 28)
$form.Controls.Add($btnText)

$textPreview = New-Object System.Windows.Forms.Label
$textPreview.ForeColor = $muted
$textPreview.AutoSize = $true
$textPreview.Location = New-Object System.Drawing.Point(546, 418)
$form.Controls.Add($textPreview)

# 行内按实际文字宽度顺排（中英文标签宽度差很多，写死 x 会打架）
$y2 = 378
$x = 24
$lblOpacity.Location = New-Object System.Drawing.Point($x, ($y2 + 4)); $x = [int]$lblOpacity.Right + 6
$numOpacity.Location = New-Object System.Drawing.Point($x, $y2); $x = [int]$numOpacity.Right + 4
$lblPct.Location = New-Object System.Drawing.Point($x, ($y2 + 4)); $x = [int]$lblPct.Right + 16
$lblFav.Location = New-Object System.Drawing.Point($x, ($y2 + 4)); $x = [int]$lblFav.Right + 6
$comboFav.Location = New-Object System.Drawing.Point($x, $y2); $x = [int]$comboFav.Right + 18
$lblSize.Location = New-Object System.Drawing.Point($x, ($y2 + 4)); $x = [int]$lblSize.Right + 6
$numSize.Location = New-Object System.Drawing.Point($x, $y2); $x = [int]$numSize.Right + 18
$lblTiles.Location = New-Object System.Drawing.Point($x, ($y2 + 4)); $x = [int]$lblTiles.Right + 6
$comboTiles.Location = New-Object System.Drawing.Point($x, $y2); $x = [int]$comboTiles.Right + 22
$chkContact.Location = New-Object System.Drawing.Point($x, ($y2 + 2))

$y3 = 414
$x = 24
$lblQ.Location = New-Object System.Drawing.Point($x, ($y3 + 4)); $x = [int]$lblQ.Right + 8
$numQuality.Location = New-Object System.Drawing.Point($x, $y3); $x = [int]$numQuality.Right + 16
$chkForce.Location = New-Object System.Drawing.Point($x, ($y3 + 2)); $x = [int]$chkForce.Right + 16
$chkOut.Location = New-Object System.Drawing.Point($x, ($y3 + 2)); $x = [int]$chkOut.Right + 18
$btnPreview.Location = New-Object System.Drawing.Point($x, ($y3 - 2)); $x = [int]$btnPreview.Right + 10
$btnText.Location = New-Object System.Drawing.Point($x, ($y3 - 2)); $x = [int]$btnText.Right + 12
$textPreview.Location = New-Object System.Drawing.Point($x, ($y3 + 2))
# ---------- 两个大按钮 ----------
$btnSearch = New-Object System.Windows.Forms.Button
$btnSearch.Text = $script:L.search
$btnSearch.Location = New-Object System.Drawing.Point(24, 452)
$btnSearch.Size = New-Object System.Drawing.Size(410, 46)
$btnSearch.FlatStyle = 'Flat'
$btnSearch.FlatAppearance.BorderSize = 0
$btnSearch.BackColor = $navy
$btnSearch.ForeColor = [System.Drawing.Color]::White
$btnSearch.Font = New-Object System.Drawing.Font('Microsoft YaHei UI', 10.5, [System.Drawing.FontStyle]::Bold)
$form.Controls.Add($btnSearch)

$btnBurn = New-Object System.Windows.Forms.Button
$btnBurn.Text = $script:L.burn
$btnBurn.Location = New-Object System.Drawing.Point(446, 452)
$btnBurn.Size = New-Object System.Drawing.Size(410, 46)
$btnBurn.FlatStyle = 'Flat'
$btnBurn.FlatAppearance.BorderSize = 1
$btnBurn.FlatAppearance.BorderColor = $copper
$btnBurn.BackColor = [System.Drawing.Color]::White
$btnBurn.ForeColor = $copper
$btnBurn.Font = New-Object System.Drawing.Font('Microsoft YaHei UI', 10.5, [System.Drawing.FontStyle]::Bold)
$form.Controls.Add($btnBurn)

# ---------- 日志 ----------
$logLabel = New-Object System.Windows.Forms.Label
$logLabel.Text = $script:L.log
$logLabel.ForeColor = $muted
$logLabel.AutoSize = $true
$logLabel.Location = New-Object System.Drawing.Point(24, 510)
$form.Controls.Add($logLabel)

$logBox = New-Object System.Windows.Forms.TextBox
$logBox.Location = New-Object System.Drawing.Point(24, 532)
$logBox.Size = New-Object System.Drawing.Size(832, 110)
$logBox.Multiline = $true
$logBox.ReadOnly = $true
$logBox.ScrollBars = 'Vertical'
$logBox.BackColor = [System.Drawing.Color]::White
$logBox.Font = $fontMono
$logBox.BorderStyle = 'FixedSingle'
$form.Controls.Add($logBox)

$btnOpen = New-Object System.Windows.Forms.Button
$btnOpen.Text = $script:L.openDir
$btnOpen.Location = New-Object System.Drawing.Point(24, 652)
$btnOpen.Size = New-Object System.Drawing.Size(150, 28)
$btnOpen.Enabled = $false
$form.Controls.Add($btnOpen)

$status = New-Object System.Windows.Forms.Label
$status.Text = $script:L.ready
$status.ForeColor = $muted
$status.AutoSize = $true
$status.Location = New-Object System.Drawing.Point(160, 658)
$form.Controls.Add($status)

# ---------- 行为 ----------
$script:proc = $null
$script:logFile = $null
$script:errFile = $null
$script:seenChars = 0
$script:logText = ''
$script:started = Get-Date
$script:lastDir = $HERE
$script:suppressFav = $false

$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 250

function Add-Log([string]$t) {
  if ([string]::IsNullOrEmpty($t)) { return }
  # 机器行不进 UI（__WM_DONE__ 是给状态判断用的）
  $t = (($t -split "`r?`n") | Where-Object { $_ -notmatch '^__WM_DONE__' }) -join "`r`n"
  if ([string]::IsNullOrWhiteSpace($t)) { return }
  $logBox.AppendText($t.TrimEnd() + "`r`n")
  $logBox.SelectionStart = $logBox.TextLength
  $logBox.ScrollToCaret()
}

function Sync-Log {
  if (-not $script:logFile -or -not (Test-Path -LiteralPath $script:logFile)) { return }
  try {
    $fs = [System.IO.File]::Open($script:logFile, 'Open', 'Read', 'ReadWrite')
    $sr = New-Object System.IO.StreamReader($fs, [System.Text.Encoding]::UTF8)
    $all = $sr.ReadToEnd()
    $sr.Close(); $fs.Close()
  } catch { return }
  if ($all.Length -gt $script:seenChars) {
    $chunk = $all.Substring($script:seenChars)
    $script:seenChars = $all.Length
    $script:logText += $chunk
    Add-Log $chunk
  }
}

function Update-TextPreview {
  $n = $script:cfg.name
  $textPreview.Text = if ($n -eq '作者名') { $script:L.textDefault } else { ($script:L.textCurrent -f $n) }
}

function Update-Fav {
  $cur = [int]$numOpacity.Value
  $list = @($script:cfg.opacities | ForEach-Object { [int]$_ } |
    Where-Object { $_ -ge 3 -and $_ -le 45 } | Select-Object -Unique)
  if ($list -notcontains $cur) { $list = @($cur) + $list }
  if ($list.Count -gt 6) { $list = $list[0..5] }
  $script:cfg.opacities = $list
  $script:suppressFav = $true
  $comboFav.Items.Clear()
  foreach ($v in $list) { [void]$comboFav.Items.Add("$v%") }
  $idx = $list.IndexOf($cur)
  $comboFav.SelectedIndex = if ($idx -ge 0) { $idx } else { 0 }
  $script:suppressFav = $false
}

function New-TilePoints([string]$spec) {
  $rows = 2; $cols = 3
  if ($spec -eq '3x3') { $rows = 3; $cols = 3 }
  $pts = New-Object System.Collections.ArrayList
  for ($i = 0; $i -lt $rows; $i++) {
    for ($j = 0; $j -lt $cols; $j++) {
      [void]$pts.Add(@((($j + 0.5) * 100 / $cols - 12), (($i + 0.5) * 100 / $rows - 6)))
    }
  }
  return $pts
}

function New-PreviewImage {
  $PW = 495; $PH = 700
  $bmp = New-Object System.Drawing.Bitmap ($PW * 2), ($PH * 2)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
  $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit
  $g.ScaleTransform(2, 2)
  $g.Clear([System.Drawing.Color]::White)
  $border = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(205, 212, 222))
  $g.DrawRectangle($border, 0.5, 0.5, $PW - 1, $PH - 1)

  $mm = $PW / 210.0
  $mx = 15 * $mm; $my = 14 * $mm
  $bodyW = $PW - 2 * $mx
  $factor = $PW / 794.0

  # 水印（先画，正文盖在上面，和 CSS z-index:-1 一致）
  $op = [double]$numOpacity.Value / 100.0
  $v = [int](255 - $op * (255 - 42))
  $wcol = [System.Drawing.Color]::FromArgb(255, $v, $v, $v)
  $wbrush = New-Object System.Drawing.SolidBrush $wcol
  $wmPx = [math]::Max(6, [double]$numSize.Value * $factor)
  $wmFont = New-Object System.Drawing.Font('SimSun', $wmPx, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Pixel)
  $tiles = if ($comboTiles.SelectedIndex -eq 2) { '3x3' } else { '3x2' }
  foreach ($pt in (New-TilePoints $tiles)) {
    $px = $PW * $pt[0] / 100.0
    $py = $PH * $pt[1] / 100.0
    $ms = $g.MeasureString($script:cfg.name, $wmFont)
    $st = $g.Save()
    $g.TranslateTransform([float]$px, [float]$py)
    $g.RotateTransform(-45)
    $g.DrawString($script:cfg.name, $wmFont, $wbrush, [float](-$ms.Width / 2), [float](-$ms.Height / 2))
    $g.Restore($st)
  }
  if ($chkContact.Checked) {
    $cPx = [math]::Max(6, 24 * $factor)
    $cFont = New-Object System.Drawing.Font('SimSun', $cPx, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Pixel)
    $cms = $g.MeasureString($script:cfg.contact, $cFont)
    $g.DrawString($script:cfg.contact, $cFont, $wbrush, [float](($PW - $cms.Width) / 2), [float]($PH * 0.5))
  }

  # 假正文
  $fTitle = New-Object System.Drawing.Font('Microsoft YaHei UI', 15, [System.Drawing.FontStyle]::Bold)
  $fBody = New-Object System.Drawing.Font('Microsoft YaHei UI', 8)
  $bodyBrush = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(40, 48, 60))
  $g.DrawString($script:L.previewSampleTitle, $fTitle, $bodyBrush, [float]$mx, [float]($my + 4))
  $rect = New-Object System.Drawing.RectangleF ([float]$mx), ([float]($my + 40)), ([float]$bodyW), ([float]($PH - $my * 2 - 80))
  $paragraph = (($script:L.previewLine + ' ') * 6)
  $g.DrawString($paragraph, $fBody, $bodyBrush, $rect)

  # 页眉页脚
  $hf = New-Object System.Drawing.Font('Microsoft YaHei UI', 7.5)
  $grey = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(150, 150, 150))
  $hl = if ($script:cfg.head_l) { $script:cfg.head_l } else { '编辑：' + $script:cfg.name }
  $hr = if ($script:cfg.head_r) { $script:cfg.head_r } else { 'QQ：000000　数学交流群：000000' }
  $ft = if ($script:cfg.foot) { $script:cfg.foot } else { '内部学习资料，个人整理不易请勿盗印！' }
  $g.DrawString($hl, $hf, $grey, [float]($mx * 0.7), [float]($my * 0.35))
  $rw = $g.MeasureString($hr, $hf)
  $g.DrawString($hr, $hf, $grey, [float]($PW - $mx * 0.7 - $rw.Width), [float]($my * 0.35))
  $fw = $g.MeasureString($ft, $hf)
  $g.DrawString($ft, $hf, $grey, [float](($PW - $fw.Width) / 2), [float]($PH - 22))
  $g.DrawString('1 / 1', $hf, $grey, [float]($PW - $mx * 0.7 - 18), [float]($PH - 22))

  $g.Dispose()
  return $bmp
}

function Set-Busy([bool]$busy) {
  $btnSearch.Enabled = -not $busy
  $btnBurn.Enabled = -not $busy
  $btnAdd.Enabled = -not $busy
  $btnDel.Enabled = -not $busy
  $btnClear.Enabled = -not $busy
  $numOpacity.Enabled = -not $busy
  $numSize.Enabled = -not $busy
  $comboFav.Enabled = -not $busy
  $comboTiles.Enabled = -not $busy
  $chkContact.Enabled = -not $busy
  $numQuality.Enabled = -not $busy
  $chkForce.Enabled = -not $busy
  $chkOut.Enabled = -not $busy
  $btnText.Enabled = -not $busy
  $btnPreview.Enabled = -not $busy
  $lv.Enabled = -not $busy
  $drop.AllowDrop = -not $busy
}

function Start-Work([bool]$burn) {
  if ($script:proc -and -not $script:proc.HasExited) { return }
  $files = @()
  foreach ($it in $lv.Items) { $files += [string]$it.Tag }
  if ($files.Count -eq 0) {
    [System.Windows.Forms.MessageBox]::Show($script:L.needFiles, $script:L.title) | Out-Null
    return
  }
  $hasPdf = $false
  foreach ($f in $files) { if ([IO.Path]::GetExtension($f) -eq '.pdf') { $hasPdf = $true } }
  if ($burn -and $hasPdf) {
    $r = [System.Windows.Forms.MessageBox]::Show($script:L.pdfBurnMsg, $script:L.pdfBurnTitle, 'YesNo', 'Information')
    if ($r -ne 'Yes') { return }
  }

  $op = [double]$numOpacity.Value / 100.0
  $a = @('-X', 'utf8', $BATCH) + $files
  $a += @('--opacity', ('{0:0.###}' -f $op), '--size', [string]$numSize.Value, '--lang', $script:lang)
  if ($burn) { $a += @('--burn', '--quality', [string]$numQuality.Value) }
  $tiles = switch ($comboTiles.SelectedIndex) { 1 { '3x2' } 2 { '3x3' } default { '' } }
  if ($tiles) { $a += @('--tiles', $tiles) }
  if ($chkContact.Checked) { $a += '--contact-row' }
  if ($script:cfg.name) { $a += @('--name', $script:cfg.name) }
  if ($script:cfg.contact) { $a += @('--contact', $script:cfg.contact) }
  if ($script:cfg.head_l) { $a += @('--head-left', $script:cfg.head_l) }
  if ($script:cfg.head_r) { $a += @('--head-right', $script:cfg.head_r) }
  if ($script:cfg.foot) { $a += @('--foot', $script:cfg.foot) }
  if ($chkForce.Checked) { $a += '--force' }
  if ($chkOut.Checked) { $a += @('--out', (Join-Path $HERE '成品')) }
  $line = ($a | ForEach-Object { '"' + $_ + '"' }) -join ' '
  try { Set-Content -LiteralPath (Join-Path $WORKTMP 'last_cmd.txt') -Value $line -Encoding UTF8 } catch { }
  $script:lastDir = if ($chkOut.Checked) { Join-Path $HERE '成品' } else { Split-Path -Parent $files[0] }

  $script:cfg.opacity = [int]$numOpacity.Value
  $script:cfg.size = [int]$numSize.Value
  $script:cfg.tiles = if ($tiles) { $tiles } else { 'auto' }
  $script:cfg.contact_row = [bool]$chkContact.Checked
  Update-Fav
  Save-Cfg

  $script:logFile = Join-Path $WORKTMP ('log_' + [guid]::NewGuid().ToString('N') + '.txt')
  $script:errFile = $script:logFile + '.err'
  $script:seenChars = 0
  $script:logText = ''
  Set-Content -LiteralPath $script:logFile -Value '' -Encoding UTF8
  $logBox.Clear()
  Add-Log ('> ' + $line)
  Add-Log ''
  try {
    $script:proc = Start-Process -FilePath $PY -ArgumentList $line -NoNewWindow -PassThru `
      -RedirectStandardOutput $script:logFile -RedirectStandardError $script:errFile
  } catch {
    Add-Log ('start failed: ' + $_.Exception.Message)
    return
  }
  $script:started = Get-Date
  Set-Busy $true
  foreach ($it in $lv.Items) { $it.SubItems[2].Text = $script:L.processing }
  $status.Text = if ($burn) { $script:L.busyBurn } else { $script:L.busy }
  $btnOpen.Enabled = $false
  $timer.Start()
}

$timer.Add_Tick({
  if (-not $script:proc) { return }
  Sync-Log
  if ($script:proc.HasExited) {
    $timer.Stop()
    Start-Sleep -Milliseconds 120
    Sync-Log
    if ($script:errFile -and (Test-Path -LiteralPath $script:errFile)) {
      $errText = (Get-Content -LiteralPath $script:errFile -Raw -Encoding UTF8)
      if ($errText -and $errText.Trim()) { Add-Log $errText.Trim() }
    }
    $m = [regex]::Match($script:logText, '__WM_DONE__ total=(\d+) ok=(\d+) fail=(\d+)')
    $ok = $false
    if ($m.Success) { $ok = ([int]$m.Groups[3].Value -eq 0) }
    $script:proc = $null
    Set-Busy $false
    $secs = ((Get-Date) - $script:started).TotalSeconds
    foreach ($it in $lv.Items) { $it.SubItems[2].Text = if ($ok) { $script:L.statusOk } else { $script:L.statusFail } }
    $status.Text = if ($ok) { $script:L.done -f $secs } else { $script:L.someFailed }
    $btnOpen.Enabled = $true
    Add-Log ''
    Add-Log ('—— ' + ($script:L.done -f $secs) + ' ——')
  }
})

$btnAdd.Add_Click({
  $dlg = New-Object System.Windows.Forms.OpenFileDialog
  $dlg.Filter = 'HTML / PDF (*.html;*.htm;*.pdf)|*.html;*.htm;*.pdf|All files (*.*)|*.*'
  $dlg.Multiselect = $true
  if ($dlg.ShowDialog() -eq 'OK') { foreach ($p in $dlg.FileNames) { Add-Path $p } }
})

$btnDel.Add_Click({
  foreach ($it in @($lv.SelectedItems)) {
    $script:seenFiles.Remove([string]$it.Tag)
    $lv.Items.Remove($it)
  }
  Update-Count
})

$btnClear.Add_Click({
  $lv.Items.Clear()
  $script:seenFiles = @{}
  Update-Count
})

$btnPreview.Add_Click({
  try { Set-Content -LiteralPath (Join-Path $WORKTMP "pv_dbg.txt") -Value "click" -Encoding UTF8 } catch { }
  $dlg = New-Object System.Windows.Forms.Form
  $dlg.Text = $script:L.previewTitle
  $dlg.ClientSize = New-Object System.Drawing.Size(540, 780)
  $dlg.StartPosition = 'CenterParent'
  $dlg.FormBorderStyle = 'FixedDialog'
  $dlg.MaximizeBox = $false
  $dlg.MinimizeBox = $false
  $dlg.Font = $fontUI
  $dlg.BackColor = $paper

  $note = New-Object System.Windows.Forms.Label
  $note.Text = $script:L.previewNote
  $note.ForeColor = $muted
  $note.AutoSize = $true
  $note.Location = New-Object System.Drawing.Point(16, 12)
  $dlg.Controls.Add($note)

  $pic = New-Object System.Windows.Forms.PictureBox
  $pic.Location = New-Object System.Drawing.Point(16, 36)
  $pic.Size = New-Object System.Drawing.Size(495, 700)
  $pic.SizeMode = 'Zoom'
  $pic.BorderStyle = 'FixedSingle'
  $pic.BackColor = [System.Drawing.Color]::White
  try { $pic.Image = New-PreviewImage; Add-Content -LiteralPath (Join-Path $WORKTMP "pv_dbg.txt") -Value "drawn" -Encoding UTF8 } catch { Add-Content -LiteralPath (Join-Path $WORKTMP "pv_dbg.txt") -Value ("ERR " + $_.Exception.Message) -Encoding UTF8 }
  $dlg.Controls.Add($pic)

  $ok = New-Object System.Windows.Forms.Button
  $ok.Text = $script:L.close
  $ok.Location = New-Object System.Drawing.Point(430, 746)
  $ok.Size = New-Object System.Drawing.Size(90, 26)
  $ok.DialogResult = 'OK'
  $dlg.Controls.Add($ok)
  $dlg.AcceptButton = $ok

  $sw = [System.Diagnostics.Stopwatch]::StartNew()
  try { $res = $dlg.ShowDialog($form); Add-Content -LiteralPath (Join-Path $WORKTMP "pv_dbg.txt") -Value ("closed res=$res in " + $sw.ElapsedMilliseconds + "ms") -Encoding UTF8 } catch { Add-Content -LiteralPath (Join-Path $WORKTMP "pv_dbg.txt") -Value ("SHOW ERR " + $_.Exception.Message) -Encoding UTF8 }
  if ($pic.Image) { $pic.Image.Dispose() }
  $dlg.Dispose()
})

$btnOpen.Add_Click({
  if (Test-Path -LiteralPath $script:lastDir) { Start-Process explorer.exe $script:lastDir }
})

$comboFav.Add_SelectedIndexChanged({
  if ($script:suppressFav) { return }
  $txt = [string]$comboFav.SelectedItem
  if ($txt -match '(\d+)') {
    $v = [int]$Matches[1]
    if ($v -ge 3 -and $v -le 45) { $numOpacity.Value = $v }
  }
})

$btnText.Add_Click({
  $dlg = New-Object System.Windows.Forms.Form
  $dlg.Text = $script:L.textDlg
  $dlg.ClientSize = New-Object System.Drawing.Size(560, 300)
  $dlg.StartPosition = 'CenterParent'
  $dlg.FormBorderStyle = 'FixedDialog'
  $dlg.MaximizeBox = $false
  $dlg.MinimizeBox = $false
  $dlg.Font = $fontUI
  $dlg.BackColor = $paper

  $labels = @($script:L.fName, $script:L.fContact, $script:L.fHeadL, $script:L.fHeadR, $script:L.fFoot)
  $boxes = @()
  $y = 16
  foreach ($lb in $labels) {
    $l = New-Object System.Windows.Forms.Label
    $l.Text = $lb
    $l.AutoSize = $true
    $l.Location = New-Object System.Drawing.Point(16, ($y + 4))
    $dlg.Controls.Add($l)
    $tb = New-Object System.Windows.Forms.TextBox
    $tb.Location = New-Object System.Drawing.Point(160, $y)
    $tb.Size = New-Object System.Drawing.Size(380, 24)
    $dlg.Controls.Add($tb)
    $boxes += $tb
    $y += 34
  }
  $boxes[0].Text = [string]$script:cfg.name
  $boxes[1].Text = [string]$script:cfg.contact
  $boxes[2].Text = [string]$script:cfg.head_l
  $boxes[3].Text = [string]$script:cfg.head_r
  $boxes[4].Text = [string]$script:cfg.foot

  $hint = New-Object System.Windows.Forms.Label
  $hint.Text = $script:L.hint
  $hint.ForeColor = $muted
  $hint.AutoSize = $true
  $hint.Location = New-Object System.Drawing.Point(16, 194)
  $dlg.Controls.Add($hint)

  $btnReset = New-Object System.Windows.Forms.Button
  $btnReset.Text = $script:L.reset
  $btnReset.Location = New-Object System.Drawing.Point(16, 230)
  $btnReset.Size = New-Object System.Drawing.Size(90, 30)
  $dlg.Controls.Add($btnReset)

  $btnOk = New-Object System.Windows.Forms.Button
  $btnOk.Text = $script:L.save
  $btnOk.Location = New-Object System.Drawing.Point(340, 230)
  $btnOk.Size = New-Object System.Drawing.Size(96, 30)
  $btnOk.DialogResult = 'OK'
  $dlg.Controls.Add($btnOk)

  $btnCancel = New-Object System.Windows.Forms.Button
  $btnCancel.Text = $script:L.cancel
  $btnCancel.Location = New-Object System.Drawing.Point(444, 230)
  $btnCancel.Size = New-Object System.Drawing.Size(96, 30)
  $btnCancel.DialogResult = 'Cancel'
  $dlg.Controls.Add($btnCancel)

  $btnReset.Add_Click({
    $boxes[0].Text = '作者名'
    $boxes[1].Text = 'QQ 000000　数学交流群 000000'
    $boxes[2].Text = ''
    $boxes[3].Text = ''
    $boxes[4].Text = ''
  })

  $dlg.AcceptButton = $btnOk
  $dlg.CancelButton = $btnCancel
  if ($dlg.ShowDialog($form) -eq 'OK') {
    $script:cfg.name = $boxes[0].Text.Trim()
    $script:cfg.contact = $boxes[1].Text.Trim()
    $script:cfg.head_l = $boxes[2].Text.Trim()
    $script:cfg.head_r = $boxes[3].Text.Trim()
    $script:cfg.foot = $boxes[4].Text.Trim()
    Save-Cfg
    Update-TextPreview
  }
  $dlg.Dispose()
})

$langBtn.Add_Click({
  $script:cfg.lang = if ($script:lang -eq 'zh') { 'en' } else { 'zh' }
  Save-Cfg
  $script:restart = $true
  $form.Close()
})

$form.Add_FormClosing({
  param($s, $e)
  if ($script:proc -and -not $script:proc.HasExited) {
    $r = [System.Windows.Forms.MessageBox]::Show($script:L.closeBusy, $script:L.title, 'YesNo', 'Warning')
    if ($r -ne 'Yes') { $e.Cancel = $true; return }
    try { $script:proc.Kill() } catch { }
  }
})

Update-Fav
Update-TextPreview

# ---------- 高 DPI 缩放（按 96dpi 设计，这里按系统 DPI 放大控件） ----------
$dpi = 96.0
try { $d = [WmDpi]::GetDpiForSystem(); if ($d -ge 96) { $dpi = [double]$d } } catch { }
$scale = $dpi / 96.0
if ([math]::Abs($scale - 1.0) -gt 0.01) {
  $form.Scale((New-Object System.Drawing.SizeF($scale, $scale)))
  # 列表列宽不跟 Scale 走，单独放大；顺便把可能撞车的控件按实际右边界重排
  foreach ($col in $lv.Columns) { $col.Width = [int]($col.Width * $scale) }

  $x3 = [int]$btnOpen.Right + 12; $y3 = [int]$btnOpen.Top + 6
  $status.Location = New-Object System.Drawing.Point($x3, $y3)
  $x4 = [int]$form.ClientSize.Width - [int]$langBtn.Width - 24
  $langBtn.Location = New-Object System.Drawing.Point($x4, 18)
}


if ($AutoRun) {
  Add-Path $AutoRun
  $auto = New-Object System.Windows.Forms.Timer
  $auto.Interval = 700
  $auto.Add_Tick({
    $auto.Stop()
    Start-Work ([bool]$Burn.IsPresent)
  })
  $auto.Start()
}

# 语言切换 = 存盘后重启自己，省得逐个控件刷文案
$script:restart = $false
[void]$form.ShowDialog()
if ($script:restart) {
  Start-Process -FilePath (Join-Path $HERE '水印工坊.bat')
}
