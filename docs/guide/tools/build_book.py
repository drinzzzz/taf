#!/usr/bin/env python3.11
"""TAF 导则合册器：选章清单 → 合册 .md + 合册 .pdf（封面 / 目录带页码 / 页眉 / 页码）。

用法:
    python3.11 tools/build_book.py manifests/full.yaml
    python3.11 tools/build_book.py manifests/os.yaml --out build/

清单（YAML）字段:
    title:    书名（封面主标题，同时作页眉）
    subtitle: 副标题（可空）
    edition:  版本行，如 "第一版 · 2026-10"
    date:     日期（留空取今天）
    chapters: 章 ID 列表，支持 "common/*"、"os/*"、"os-P3"、"A01" 这类写法
    toc_depth: 目录层级，默认 2（部分 → 章）

章 ID 由 chapters.yaml 与公共篇 front matter 提供；本脚本只读章节文件，不改任何正文。
"""
import argparse
import datetime
import html
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

GUIDE = Path(__file__).resolve().parent.parent
PANDOC = '/usr/bin/pandoc'
WEASY = '/usr/local/bin/weasyprint'

COMMON_FILES = [
    ('A01', '01-总则.md'),
    ('A02', '02-术语与定义.md'),
    ('A03', '03-评估方法与等级.md'),
    ('A04', '04-引用标准.md'),
]


def load_registry():
    """返回 {章ID: {title, path, part, order, items, weight}} 与卷顺序。"""
    reg, parts = {}, []
    for cid, fn in COMMON_FILES:
        p = GUIDE / 'common' / fn
        reg[cid] = {'title': read_title(p), 'path': p, 'part': '公共篇', 'order': COMMON_FILES.index((cid, fn))}
    data = yaml.safe_load((GUIDE / 'chapters.yaml').read_text(encoding='utf-8'))
    for vol in sorted(data['volumes'], key=lambda v: v.get('order', 99)):
        parts.append((vol['id'], vol['title']))
        for i, ch in enumerate(vol['chapters']):
            reg[f"{vol['id']}-{ch['id']}"] = {
                'title': ch['title'],
                'path': GUIDE / vol['id'] / ch['file'],
                'part': vol['title'],
                'part_id': vol['id'],
                'order': i,
                'weight': ch.get('weight'),
                'items': ch.get('items'),
            }
    return reg, parts


def read_title(path):
    t = Path(path).read_text(encoding='utf-8')
    m = re.search(r'^title:\s*(.+)$', t.split('---')[1], re.M) if t.startswith('---') else None
    return m.group(1).strip() if m else path.stem


def strip_front_matter(text):
    if text.startswith('---'):
        end = text.find('\n---', 3)
        if end != -1:
            return text[end + 4:].lstrip('\n')
    return text


def select(patterns, reg):
    """展开选择模式，保持清单给定顺序 + 册内 order。"""
    out, unknown = [], []
    for pat in patterns:
        if pat == '*':
            for cid, _ in COMMON_FILES:
                out.append(cid)
            for k in reg:
                if k not in [c for c, _ in COMMON_FILES] and k not in out:
                    out.append(k)
            continue
        if pat == 'common/*':
            for cid, _ in COMMON_FILES:
                if cid not in out:
                    out.append(cid)
            continue
        if pat in reg:
            if pat not in out:
                out.append(pat)
            continue
        if pat.endswith('/*'):
            prefix = pat[:-2]
            hits = [k for k, v in reg.items() if k.startswith(prefix + '-')]
            hits.sort(key=lambda k: reg[k].get('order', 0))
            for h in hits:
                if h not in out:
                    out.append(h)
            continue
        unknown.append(pat)
    if unknown:
        sys.exit(f'未知章 ID: {unknown}')
    if not out:
        sys.exit('未选中任何章节')
    return out


CSS = """
@page {
  size: A4;
  margin: 22mm 19mm 20mm 19mm;
  @top-center { content: string(booktitle); font-size: 8.5pt; color: #7a7a7a; }
  @bottom-center { content: counter(page); font-size: 9pt; color: #666; }
}
@page cover { margin: 0; @top-center { content: none; } @bottom-center { content: none; } }
@page part  { @top-center { content: none; } @bottom-center { content: counter(page); } }
body { font-family: "Noto Serif CJK SC", "Songti SC", serif; font-size: 10.4pt; line-height: 1.78; color: #1b1b1b; }
/* 封面 */
.cover { page: cover; height: 297mm; box-sizing: border-box; padding: 54mm 26mm 26mm; position: relative; }
.cover .kicker { font-size: 10pt; letter-spacing: .28em; color: #6b6b6b; }
.cover h1 { string-set: booktitle content(); font-size: 34pt; line-height: 1.25; margin: 10mm 0 6mm; font-weight: 700; }
.cover .sub { font-size: 12.5pt; color: #3d3d3d; line-height: 1.85; max-width: 122mm; }
.cover .rule { width: 26mm; height: 2.2pt; background: #1b1b1b; margin: 10mm 0; }
.cover .meta { position: absolute; bottom: 30mm; left: 26mm; right: 26mm; font-size: 9.5pt; color: #555; line-height: 1.9; border-top: .6pt solid #d5d0c6; padding-top: 4mm; }
/* 目录 */
.toc { page-break-after: always; }
.toc h1 { font-size: 19pt; margin: 0 0 8mm; border-bottom: 1.2pt solid #1b1b1b; padding-bottom: 2mm; }
.toc .lvl1 { font-weight: 700; margin: 5.5mm 0 1.6mm; font-size: 10.8pt; }
.toc .lvl2 { margin: 1.1mm 0 1.1mm 7mm; font-size: 10pt; }
.toc a { color: #1b1b1b; text-decoration: none; }
.toc a::after { content: leader('.') target-counter(attr(href), page); color: #555; }
/* 分册扉页 */
.partpage { page: part; page-break-before: always; page-break-after: always; padding-top: 92mm; }
.partpage .k { font-size: 9pt; letter-spacing: .3em; color: #777; }
.partpage h1 { font-size: 27pt; margin: 6mm 0 4mm; }
.partpage .d { font-size: 10.5pt; color: #444; margin-top: 8mm; max-width: 118mm; }
/* 正文 */
.chapter { page-break-before: always; }
.chapter h1 { font-size: 19pt; margin: 0 0 6mm; padding-bottom: 2mm; border-bottom: .8pt solid #ccc; }
.chapter h2 { font-size: 12.6pt; margin: 7mm 0 2.5mm; }
.chapter h3 { font-size: 11pt; margin: 5mm 0 2mm; }
.chapter p { margin: 0 0 2.6mm; text-align: justify; text-indent: 2em; }
.chapter blockquote p, .chapter td p, .chapter th p { text-indent: 0; }
.chapter blockquote { margin: 0 0 4mm; padding: 3mm 4mm; background: #f5f3ef; border-left: 2.4pt solid #b9ae9c; color: #333; font-size: 9.8pt; }
.chapter table { border-collapse: collapse; width: 100%; font-size: 8.6pt; line-height: 1.5; margin: 3mm 0 5mm; }
.chapter th, .chapter td { border: .5pt solid #bbb; padding: 1.4mm 1.6mm; vertical-align: top; }
.chapter th { background: #efede8; font-weight: 700; }
.chapter tr:nth-child(even) td { background: #faf9f6; }
.chapter code { font-family: "DejaVu Sans Mono", monospace; font-size: 8.8pt; background: #f2f2f2; padding: 0 .6mm; }
.chapter ul, .chapter ol { margin: 0 0 3mm 5mm; }
.chapter li { margin: 0 0 1.2mm; }
.chapter hr { border: 0; border-top: .5pt solid #ddd; margin: 6mm 0; }
"""


def md_to_html(md_text):
    r = subprocess.run([PANDOC, '-f', 'gfm', '-t', 'html5'], input=md_text,
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr)
    return r.stdout


def build(manifest_path, out_dir):
    man = yaml.safe_load(Path(manifest_path).read_text(encoding='utf-8'))
    reg, parts = load_registry()
    ids = select(man['chapters'], reg)
    title = man['title']
    subtitle = man.get('subtitle') or ''
    edition = man.get('edition') or ''
    date = man.get('date') or datetime.date.today().strftime('%Y-%m-%d')
    name = man.get('name') or Path(manifest_path).stem
    out_dir = Path(out_dir or man.get('out') or (GUIDE / 'build'))
    out_dir.mkdir(parents=True, exist_ok=True)

    # ---- 合册 md ----
    md_parts = [f"# {title}\n"]
    if subtitle:
        md_parts.append(f"> {subtitle}\n")
    md_parts.append(f"> 版本：{edition}　·　生成日期：{date}\n")

    # ---- 合册 html ----
    toc, body = [], []
    current_part = None
    # 副标题过长时按顿号均衡折成两行，避免尾字孤行
    sub_html = html.escape(subtitle)
    if len(subtitle) > 22 and '、' in subtitle:
        mid = len(subtitle) // 2
        cuts = [i for i, c in enumerate(subtitle) if c == '、']
        cut = min(cuts, key=lambda i: abs(i - mid))
        sub_html = html.escape(subtitle[:cut + 1]) + '<br>' + html.escape(subtitle[cut + 1:])
    cover = ('<section class="cover">'
             '<div class="kicker">TAF · TAILORED ACCREDITATION FRAMEWORK</div>'
             f'<h1>{html.escape(title)}</h1>'
             '<div class="rule"></div>'
             f'<div class="sub">{sub_html}</div>'
             f'<div class="meta">{html.escape(edition)}<br>{date}<br>本章册由导则正文自动汇编，抽章合册时页码与目录同步重排。</div>'
             '</section>')
    head = ''
    toc.append('<section class="toc"><h1>目　录</h1>')

    for cid in ids:
        ch = reg[cid]
        text = strip_front_matter(Path(ch['path']).read_text(encoding='utf-8'))
        part = ch['part']
        if part != current_part:
            current_part = part
            part_key = 'common' if part == '公共篇' else ch.get('part_id')
            desc = ''
            if part == '公共篇':
                desc = '适用于全部八套体系：总则、术语、评估方法与引用标准。'
            else:
                desc = f'体系代码 <code>{part_key.upper()}</code>　·　本章册可单独抽取使用'
            body.append(f'<section class="partpage" id="part-{part_key}">'
                        f'<div class="k">PART</div><h1>{html.escape(part)}</h1>'
                        f'<div class="d">{desc}</div></section>')
            md_parts.append(f"\n\n---\n\n# {part}\n")
            toc.append(f'<div class="lvl1"><a href="#part-{part_key}">{html.escape(part)}</a></div>')
        anchor = f'ch-{cid}'
        body.append(f'<section class="chapter" id="{anchor}">{md_to_html(text)}</section>')
        toc.append(f'<div class="lvl2"><a href="#{anchor}">{html.escape(ch["title"])}</a></div>')
        md_parts.append(text.strip() + '\n')
    toc.append('</section>')

    md_path = out_dir / f'{name}.md'
    md_path.write_text('\n'.join(md_parts), encoding='utf-8')

    doc = (f'<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
           f'<title>{html.escape(title)}</title><style>{CSS}</style></head><body>'
           + head + cover + ''.join(toc) + ''.join(body) + '</body></html>')
    html_path = out_dir / f'{name}.html'
    html_path.write_text(doc, encoding='utf-8')

    pdf_path = out_dir / f'{name}.pdf'
    r = subprocess.run([WEASY, str(html_path), str(pdf_path)], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'weasyprint 失败: {r.stderr[-800:]}')
    return md_path, pdf_path, ids


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('manifest')
    ap.add_argument('--out', default=None)
    a = ap.parse_args()
    md, pdf, ids = build(a.manifest, a.out)
    pages = subprocess.run(['pdfinfo', str(pdf)], capture_output=True, text=True).stdout
    pg = re.search(r'^Pages:\s+(\d+)', pages, re.M)
    print(f'章数 {len(ids)}｜{md.name} {md.stat().st_size}B｜{pdf.name} {pdf.stat().st_size}B｜{pg.group(1) if pg else "?"} 页')


if __name__ == '__main__':
    main()
