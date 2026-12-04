"""令和8年度一般会計当初予算書から、補助金・助成金・交付金の内訳を抜き出して data/hojo.json に書く。

    curl -L -o r8.pdf https://www.city.komoro.lg.jp/material/files/group/4/R8ippankaikei.pdf
    pdftotext -bbox r8.pdf r8b.html
    python3 tools/build_hojo.py r8b.html

歳出の説明欄（ページ右端の列）で、事業（◎）ごとの節「18 負担金補助及び交付金」の行を読む。
1行に金額がない内訳が1つだけのときは、節の額からほかの内訳を引いた額を入れる。
"""
import html
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
KAN = r'(議会費|総務費|民生費|衛生費|労働費|農林水産業費|商工費|土木費|消防費|教育費|災害復旧費|公債費|諸支出金|予備費)'
HOJO = re.compile(r'補助|助成|奨励|給付金|交付金|支援金')


def clean(n):
    return re.sub(r'\d+' + KAN, '', n.replace(' ', ''))


def main():
    pages = open(sys.argv[1], encoding='utf-8').read().split('<page ')[1:]
    items, block = [], None
    proj = setsu = cur = None

    def close():
        if not block:
            return
        miss = [i for i in block['items'] if i['amount'] is None]
        if len(miss) == 1:
            miss[0]['amount'] = block['total'] - sum(i['amount'] for i in block['items'] if i['amount'] is not None)

    for pno, pg in enumerate(pages, 1):
        ws = [(float(a), float(b), html.unescape(t)) for a, b, t in
              re.findall(r'xMin="([\d.]+)" yMin="([\d.]+)" xMax="[\d.]+"[^>]*>([^<]*)<', pg)]
        ws = [w for w in ws if w[0] >= 590]
        if not any(w[2].startswith(('◎', '・')) for w in ws):
            continue
        rows = {}
        for w in ws:
            k = next((k for k in rows if abs(k - w[1]) < 3), w[1])
            rows.setdefault(k, []).append(w)
        for k in sorted(rows):
            r = sorted(rows[k])
            txt = ' '.join(w[2] for w in r).strip()
            if re.search(r'単位|説\s*明', txt):
                continue
            if txt.startswith('◎'):
                close(); block = None
                m = re.match(r'◎(.+?)\s+([\d,]+)$', txt)
                proj = clean(m.group(1) if m else txt[1:]); setsu = cur = None
                continue
            m = re.match(r'(\d\d)\s+(\D+?)\s+([\d,]+)$', txt)
            if m and r[0][0] < 615:
                close(); setsu = m.group(1); cur = None
                block = {'total': int(m.group(3).replace(',', '')), 'items': []} if setsu == '18' else None
                continue
            if setsu != '18' or not proj:
                continue
            m = re.match(r'・(.*?)\s+([\d,]+)$', txt)
            if m:
                it = {'name': clean(m.group(1)), 'proj': proj, 'amount': int(m.group(2).replace(',', '')), 'page': pno}
                items.append(it); block['items'].append(it); cur = None
                continue
            if txt.startswith('・'):
                cur = {'name': clean(txt[1:]), 'proj': proj, 'amount': None, 'page': pno}
                items.append(cur); block['items'].append(cur)
                continue
            if cur is not None:
                m = re.match(r'(.*?)\s*([\d,]+)$', txt)
                if m:
                    cur['name'] += clean(m.group(1)); cur['amount'] = int(m.group(2).replace(',', '')); cur = None
                else:
                    cur['name'] += clean(txt)
    close()
    names = [x['name'] for x in json.loads((ROOT / 'data' / 'projects.json').read_text(encoding='utf-8'))]
    for i in items:
        if i['proj'] not in names:
            hit = [n for n in names if n.startswith(i['proj'])]
            if len(hit) == 1:
                i['proj'] = hit[0]
    out = []
    for i in items:
        if not HOJO.search(i['name']) or i['amount'] is None:
            continue
        if i['name'] in ('補助金', '交付金', '助成金'):
            i['name'] = i['proj'].replace('事業', '') + '（' + i['name'] + '）'
        out.append(i)
    (ROOT / 'data' / 'hojo.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    sys.path.insert(0, str(ROOT / 'tools'))
    from embed import embed
    embed('hojo-data', 'KM_HOJO', out)
    print(len(out), '件', sum(i['amount'] for i in out), '千円', '金額不明で除外', sum(1 for i in items if HOJO.search(i['name']) and i['amount'] is None))


if __name__ == '__main__':
    main()
