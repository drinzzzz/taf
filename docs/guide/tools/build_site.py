#!/usr/bin/env python3.11
"""TAF 导则公开站构建器：chapters.yaml → MkDocs Material 站点（无鉴权、站内搜索、手机可读）。

用法:
    python3.11 tools/build_site.py            # 生成 site-src + mkdocs.yml + build/site
产物:
    build/site-src/   站点源（各章 md 的副本 + index.md + mkdocs.yml）
    build/site/       静态站根（nginx root 指向这里）
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

GUIDE = Path(__file__).resolve().parent.parent
SRC = GUIDE / 'build' / 'site-src'
OUT = GUIDE / 'build' / 'site'
SITE_URL = 'https://guide.darrin.wang/'

COMMON = [('A01', '01-总则.md', '总则'), ('A02', '02-术语与定义.md', '术语与定义'),
          ('A03', '03-评估方法与等级.md', '评估方法与等级'), ('A04', '04-引用标准.md', '引用标准')]

INDEX = """# TAF 人宠友好空间设计导则

> Tailored Accreditation Framework · 宠物友好空间评估与设计导则
> 版本 1.0 · 2026-10

本导则由公共篇与八套空间体系分册组成，每章可独立阅读，也可按需抽章合册。
全部条文来自运行中的标准库（{total_items} 条），本站与 PDF、Markdown 源同源生成。

## 八套体系

| 代码 | 体系 | 章数 | 条目数 |
|---|---|---|---|
{rows}

## 怎么读

- 先读 **公共篇**：总则、术语、评估方法与等级、引用标准。
- 再读对应体系的**分册**：每章对应一个评估维度，含条目清单、5/3/0 分档判据与核查方法。
- 需要整册时下载 [合册 PDF](pdf/taf-guide-full.pdf){{target=_blank}}（全册 {pages} 页）。
"""


def main():
    data = yaml.safe_load((GUIDE / 'chapters.yaml').read_text(encoding='utf-8'))
    if SRC.exists():
        shutil.rmtree(SRC)
    (SRC / 'common').mkdir(parents=True)
    (SRC / 'pdf').mkdir(parents=True)
    for _, fn, _t in COMMON:
        shutil.copy2(GUIDE / 'common' / fn, SRC / 'common' / fn)

    (SRC / 'assets').mkdir()
    (SRC / 'assets' / 'extra.css').write_text(EXTRA_CSS, encoding='utf-8')
    nav = [{'概览': 'index.md'}, {'公共篇': [{'总则': 'common/01-总则.md'},
                                          {'术语与定义': 'common/02-术语与定义.md'},
                                          {'评估方法与等级': 'common/03-评估方法与等级.md'},
                                          {'引用标准': 'common/04-引用标准.md'}]}]
    rows, total_items, nvol = [], 0, 0
    for vol in sorted(data['volumes'], key=lambda v: v.get('order', 99)):
        d = SRC / vol['id']
        d.mkdir()
        sub, items = [], 0
        for ch in vol['chapters']:
            shutil.copy2(GUIDE / vol['id'] / ch['file'], d / ch['file'])
            sub.append({ch['title']: f"{vol['id']}/{ch['file']}"})
            items += int(ch.get('items') or 0)
        nav.append({vol['title']: sub})
        rows.append(f"| {vol['id'].upper()} | {vol['title']} | {len(vol['chapters'])} | {items} |")
        total_items += items
        nvol += 1

    pdf = GUIDE / 'build' / 'taf-guide-full.pdf'
    if pdf.exists():
        shutil.copy2(pdf, SRC / 'pdf' / pdf.name)
    pages = ''
    if pdf.exists():
        info = subprocess.run(['pdfinfo', str(pdf)], capture_output=True, text=True).stdout
        for line in info.splitlines():
            if line.startswith('Pages:'):
                pages = line.split()[1]
    (SRC / 'index.md').write_text(INDEX.format(total_items=total_items,
                                               rows='\n'.join(rows), pages=pages or '—'),
                                  encoding='utf-8')
    cfg = GUIDE / 'build' / 'mkdocs.yml'
    base = os.environ.get('GUIDE_BASE', SITE_URL)   # 空字符串＝生成相对链接（任意挂载路径可用）
    cfg_text = MKDOCS.format(nav=yaml.safe_dump(nav, allow_unicode=True, sort_keys=False))
    cfg_text = (cfg_text if base else cfg_text.replace(f'site_url: {SITE_URL}\n', ''))
    cfg_text = cfg_text.replace(SITE_URL, base)
    cfg.write_text(cfg_text, encoding='utf-8')
    r = subprocess.run(['mkdocs', 'build', '--clean', '-f', str(cfg), '-d', str(OUT)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout[-1500:], r.stderr[-1500:])
        sys.exit(1)
    print(f'站点已生成：{OUT}（{nvol} 套体系 / {total_items} 条 / PDF {pages or "—"} 页）')


EXTRA_CSS = """/* 中文排版细修：标题均衡断行，避免单字孤行；窄屏表格略放大 */
.md-typeset h1, .md-typeset h2 { text-wrap: balance; }
@media screen and (max-width: 480px) {
  .md-typeset table:not([class]) { font-size: .72rem; }
  .md-typeset h1 { font-size: 1.5rem; }
}
"""

MKDOCS = """site_name: TAF 人宠友好空间设计导则
site_url: {url}
site_description: TAF 人宠友好空间评估与设计导则 · 公共篇与八套体系分册
docs_dir: site-src
site_dir: site
use_directory_urls: true
theme:
  name: material
  language: zh
  palette:
    - media: "(prefers-color-scheme: light)"
      scheme: default
      primary: black
      accent: deep orange
      toggle:
        icon: material/weather-night
        name: 深色模式
    - media: "(prefers-color-scheme: dark)"
      scheme: slate
      primary: black
      accent: deep orange
      toggle:
        icon: material/weather-sunny
        name: 浅色模式
  features:
    - navigation.sections
    - navigation.top
    - navigation.indexes
    - search.suggest
    - search.highlight
    - content.tabs.link
    - toc.follow
markdown_extensions:
  - tables
  - admonition
  - toc:
      permalink: true
      slugify: !!python/object/apply:pymdownx.slugs.slugify
        kwds:
          case: lower
  - attr_list
  - md_in_html
plugins:
  - search:
      lang:
        - zh
        - en
extra_css:
  - assets/extra.css
extra:
  generator: false
nav:
{nav}
""".replace('{url}', SITE_URL)


if __name__ == '__main__':
    main()
