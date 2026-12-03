"""research.csv에 이미 있는 네이버 블로그 글을 blog_check 기준으로 다시 점검해 자동조사/blog_check.json에 적어요.
research.csv는 줄을 더하기만 하는 규칙이라 지우지 않고, mvp.html이 이 파일을 보고 기준 미달 글을 화면에서 빼요.
사용법 (작업 폴더에서): python3 자동조사/blog_recheck.py  →  python3 자동조사/build.py
"""
import csv, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blog_check
from datetime import date
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, '자동조사', 'blog_check.json')
old = json.load(open(OUT, encoding='utf-8')) if os.path.exists(OUT) else {}
rows = list(csv.DictReader(open(os.path.join(ROOT, 'research.csv'), encoding='utf-8-sig')))
for r in rows:
    if '블로그' not in r['채널']:
        continue
    link = re.sub(r'[?#].*$', '', r['출처 링크'].strip()).rstrip('/')
    if link in old:
        continue
    good, why = blog_check.judge(link, r['제목 원문'], r['주제·소구 포인트'], r['게시일'])
    old[link] = {'ok': bool(good), 'why': why, 'date': date.today().isoformat(), **(good or {})}
    print(('통과 ' if good else '빼기 ') + why + ' · ' + r['제목 원문'][:30], flush=True)
json.dump(old, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('통과', sum(v['ok'] for v in old.values()), '/', len(old))
