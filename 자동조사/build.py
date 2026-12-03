"""research.csv를 mvp.html에 넣고, 지난 조사 자료를 비교 기준으로 함께 넣는다.

사용법 (작업 폴더에서): python3 자동조사/build.py
  - EMBED      ← research.csv (지금 자료)
  - PREV_EMBED ← 자동조사/기록/research_<지난 조사일>.csv 중 가장 최근 것 (링크 → 조회수)
  - BLOG_CHECK ← 자동조사/blog_check.json (블로그 점검 결과, 기준 미달 글은 화면에서 빠짐)
  - NEW_IDEAS  ← 자동조사/new_titles.json (매주 새로 뜬 영상을 보고 Claude가 쓴 제목)
  - THUMBS     ← 새로 필요한 썸네일만 내려받아 가로 200px로 줄여 넣음
                 (최근 60일 안에 올라온 영상 + '잘 만든 점'이 적힌 영상)
"""
import base64, csv, glob, hashlib, json, os, re, subprocess, tempfile
from datetime import date

ROOT = os.environ.get('MVP_ROOT') or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(ROOT, 'mvp.html')
CSV = os.path.join(ROOT, 'research.csv')
LOG = os.path.join(ROOT, '자동조사', '기록')
NF = '못 찾음'
NEWT = os.path.join(ROOT, '자동조사', 'new_titles.json')


def yt_id(u):
    m = re.search(r'(?:watch\?v=|shorts/|youtu\.be/)([\w-]{11})', u or '')
    return m.group(1) if m else None


def norm(u):
    i = yt_id(u)
    return 'yt:' + i if i else re.sub(r'[?#].*$', '', (u or '').strip()).rstrip('/')


def num(v):
    return int(re.sub(r'[^0-9]', '', v)) if re.search(r'\d', v or '') else None


def replace_line(s, prefix, new_line):
    i = s.index(prefix)
    j = s.index('\n', i)
    return s[:i] + new_line + s[j:]


def main():
    s = open(HTML, encoding='utf-8').read()
    text = open(CSV, encoding='utf-8-sig').read()
    rows = list(csv.reader(text.splitlines()))
    H, R = rows[0], rows[1:]
    ix = {h: i for i, h in enumerate(H)}
    now = max(r[0] for r in R if re.match(r'\d{4}-\d{2}-\d{2}', r[0]))

    # 지금 자료
    s = replace_line(s, 'const EMBED = ', 'const EMBED = ' + json.dumps(text.lstrip('﻿'), ensure_ascii=False) + ';')

    # 지난 자료 (비교 기준)
    prev = None
    olds = sorted(p for p in glob.glob(os.path.join(LOG, 'research_*.csv')) if os.path.basename(p)[9:19] < now)
    if olds:
        pr = list(csv.reader(open(olds[-1], encoding='utf-8-sig')))
        vi = [i for i, h in enumerate(pr[0]) if '조회수' in h][0]
        prev = {'date': os.path.basename(olds[-1])[9:19], 'v': {norm(r[-1]): num(r[vi]) for r in pr[1:]}}
    line = 'const PREV_EMBED=' + json.dumps(prev, ensure_ascii=False, separators=(',', ':')) + ';'
    if 'const PREV_EMBED=' in s:
        s = replace_line(s, 'const PREV_EMBED=', line)
    else:
        s = s.replace('const NF = ', line + '\nconst NF = ', 1)

    # 블로그 점검 결과 (blog_recheck.py가 만든 것) → 기준 미달 블로그는 화면에서 빼요
    bcp = os.path.join(ROOT, '자동조사', 'blog_check.json')
    bc = json.load(open(bcp, encoding='utf-8')) if os.path.exists(bcp) else {}
    s = replace_line(s, 'const BLOG_CHECK=', 'const BLOG_CHECK=' + json.dumps(bc, ensure_ascii=False, separators=(',', ':')) + ';')

    # 매주 새 제목 (없으면 빈 목록)
    newt = []
    if os.path.exists(NEWT):
        newt = [x for x in json.load(open(NEWT, encoding='utf-8')).get('items', []) if x.get('t') and x.get('dept') and x.get('topic')]
    s = replace_line(s, 'const NEW_IDEAS=', 'const NEW_IDEAS=' + json.dumps(newt, ensure_ascii=False, separators=(',', ':')) + ';')

    # 썸네일
    i = s.index('const THUMBS=')
    j = s.index('\n', i)
    thumbs = json.loads(s[i + len('const THUMBS='):j].rstrip(';'))
    base = date.fromisoformat(now)
    want = []
    for r in R:
        u = r[ix['썸네일']] if r[ix['썸네일']].startswith('http') else (yt_id(r[-1]) and f'https://i.ytimg.com/vi/{yt_id(r[-1])}/hqdefault.jpg')
        if not u or u in thumbs:
            continue
        g = r[ix['게시일']]
        recent = re.match(r'\d{4}-\d{2}-\d{2}', g) and (base - date.fromisoformat(g[:10])).days <= 60 and num(r[ix['조회수(회)']]) is not None
        analyzed = r[ix['잘 만든 점(배울 점)']] not in ('', NF)
        if recent or analyzed:
            want.append(u)
    added = 0
    with tempfile.TemporaryDirectory() as td:
        for u in want:
            raw = os.path.join(td, hashlib.md5(u.encode()).hexdigest()[:12])
            subprocess.run(['curl', '-sL', '-m', '20', '-o', raw, u], capture_output=True)
            if not os.path.exists(raw) or os.path.getsize(raw) < 1000:
                continue
            out = raw + '.jpg'
            subprocess.run(['sips', '-s', 'format', 'jpeg', '-s', 'formatOptions', '45', '--resampleWidth', '200', raw, '--out', out], capture_output=True)
            if os.path.exists(out):
                thumbs[u] = 'data:image/jpeg;base64,' + base64.b64encode(open(out, 'rb').read()).decode()
                added += 1
    s = s[:i] + 'const THUMBS=' + json.dumps(thumbs, ensure_ascii=False, separators=(',', ':')) + ';' + s[j:]

    open(HTML, 'w', encoding='utf-8').write(s)
    print(f'mvp.html 갱신 · 조사일 {now} · {len(R)}건 · 비교 기준 {prev["date"] if prev else "없음"} · 새 제목 {len(newt)}개 · 썸네일 {added}장 추가 · {round(len(s.encode())/1e6, 2)}MB')


if __name__ == '__main__':
    main()
