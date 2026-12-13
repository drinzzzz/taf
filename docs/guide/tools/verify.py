#!/usr/bin/env python3.11
"""对账：docs/guide 全部章节 vs 运行库 standard_plugins（只读）。
用法: python3.11 verify.py            # 全量
输出: 通过/不通过清单，退出码 0/1
"""
import json, re, sys, glob, os

GUIDE = '/data/disk1/wwwroot/taf/docs/guide'
CFG = {
    'os': '/tmp/os_cfg.json',
    'ht': '/tmp/cfg_tafs_ht_v1.0.json',
    're': '/tmp/cfg_tafs_re_v1.0.json',
    'ho': '/tmp/cfg_tafs_ho_v1.0.json',
    'ap': '/tmp/cfg_tafs_ap_v1.0.json',
    'mc': '/tmp/cfg_tafs_mc_v1.0.json',
    'pk': '/tmp/cfg_tafs_pk_v1.0.json',
    'of': '/tmp/cfg_tafs_of_v1.0.json',
}
APPLIES = {'os': 'OS', 'ht': 'HT', 're': 'RE', 'ho': 'HO', 'ap': 'AP', 'mc': 'MC', 'pk': 'PK', 'of': 'OF'}

errors, warnings = [], []
seen_ids, total_items, total_chapters = {}, 0, 0

for vol, cfgpath in CFG.items():
    cfg = json.load(open(cfgpath))
    items = cfg['items']
    total_items += len(items)
    files = sorted(glob.glob(f'{GUIDE}/{vol}/*.md'))
    chapters = [c for c in cfg['categories']]
    if len(files) != len(chapters):
        errors.append(f'{vol}: 章文件 {len(files)} ≠ 篇章数 {len(chapters)}')

    texts = {f: open(f).read() for f in files}
    # 1 每条条目必须且只能出现在一章的评分表中
    for it in items:
        hits = [f for f, t in texts.items() if re.search(r'\|\s*' + re.escape(it['id']) + r'\s*\|', t)]
        if len(hits) == 0:
            errors.append(f"{vol}/{it['id']} 缺失")
        elif len(hits) > 1:
            errors.append(f"{vol}/{it['id']} 出现在多章: {hits}")
            continue
        row = [l for l in texts[hits[0]].split('\n') if re.match(r'^\|\s*' + re.escape(it['id']) + r'\s*\|', l)][0]
        cr = {c['score']: c['label'] for c in it['scoring_criteria']}
        for s in (5, 3, 0):
            if cr.get(s, '') not in row:
                errors.append(f"{vol}/{it['id']} {s}分档文字与库不一致")
        if it['name'] not in row:
            errors.append(f"{vol}/{it['id']} 条目名称与库不一致")
        if it['evaluation_method'] not in row:
            errors.append(f"{vol}/{it['id']} 证据方式与库不一致")
        want = '必选' if it['type'] == 'prerequisite' else '可选'
        if want not in row:
            errors.append(f"{vol}/{it['id']} 属性应标「{want}」")

    # 2 权重与满分
    wsum = sum(c['weight'] for c in chapters)
    if abs(wsum - 1.0) > 1e-9:
        errors.append(f'{vol}: Σ权重 {wsum}')
    for c in chapters:
        its = [i for i in items if i['category'] == c['id']]
        f = [f for f in files if f.split('/')[-1].startswith(c['id'] + '-')]
        if not f:
            errors.append(f"{vol}/{c['id']} 无对应文件")
            continue
        t = open(f[0]).read()
        m = re.search(r'\| 维度权重 \| \**([\d.]+)', t)
        if not m or abs(float(m.group(1)) - c['weight']) > 1e-9:
            errors.append(f"{vol}/{c['id']} 维度权重标注 {m.group(1) if m else '缺失'} ≠ {c['weight']}")
        m = re.search(r'\| 维度满分 \| \**(\d+)', t)
        if not m or int(m.group(1)) != sum(i['score_max'] for i in its):
            errors.append(f"{vol}/{c['id']} 维度满分标注异常")
        m = re.search(r'\| 条目数 \| (\d+)（必选 (\d) · 可选 (\d)）', t)
        pre = sum(1 for i in its if i['type'] == 'prerequisite')
        if not m or (int(m.group(1)), int(m.group(2)), int(m.group(3))) != (len(its), pre, len(its) - pre):
            errors.append(f"{vol}/{c['id']} 条目数标注异常")

    # 3 front matter
    for f in files:
        t = open(f).read()
        fm = t.split('---')[1] if t.startswith('---') else ''
        cid = re.search(r'^id:\s*(\S+)', fm, re.M)
        if not cid:
            errors.append(f'{f} 缺 front-matter id')
        else:
            if cid.group(1) in seen_ids:
                errors.append(f'ID 重复 {cid.group(1)}')
            seen_ids[cid.group(1)] = f
            if not cid.group(1).startswith(vol + '-'):
                errors.append(f'{f} id {cid.group(1)} 前缀不符')
        if f'applies_to: [{APPLIES[vol]}]' not in fm:
            errors.append(f'{f} applies_to 应为 [{APPLIES[vol]}]')
        total_chapters += 1

print(f'章节 {total_chapters}（公共篇 4 个未计入本脚本）｜条目 {total_items}')
if errors:
    print('❌ 不通过', len(errors))
    for e in errors[:40]:
        print('  -', e)
    sys.exit(1)
print('✅ 全部通过')
