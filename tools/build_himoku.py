"""費目別の「似た市との差」（data/himoku.json）を作り、index.html に埋め込む。

令和6年度の決算を、目的別（何のために）と性質別（何に）に分け、住民1人あたりの円にする。
比べる相手は、同じ類似団体区分で総務省が平均の計算に使った124市の中央値と、build_compare.py の4市。
市の分析コメントは「財政状況資料集」（長野県が公開するExcel）の分析欄を、このページで要約したもの。
    python3 tools/build_himoku.py
"""
import json
import statistics

import openpyxl

from build_compare import GROUP, KESSAN, KOMORO, ROOT, RUIJI, RUIJI_LIST, fetch, load_table, num, pick
from embed import embed

# (キー, 表示名, 見出しの正規表現のリスト)。最後の「その他」は総額との差で出す
MOKU = [
    ('somu', '総務費', [r'^二/総務費$']), ('minsei', '民生費', [r'^三/民生費$']), ('eisei', '衛生費', [r'^四/衛生費$']),
    ('rodo', '労働費', [r'^五労働費/1/失業対策費$', r'^2/労働諸費$']), ('norin', '農林水産業費', [r'^六/農林水産業費$']),
    ('shoko', '商工費', [r'^七/商工費$']), ('doboku', '土木費', [r'^八/土木費$']), ('shobo', '消防費', [r'^九/消防費$']),
    ('kyoiku', '教育費', [r'^十/教育費$']), ('kosai', '公債費', [r'^十二/公債費$']), ('gikai', '議会費', [r'^一/議会費$']),
]
SEI = [
    ('jinken', '人件費', [r'^一/人件費$']), ('fujo', '扶助費', [r'^四/扶助費$']), ('kosai', '公債費', [r'^九/公債費$']),
    ('bukken', '物件費', [r'^二/物件費$']), ('iji', '維持補修費', [r'^三/維持補修費$']), ('hojo', '補助費等', [r'^五/補助費等$']),
    ('kensetsu', '普通建設事業費', [r'^六/普通建設事業費$']), ('kuridashi', '繰出金', [r'^十三/繰出金$']),
    ('tsumitate', '積立金', [r'^十/積立金$']), ('kashitsuke', '貸付金', [r'^十二/貸付金$']),
]

SRC = 'https://www.pref.nagano.lg.jp/shichoson/kensei/shichoson/zaise/shiryo/documents/08komoroshi2024.xlsx'
# 市の分析欄の要約。元のシート名を sheet に残す
COMMENTS = [
    {'k': 'moku', 't': '目的別の歳出', 'sheet': '目的別歳出決算分析表', 's': [
        '労働費と商工費のほかは、類似団体の平均より少ない。',
        '労働費が多いのは、中小企業向けの制度融資で地元の企業を支えているため。',
        '商工費が多いのは、動物園の開園100周年に向けた整備工事があったため。前の年度と比べると、特別会計への繰出金が減って下がった。',
        '教育費は前の年度より1人あたり7,300円増えた。国指定の重要文化財の修理が増えたため。']},
    {'k': 'sei', 't': '性質別の歳出', 'sheet': '性質別歳出決算分析表', 's': [
        '貸付金のほかは、類似団体の平均より少ない。',
        '貸付金が多いのは、中小企業向け融資のために金融機関へ預けるお金があるため。',
        '人件費が増えたのは、退職手当が約1.6億円増えたため。',
        '繰出金が減ったのは、前の年度に新しくつくった特別会計への繰り出しが5.4億円減ったため。']},
    {'k': 'keijo', 't': '経常収支比率', 'sheet': '財政比較分析表', 's': [
        '前の年度より0.7ポイント下がったが、まだ高い。',
        '主な理由は、物価の高騰で物件費や維持補修費が高いままなことと、高齢化で社会保障の経費が増えていること。',
        '施設の集約や長寿命化、業務のデジタル化で経費を減らすとしている。']},
    {'k': 'shorai', 't': '将来負担比率', 'sheet': '財政比較分析表', 's': [
        '借金の残高が減り、よくなる方向にある。',
        'ただし、これから予定している小中学校の統合など大きな建設事業で、新しい借金が増え、基金の取り崩しも見込まれるとしている。']},
    {'k': 'shokuin', 't': '職員数', 'sheet': '財政比較分析表', 's': [
        '平成17年度から職員を減らし、令和5年度までに約19％減った。人口千人あたりでは類似団体で5番目に少ない。',
        '職員1人あたりの仕事は増えているとして、令和6年度から9年度までに1.8％ほど増やす計画。']},
]


def per_capita(table, items, pop, total):
    out, used = {}, 0
    for k, _, pats in items:
        v = 0
        for p in pats:
            x = pick(table, p)
            if x is None:
                raise SystemExit(f'見出しが見つからない: {p}')
            v += num(x)
        used += v
        out[k] = round(v * 1000 / pop)
    rest = total - used
    if rest < 0:
        raise SystemExit(f'内訳が総額を超えた: {rest}')
    out['sonota'] = round(rest * 1000 / pop)
    return out


def main():
    ws = openpyxl.load_workbook(fetch(RUIJI_LIST), read_only=True, data_only=True).active
    selected = []
    for r in ws.iter_rows(min_row=4, values_only=True):
        vals = [str(x) for x in r if x is not None]
        if GROUP in vals and '※' not in vals:
            selected.append(vals[0])
    f = KESSAN['R6'][1]
    g, mk, se = load_table(f[0]), load_table(f[2]), load_table(f[3])
    per = {}
    for c in set(selected) | {KOMORO, *RUIJI}:
        pop, total = pick(g[c], r'^住民基本台帳登載人口'), pick(g[c], r'^歳出総額')
        per[c] = {'moku': per_capita(mk[c], MOKU, pop, total), 'sei': per_capita(se[c], SEI, pop, total),
                  'total': round(total * 1000 / pop)}

    out = {'n': len(selected), 'src': SRC, 'comments': COMMENTS,
           'total': {'komoro': per[KOMORO]['total'], 'median': round(statistics.median(per[c]['total'] for c in selected)),
                     'ruiji': {c: per[c]['total'] for c in RUIJI}}}
    for kind, items in (('moku', MOKU), ('sei', SEI)):
        out[kind] = []
        for k, name in [(k, n) for k, n, _ in items] + [('sonota', 'その他')]:
            vals = [per[c][kind][k] for c in selected]
            me = per[KOMORO][kind][k]
            out[kind].append({'k': k, 't': name, 'v': me, 'med': round(statistics.median(vals)),
                              'rank': 1 + sum(v > me for v in vals), 'ruiji': {c: per[c][kind][k] for c in RUIJI}})
    (ROOT / 'data' / 'himoku.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    embed('himoku-data', 'KM_HIMOKU', out)
    for kind in ('moku', 'sei'):
        print(kind)
        for r in out[kind]:
            print(f"  {r['t']}\t{r['v']}\t{r['med']}\t{r['v'] - r['med']:+}\t{r['rank']}位")
    print(out['total'])


if __name__ == '__main__':
    main()
