"""compete.json을 mvp.html의 COMPETE 자리에 넣어요 (2026-12-02). 실행: python3 자동조사/embed_compete.py"""
import json, os, re
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = os.path.join(ROOT, '자동조사', 'compete.json'); page = os.path.join(ROOT, 'mvp.html')
d = json.load(open(src, encoding='utf-8'))
# 화면에 안 쓰는 글 제목(t)은 빼서 용량을 줄여요
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from compete import SKIP  # 주식·보험·쇼핑 같은 세부 키워드는 화면에 안 써요
for v in d.get('kw', {}).values():
    for t in v.get('top', []):
        t.pop('t', None)
    v['sub'] = [x for x in v.get('sub', []) if not SKIP.search(x['k'])]
js = json.dumps(d, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
s = open(page, encoding='utf-8').read()
s2, n = re.subn(r'/\*COMPETE\*/.*?/\*END\*/', lambda m: '/*COMPETE*/' + js + '/*END*/', s, count=1, flags=re.S)
assert n == 1, 'COMPETE 자리를 못 찾았어요'
open(page, 'w', encoding='utf-8').write(s2)
print('넣음:', len(d.get('kw', {})), '개 검색어 ·', d.get('조사일'))
