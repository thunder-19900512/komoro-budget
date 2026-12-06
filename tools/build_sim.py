"""令和8年度一般会計当初予算書の説明欄（節ごとの額）から、款ごとの「動かしにくい経費」を集計して
data/sim_seishitsu.json に書く。sim.html（予算を組んでみる）が使う。

    curl -L -o r8.pdf https://www.city.komoro.lg.jp/material/files/group/4/R8ippankaikei.pdf
    pdftotext -bbox r8.pdf r8b.html
    python3 tools/build_sim.py r8b.html

動かしにくい経費として数える節（令和2年度以降の節区分）:
  01報酬 02給料 03職員手当等 04共済費 = 人件費
  19扶助費 = 法律などで決まっている給付
  22償還金利子及割引料 = 借金の返済（公債費）
  27繰出金 = 国民健康保険・介護保険などの特別会計へのルールで決まった繰り出し
さらに、一部事務組合・広域連合への負担金と、企業会計・特別会計への繰出金の事業（事業名で判定）は、
事業の全額を「ほかの団体・会計への負担（futan）」として数える（取り決めで額が決まるため）。
事業（◎）ごとに節の額を拾い、projects.json の事業に突き合わせて款ごとに足す。
"""
import collections
import html
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
FUTAN = re.compile(r'組合|広域連合|会計繰出金|事業会計')
GROUPS = {'jinken': ('01', '02', '03', '04'), 'fujo': ('19',), 'kousai': ('22',), 'kuridashi': ('27',)}


def parse(path):
    tot = collections.defaultdict(collections.Counter)
    proj = None
    for pg in open(path, encoding='utf-8').read().split('<page ')[1:]:
        ws = [(float(a), float(b), html.unescape(t)) for a, b, t in
              re.findall(r'xMin="([\d.]+)" yMin="([\d.]+)" xMax="[\d.]+"[^>]*>([^<]*)<', pg)]
        ws = [w for w in ws if w[0] >= 590]  # 説明欄
        rows = {}
        for w in ws:
            k = next((k for k in rows if abs(k - w[1]) < 3), w[1])
            rows.setdefault(k, []).append(w)
        for k in sorted(rows):
            r = sorted(rows[k])
            txt = ' '.join(w[2] for w in r).strip()
            if txt.startswith('◎'):
                m = re.match(r'◎(.+?)\s+([\d,]+)$', txt)
                proj = (m.group(1) if m else txt[1:]).replace(' ', '')
                continue
            m = re.match(r'(\d\d)\s+(\D+?)\s+([\d,]+)$', txt)
            if m and r[0][0] < 615 and proj:
                tot[proj][m.group(1)] += int(m.group(3).replace(',', ''))
    return tot


def main():
    tot = parse(sys.argv[1])
    pj = json.loads((ROOT / 'data/projects.json').read_text(encoding='utf-8'))
    out = collections.defaultdict(collections.Counter)
    ok = miss = 0
    for p in pj:
        t = tot.get(p['name'])
        if t is None:
            c = [n for n in tot if p['name'].startswith(n) or n.startswith(p['name'])]
            t = tot[c[0]] if len(c) == 1 else None
        if t is None:
            miss += 1
            continue
        ok += sum(t.values()) == p['amount']
        out[p['kan']]['total'] += sum(t.values())
        if FUTAN.search(p['name']):
            out[p['kan']]['futan'] += sum(t.values())
            continue
        for g, codes in GROUPS.items():
            out[p['kan']][g] += sum(t[c] for c in codes)
    res = {k: {g: v[g] for g in ['total', *GROUPS, 'futan']} for k, v in out.items()}
    (ROOT / 'data/sim_seishitsu.json').write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'事業 {len(pj)}件／節の合計が一致 {ok}件／見つからず {miss}件')
    for k, v in res.items():
        hard = sum(v.get(g, 0) for g in list(GROUPS) + ['futan'])
        print(k, v['total'], f'動かしにくい {hard / v["total"] * 100:.0f}%' if v['total'] else '')


if __name__ == '__main__':
    main()
