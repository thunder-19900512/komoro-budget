"""data/*.json の検算をして、結果を data/checks.json に書き、index.html に埋め込む。

    python3 tools/check.py

どれか1つでも合わなければ、終了コード1で止まる（埋め込みはする）。
"""
import json
import pathlib
import re
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parent.parent
D = ROOT / 'data'

# 令和8年度一般会計当初予算書の「歳入歳出予算の総額」と前年度（令和7年度当初）の総額（千円）
TOTAL, TOTAL_PREV = 23_700_000, 20_870_000


def load(name):
    return json.loads((D / f'{name}.json').read_text(encoding='utf-8'))


def by(rows, key, val='amount'):
    out = defaultdict(int)
    for r in rows:
        out[r[key]] += r[val]
    return out


def main():
    rk, rko, ek, eko, pj, kk = (load(n) for n in ['rev_kan', 'rev_kou', 'exp_kan', 'exp_kou', 'projects', 'rev_kikin'])
    cmp_ = load('compare')
    card = json.loads((ROOT / 'tools' / 'ref' / 'kessan_card_komoro.json').read_text(encoding='utf-8'))
    josho = json.loads((ROOT / 'tools' / 'ref' / 'josho_tsumitate_komoro.json').read_text(encoding='utf-8'))
    checks = []

    def add(group, label, ok, n, detail=''):
        checks.append({'group': group, 'label': label, 'ok': ok, 'n': n, 'detail': detail})

    g = '令和8年度 当初予算（一般会計）'
    s = sum(r['amount'] for r in rk)
    add(g, '歳入の款の合計＝予算書の総額（237億円）', s == TOTAL, 1, f'{s:,}千円')
    s = sum(r['prev'] for r in rk)
    add(g, '歳入の款の前年度の合計＝令和7年度当初の総額（208.7億円）', s == TOTAL_PREV, 1, f'{s:,}千円')
    s = sum(r['amount'] for r in ek)
    add(g, '歳出の款の合計＝予算書の総額', s == TOTAL, 1, f'{s:,}千円')
    s = sum(r['prev'] for r in ek)
    add(g, '歳出の款の前年度の合計＝令和7年度当初の総額', s == TOTAL_PREV, 1, f'{s:,}千円')
    ok = [r for r in ek if r['kenkoku'] + r['chihousai'] + r['sonota'] + r['ippan'] == r['amount']]
    add(g, '歳出の款ごとに、財源内訳4つ（国県支出金・地方債・その他・一般財源）の合計＝款の額', len(ok) == len(ek), len(ek), f'{len(ok)}/{len(ek)}')
    for side, kan, kou in [('歳入', rk, rko), ('歳出', ek, eko)]:
        sk = by(kou, 'kan')
        tgt = [r for r in kan if r['amount']]
        ok = [r for r in tgt if sk[r['kan']] == r['amount']]
        add(g, f'{side}の款ごとに、項の合計＝款の額', len(ok) == len(tgt), len(tgt), f'{len(ok)}/{len(tgt)}')
    s = sum(p['amount'] for p in pj)
    add(g, f'事業一覧（{len(pj)}件）の合計＝予算書の総額', s == TOTAL, 1, f'{s:,}千円')
    sp = defaultdict(int)
    for p in pj:
        sp[(p['kan'], p['kou'])] += p['amount']
    ok = [r for r in eko if sp[(r['kan'], r['kou'])] == r['amount']]
    add(g, '歳出の項ごとに、事業の合計＝項の額', len(ok) == len(eko), len(eko), f'{len(ok)}/{len(eko)}')
    s = sum(k['amount'] for k in kk)
    kuri = next(r['amount'] for r in rk if r['kan'] == '繰入金')
    add(g, '基金の取り崩しなど（繰入金）の内訳の合計＝繰入金の款の額', s == kuri, 1, f'{s:,}千円')

    g = '決算の比較（総務省 市町村別決算状況調 令和2〜6年度）'
    tg = list(cmp_['names'])
    n, ok = 0, 0
    for c in tg:
        for y in cmp_['years']:
            v = cmp_['series'][c][y]
            n += 1
            ok += v['kikin_total'] == v['kikin_zaicho'] + v['kikin_gensai'] + v['kikin_tokutei']
    add(g, '積立金（基金）の現在高＝財政調整基金＋減債基金＋その他特定目的基金', ok == n, n, f'{ok}/{n}（{len(tg)}団体×{len(cmp_["years"])}年度）')
    # 別の資料（総務省「市町村決算カード」）の小諸市の値と突き合わせる
    pairs = [('zaiseiryoku', '財政力指数'), ('keijo', '経常収支比率'), ('jisshitsu_kosai', '実質公債費比率'),
             ('ssk', '標準財政規模'), ('kikin_zaicho', '財調'), ('kikin_gensai', '減債'), ('kikin_tokutei', '特定目的'),
             ('chihosai', '地方債現在高'), ('tannendo', '単年度収支'), ('jisshitsu_tannendo', '実質単年度収支')]
    n, ok, bad = 0, 0, []
    k = cmp_['komoro']
    for y in cmp_['years']:
        for a, b in pairs:
            n += 1
            if cmp_['series'][k][y][a] == card[y][b]:
                ok += 1
            else:
                bad.append(f'{y} {b}')
    add(g, '小諸市の値が、別の資料（総務省「市町村決算カード」）の値と一致', ok == n, n,
        f'{ok}/{n}（{len(pairs)}項目×{len(cmp_["years"])}年度）' + ('。不一致：' + '、'.join(bad) if bad else ''))

    # 財政調整基金の残高の増減＝決算状況調の積立金＋決算剰余金の積み立て（会議録）−取り崩し
    ys = cmp_['years']
    n, ok, bad = 0, 0, []
    for a, b in zip(ys, ys[1:]):
        va, vb = cmp_['series'][k][a], cmp_['series'][k][b]
        n += 1
        diff = vb['kikin_zaicho'] - va['kikin_zaicho']
        calc = vb['tsumitate'] + josho[b]['amount'] - vb['torikuzushi']
        if diff == calc:
            ok += 1
        else:
            bad.append(f'{b}（差{diff - calc:,}千円）')
    add(g, '小諸市の財政調整基金の残高の増減＝積立金＋決算剰余金の積み立て（議会での説明）−取り崩し', ok == n, n,
        f'{ok}/{n}（{ys[1]}〜{ys[-1]}）' + ('。不一致：' + '、'.join(bad) if bad else ''))

    info = {
        'r7_kessan': sum(1 for p in pj if p.get('r7_kessan') not in (None, '')),
        'r7_budget': sum(1 for p in pj if p.get('r7_budget') not in (None, '')),
        'projects': len(pj),
    }
    out = {'checks': checks, 'info': info, 'josho': josho}
    (D / 'checks.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')

    html = (ROOT / 'index.html').read_text(encoding='utf-8')
    block = '<script id="check-data">window.KM_CHECKS = ' + json.dumps(out, ensure_ascii=False) + ';</script>'
    if '<script id="check-data">' in html:
        html = re.sub(r'<script id="check-data">.*?</script>', lambda m: block, html, flags=re.S)
    else:
        html = html.replace('<script id="cmp-data">', block + '\n<script id="cmp-data">', 1)
    (ROOT / 'index.html').write_text(html, encoding='utf-8')

    for c in checks:
        print('OK ' if c['ok'] else 'NG ', c['label'], c['detail'])
    if not all(c['ok'] for c in checks):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
