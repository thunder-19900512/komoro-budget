"""data の JSON を index.html の <script id="..."> に埋め込む共通処理。"""
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent


def embed(tag_id, var, obj):
    p = ROOT / 'index.html'
    html = p.read_text(encoding='utf-8')
    block = f'<script id="{tag_id}">window.{var} = ' + json.dumps(obj, ensure_ascii=False) + ';</script>'
    if f'<script id="{tag_id}">' in html:
        html = re.sub(rf'<script id="{tag_id}">.*?</script>', lambda m: block, html, flags=re.S)
    else:
        html = html.replace('<script id="cmp-data">', block + '\n<script id="cmp-data">', 1)
    p.write_text(html, encoding='utf-8')
