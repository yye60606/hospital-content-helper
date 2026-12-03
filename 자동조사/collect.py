"""매주 새로 올라온 병원 콘텐츠를 모아 research.csv를 새 조사일로 갱신한다.

사용법 (작업 폴더에서):
  python3 자동조사/collect.py            # 모으기 + 기존 영상 조회수 다시 읽기
  python3 자동조사/collect.py --no-refresh   # 기존 영상 조회수는 그대로 두기
  python3 자동조사/collect.py --limit 3      # 시험용: 검색어 3개만

새 콘텐츠 기준 (2026-11-17 정함):
  ① 환자 검색어: research.csv에 있는 검색어로 유튜브를 '이번 주 업로드'로 검색 →
     지난 조사일 이후 게시 + 지난 CSV에 없는 링크 + 병원·의사 채널 + 구독자 1천 명 이상 → 검색어마다 앞에서 3개
  ② 지켜볼 병원: 채널 공개 피드(유튜브)·블로그 RSS(네이버)에서 지난 조사일 이후 올린 것 전부
     단, 블로그는 blog_check.py 점검 8가지 중 5점 이상 + 제목에 광고 주의 말 없는 글만 (2026-11-23 추가)
  새 영상은 반응률 1배 조건을 걸지 않는다 (조회수가 아직 쌓이지 않았기 때문).

결과:
  - 이전 research.csv → 자동조사/기록/research_<이전 조사일>.csv 로 보관
  - research.csv → 기존 행(조회수·구독자 새로 읽음) + 새 행, 조사일은 오늘
  - 자동조사/기록/run_<오늘>.json → 이번에 새로 들어온 것 목록과 숫자
"""
import csv, json, os, re, subprocess, sys, time, html, shutil
import urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blog_check  # 블로그 점검 8가지 · 5점 이상만 (가정)
from datetime import date, datetime
from concurrent.futures import ThreadPoolExecutor

ROOT = os.environ.get('MVP_ROOT') or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV = os.path.join(ROOT, 'research.csv')
LOG = os.path.join(ROOT, '자동조사', '기록')
CH_CACHE = os.path.join(ROOT, '자동조사', 'channels.json')
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120 Safari/537.36"
NF = '못 찾음'
THIS_WEEK = 'EgIIAw%3D%3D'  # 유튜브 검색 필터: 업로드 날짜 = 이번 주
HOSP = re.compile(r'병원|의원|클리닉|치과|피부과|성형|한의|외과|내과|안과|비뇨|산부인과|여성|정형|재활|통증|의사|원장|교수|닥터|Dr\.?|MD|의학|메디|clinic|hospital|dental|derma', re.I)


GAP = 2.5          # 유튜브 요청 사이 최소 간격(초). 너무 빨리 읽으면 유튜브가 잠시 막아요(429)
STATE = {'last': 0.0, 'blocked': False}


def fetch(url, tries=2):
    yt = 'youtube.com' in url
    if yt and STATE['blocked']:
        return ''
    for _ in range(tries):
        if yt:
            wait = STATE['last'] + GAP - time.time()
            if wait > 0:
                time.sleep(wait)
            STATE['last'] = time.time()
        out = subprocess.run(["curl", "-sL", "-m", "25", "-A", UA, "-H", "Accept-Language: ko-KR,ko;q=0.9", url],
                             capture_output=True, text=True, errors="ignore").stdout
        if yt and ('google.com/sorry' in out or 'unusual traffic' in out):
            STATE['blocked'] = True  # 막히면 이번 실행에서는 유튜브를 더 읽지 않아요 (우회하지 않음)
            return ''
        if out:
            return out
        time.sleep(1)
    return ''


def yt_id(u):
    m = re.search(r'(?:watch\?v=|shorts/|youtu\.be/)([\w-]{11})', u or '')
    return m.group(1) if m else None


def norm(u):
    i = yt_id(u)
    return 'yt:' + i if i else re.sub(r'[?#].*$', '', (u or '').strip()).rstrip('/')


def watch_info(vid):
    """영상 페이지에서 숫자 읽기. 못 읽으면 None."""
    s = fetch('https://www.youtube.com/watch?v=' + vid)
    def g(p):
        m = re.search(p, s)
        return m.group(1) if m else None
    v = g(r'"viewCount":"(\d+)"')
    if v is None:
        return None
    sub = g(r'"subscriberCountText":\{"accessibility":\{"accessibilityData":\{"label":"([^"]+)"')
    title = g(r'"videoDetails":\{.*?"title":"((?:[^"\\]|\\.)*)"')
    return {
        'views': int(v),
        'subs': kor_num(sub) if sub else None,
        'date': (g(r'"publishDate":"(\d{4}-\d{2}-\d{2})') or ''),
        'len': int(g(r'"lengthSeconds":"(\d+)"') or 0),
        'owner': html.unescape(json.loads('"' + (g(r'"ownerChannelName":"((?:[^"\\]|\\.)*)"') or '') + '"')),
        'cid': g(r'"externalChannelId":"([\w-]+)"') or g(r'"channelId":"([\w-]+)"'),
        'title': html.unescape(json.loads('"' + (title or '') + '"')),
    }


def kor_num(t):
    """'구독자 6.27만명' → 62700"""
    m = re.search(r'([\d.,]+)\s*(천|만|억)?', t or '')
    if not m:
        return None
    n = float(m.group(1).replace(',', ''))
    return int(round(n * {'천': 1e3, '만': 1e4, '억': 1e8}.get(m.group(2), 1)))


def fmt_len(sec, shorts):
    if shorts:
        return '쇼츠 %d초' % sec if sec < 60 else '쇼츠 %d:%02d' % (sec // 60, sec % 60)
    return '롱폼 %d:%02d' % (sec // 60, sec % 60)


TOPIC = [  # 제목 낱말로 자동 분류 (처음 조사 때와 같은 방식, 가정)
    ('치료 비교·선택', r'vs|VS|차이|비교|어떤 게|무엇이 다|고르는|선택'),
    ('오해·주의점', r'부작용|단점|주의|하면 안|오해|진실|후회|실수|위험|조심'),
    ('환자 사례', r'후기|사례|인터뷰|환자분|경과|년 차|개월 후'),
    ('치료 과정 공개', r'과정|브이로그|vlog|현장|수술실|ASMR'),
    ('병원 고르는 법', r'병원 고르|잘하는 곳|병원 선택|어디서'),
    ('비용·이벤트', r'가격|비용|이벤트|할인'),
    ('생활 습관 Q&A', r'습관|관리법|홈케어|음식|운동|스트레칭|해도 되|하는 법|방법'),
]


def topic(title, kw):
    for name, p in TOPIC:
        if re.search(p, title):
            return f'{name} - {kw} (자동 분류)'
    return f'질환·치료 정보 - {kw} (자동 분류)'


def new_row(today, owner, dept, info, vid, shorts, kw, how):
    link = ('https://www.youtube.com/shorts/' if shorts else 'https://www.youtube.com/watch?v=') + vid
    return {
        '조사일': today, '만든 곳': owner, '진료과': dept,
        '채널': ('유튜브 쇼츠' if shorts else '유튜브 롱폼') + f' ({info["owner"]})',
        '게시일': info['date'] or NF, '형식': fmt_len(info['len'], shorts), '제목 원문': info['title'] or NF,
        '주제·소구 포인트': topic(info['title'], kw if kw != '지켜볼 병원' else dept),
        '조회수(회)': str(info['views']), '채널 구독자(명)': str(info['subs']) if info['subs'] else NF,
        '환자 검색어': kw, '수집 방법': how, '행동 유도(CTA)': NF, '잘 만든 점(배울 점)': NF,
        '구성 방식': NF, '썸네일·이미지 특징': NF,
        '썸네일': f'https://i.ytimg.com/vi/{vid}/hqdefault.jpg', '출처 링크': link,
    }


def main():
    args = sys.argv[1:]
    limit = int(args[args.index('--limit') + 1]) if '--limit' in args else None
    refresh = '--no-refresh' not in args
    today = date.today().isoformat()
    os.makedirs(LOG, exist_ok=True)

    rows = list(csv.reader(open(CSV, encoding='utf-8-sig')))
    H, R = rows[0], rows[1:]
    ix = {h: i for i, h in enumerate(H)}
    last = os.environ.get('MVP_SINCE') or max(r[0] for r in R if re.match(r'\d{4}-\d{2}-\d{2}', r[0]))  # MVP_SINCE: 시험용
    if last >= today:
        print(f'오늘({today}) 이미 조사한 자료예요. 내일 다시 돌리세요.'); return
    known = {norm(r[-1]) for r in R}
    known_ch = {}  # 이미 자료에 있는 병원·의사 채널 이름 → 진료과
    for r in R:
        known_ch.setdefault(re.sub(r'^.*?\((.*)\)$', r'\1', r[ix['채널']]), r[ix['진료과']])
    report = {'조사일': today, '지난 조사일': last, '새로 들어온 것': [], '조회수 다시 읽음': 0, '못 읽음': 0, '건너뜀': []}
    added = []

    # ── ② 지켜볼 병원 ──
    cache = json.load(open(CH_CACHE, encoding='utf-8')) if os.path.exists(CH_CACHE) else {}
    watch = {}
    for r in R:
        if r[ix['수집 방법']].startswith('지켜볼'):
            w = watch.setdefault(r[1], {'dept': r[ix['진료과']], 'yt': None, 'blog': None})
            if yt_id(r[-1]) and not w['yt']:
                w['yt'] = yt_id(r[-1])
            m = re.match(r'https?://blog\.naver\.com/([\w-]+)/', r[-1])
            if m and not w['blog']:
                w['blog'] = m.group(1)
    for name, w in watch.items():
        c = cache.get(name, {})
        if w['yt'] and not c.get('cid'):
            info = watch_info(w['yt'])
            if info and info['cid']:
                c['cid'] = info['cid']
        c['dept'] = w['dept']; c['blog'] = w['blog']
        cache[name] = c
    json.dump(cache, open(CH_CACHE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    for name, c in cache.items():
        if c.get('cid'):
            feed = fetch('https://www.youtube.com/feeds/videos.xml?channel_id=' + c['cid'])
            for e in re.findall(r'<entry>(.*?)</entry>', feed, re.S):
                vid = re.search(r'<yt:videoId>([\w-]+)</yt:videoId>', e).group(1)
                pub = re.search(r'<published>(\d{4}-\d{2}-\d{2})', e).group(1)
                shorts = '/shorts/' in e
                if pub <= last or 'yt:' + vid in known:
                    continue
                info = watch_info(vid)
                if not info:
                    report['건너뜀'].append(f'{name} {vid}: 영상 페이지를 못 읽음'); continue
                row = new_row(today, name, c['dept'], info, vid, shorts or info['len'] <= 60, '지켜볼 병원', '지켜볼 병원 · 새 글')
                added.append(row); known.add('yt:' + vid)
        if c.get('blog'):
            rss = fetch(f'https://rss.blog.naver.com/{c["blog"]}.xml')
            for it in re.findall(r'<item>(.*?)</item>', rss, re.S):
                link = re.search(r'<link>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</link>', it).group(1).split('?')[0]
                title = html.unescape(re.sub(r'<!\[CDATA\[|\]\]>', '', re.search(r'<title>(.*?)</title>', it, re.S).group(1))).strip()
                pd = re.search(r'<pubDate>(.*?)</pubDate>', it)
                try:
                    pub = datetime.strptime(pd.group(1).strip()[:25], '%a, %d %b %Y %H:%M:%S').date().isoformat()
                except Exception:
                    continue
                if pub <= last or norm(link) in known:
                    continue
                known.add(norm(link))
                tp = topic(title, c['dept'])
                good, why = blog_check.judge(link, title, tp, pub)  # 좋은 블로그 글만 넣어요 (2026-11-23)
                if not good:
                    report['건너뜀'].append(f'{name} 블로그 「{title[:30]}」: {why}'); continue
                row = {'조사일': today, '만든 곳': name, '진료과': c['dept'], '채널': f'네이버 블로그 ({c["blog"]})',
                       '게시일': pub, '형식': '블로그', '제목 원문': title, '주제·소구 포인트': tp,
                       '조회수(회)': NF, '채널 구독자(명)': NF, '환자 검색어': '지켜볼 병원', '수집 방법': '지켜볼 병원 · 새 글 · ' + why,
                       '행동 유도(CTA)': NF, '잘 만든 점(배울 점)': NF, '구성 방식': NF, '썸네일·이미지 특징': NF,
                       '썸네일': NF, '출처 링크': link}
                row.update(good); added.append(row)

    # ── ① 환자 검색어 (이번 주 업로드) ──
    kws = []
    for r in R:
        if r[ix['수집 방법']].startswith('검색어') and (r[ix['진료과']], r[ix['환자 검색어']]) not in kws:
            kws.append((r[ix['진료과']], r[ix['환자 검색어']]))
    if limit:
        kws = kws[:limit]
    for dept, kw in kws:
        page = fetch('https://www.youtube.com/results?search_query=' + urllib.parse.quote(kw) + '&sp=' + THIS_WEEK)
        ids, shorts_ids = [], set(re.findall(r'"/shorts/([\w-]{11})"', page))
        for v in re.findall(r'"videoId":"([\w-]{11})"', page):
            if v not in ids:
                ids.append(v)
        got = 0
        cand = [(rank, vid) for rank, vid in enumerate(ids[:10], 1) if 'yt:' + vid not in known]
        for rank, vid in cand:
            if got >= 3:
                break
            if 'yt:' + vid in known:
                continue
            info = watch_info(vid)
            if not info or not info['date'] or info['date'] <= last:
                continue
            ch_ok = info['owner'] in known_ch or HOSP.search(info['owner'] or '')
            if not ch_ok or (info['subs'] or 0) < 1000:
                continue
            how = f'검색어 결과(이번 주) {rank}위' + ('' if info['owner'] in known_ch else ' · 병원·의사 채널 자동 판단(가정)')
            row = new_row(today, info['owner'], dept, info, vid, vid in shorts_ids or info['len'] <= 60, kw, how)
            added.append(row); known.add('yt:' + vid); got += 1
        time.sleep(0.5)

    # ── 기존 영상 조회수·구독자 다시 읽기 ──
    if refresh:
        # 다시 읽는 대상: 최근 1년 안에 올라온 영상 + '잘 만든 점'이 적힌 영상 (조회수가 아직 움직이는 것 위주)
        cut = date.fromisoformat(today).replace(year=int(today[:4]) - 1).isoformat()
        targets = [(i, yt_id(r[-1])) for i, r in enumerate(R) if yt_id(r[-1]) and
                   (r[ix['게시일']][:10] >= cut or r[ix['잘 만든 점(배울 점)']] not in ('', NF))]
        results = [(i, watch_info(v)) for i, v in targets]
        for i, info in results:
            if info:
                R[i][ix['조회수(회)']] = str(info['views'])
                if info['subs']:
                    R[i][ix['채널 구독자(명)']] = str(info['subs'])
                R[i][0] = today
                report['조회수 다시 읽음'] += 1
            else:
                report['못 읽음'] += 1
    for r in R:  # 블로그처럼 다시 읽을 숫자가 없는 행도 이번 조사에 포함
        if not yt_id(r[-1]):
            r[0] = today

    # ── 저장 ──
    shutil.copy(CSV, os.path.join(LOG, f'research_{last}.csv'))
    out = R + [[row.get(h, NF) for h in H] for row in added]
    with open(CSV, 'w', encoding='utf-8-sig', newline='') as f:
        csv.writer(f).writerows([H] + out)
    report['유튜브가 막음'] = STATE['blocked']
    report['새로 들어온 것'] = [{k: row[k] for k in ('진료과', '만든 곳', '제목 원문', '게시일', '조회수(회)', '수집 방법', '출처 링크')} for row in added]
    json.dump(report, open(os.path.join(LOG, f'run_{today}.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'조사일 {today} (지난 조사 {last}) · 새로 들어온 것 {len(added)}건 · 조회수 다시 읽음 {report["조회수 다시 읽음"]}건 · 못 읽음 {report["못 읽음"]}건' + (' · 유튜브가 잠시 막아서 중간에 멈춤(429)' if STATE['blocked'] else ''))


if __name__ == '__main__':
    main()
