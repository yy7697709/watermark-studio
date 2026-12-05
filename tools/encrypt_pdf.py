# -*- coding: utf-8 -*-
"""给 PDF 加“只读”权限密码（打开不需要密码，编辑/改页/加注释需要密码）。"""
import sys
import pymupdf

src, dst, pwd = sys.argv[1], sys.argv[2], sys.argv[3]
lock_annot = "--allow-annot" not in sys.argv

perms = (pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_PRINT_HQ |
         pymupdf.PDF_PERM_COPY | pymupdf.PDF_PERM_ACCESSIBILITY)
if not lock_annot:
    perms |= pymupdf.PDF_PERM_ANNOTATE

doc = pymupdf.open(src)
md = dict(doc.metadata)
md["subject"] = "内部学习资料 · 编辑：作者名 · QQ：000000 · 数学交流群：000000"
md["keywords"] = "内部学习资料,作者名,水印"
doc.set_metadata(md)
doc.save(dst, encryption=pymupdf.PDF_ENCRYPT_AES_256,
         owner_pw=pwd, user_pw="", permissions=perms,
         deflate=True, garbage=3)
doc.close()

chk = pymupdf.open(dst)
print(f"{dst}")
print(f"  pages={chk.page_count} encrypted={chk.is_encrypted} needs_pass={chk.needs_pass} "
      f"permissions={chk.permissions}")
names = {pymupdf.PDF_PERM_PRINT: "打印", pymupdf.PDF_PERM_PRINT_HQ: "高质量打印",
         pymupdf.PDF_PERM_MODIFY: "修改内容", pymupdf.PDF_PERM_COPY: "复制",
         pymupdf.PDF_PERM_ANNOTATE: "注释", pymupdf.PDF_PERM_FORM: "填表",
         pymupdf.PDF_PERM_ACCESSIBILITY: "辅助读取", pymupdf.PDF_PERM_ASSEMBLE: "重组页面"}
allowed = [n for f, n in names.items() if chk.permissions & f]
print("  允许:", "、".join(allowed))
