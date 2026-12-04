"""事業ごとに、小諸市議会の会議録で事業名が出てきた回数と最近の発言を集め、data/gikai.json に書く。

    python3 tools/build_gikai.py        （1事業3〜4秒。結果は tools/.cache/gikai/ に残る）

検索は小諸市議会 会議録検索システム（kaigiroku.net）。komoro-gikai スキルの komoro_gikai.py を使う。
事業名から（ ）と末尾の「事業」を外した語で検索する。検索は語の単位で一致するので、件数は目安。
"""
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = ROOT / 'tools' / '.cache' / 'gikai'
TOOL = pathlib.Path.home() / '.claude/skills/komoro-gikai/scripts/komoro_gikai.py'
SINCE = 2023  # 令和5年以降を数える
SKIP = re.compile(r'人件費|職員|一般管理|事務費|事務局費|公債費|予備費|^議会運営|^元金$|^利子$')


def term(name):
    t = re.sub(r'[（(].*?[）)]', '', name)
    t = re.sub(r'(等)?事業$', '', t)
    return t.strip()


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    pj = json.loads((ROOT / 'data' / 'projects.json').read_text(encoding='utf-8'))
    out = {}
    for p in pj:
        if SKIP.search(p['name']):
            continue
        q = term(p['name'])
        if len(q) < 3:
            continue
        f = CACHE / (re.sub(r'[/\\]', '_', q) + '.json')
        if not f.exists():
            r = subprocess.run([sys.executable, str(TOOL), 'search', q, '--json'], capture_output=True, text=True, timeout=120)
            if r.returncode:
                print('失敗', q, r.stderr[:200], file=sys.stderr)
                continue
            f.write_text(r.stdout, encoding='utf-8')
        d = json.loads(f.read_text(encoding='utf-8'))
        n = sum(y['hit_count'] for y in d.get('by_year', []) if int(y['view_year']) >= SINCE)
        if not n:
            continue
        hits = []
        for s in d.get('schedules', []):
            if int(s['year']) < SINCE:
                continue
            for h in s['hits']:
                hits.append({'when': re.sub(r'\s+', '', s['council']) + ' ' + s['schedule'].split('－')[0],
                             'who': h['speaker'], 'cid': s['council_id'], 'sid': s['schedule_id'], 'mid': h['minute_id']})
                break
            if len(hits) >= 3:
                break
        out[p['id']] = {'q': q, 'n': n, 'hits': hits}
        print(p['id'], q, n, file=sys.stderr)
    (ROOT / 'data' / 'gikai.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    sys.path.insert(0, str(ROOT / 'tools'))
    from embed import embed
    embed('gikai-data', 'KM_GIKAI', out)
    print(len(out), '件を data/gikai.json に書いた')


if __name__ == '__main__':
    main()
