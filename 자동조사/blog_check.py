"""네이버 블로그 글 점검 (2026-11-23 정함) — 기준을 넘는 좋은 글만 research.csv에 넣어요.

근거: 네이버 검색 공식 블로그
  - 「AI 시대에 사용자의 선택을 받는 콘텐츠 작성 가이드」(2026-05-26): 직접 경험 · 일관된 주제 · 진정성(출처 명시) · 읽기 쉬운 구조 · 최신성
  - 「콘텐츠 작성 가이드_실전편」(2026-06-04): 해결 과정 · 대안 비교 · 적용 사례 · 맥락에 맞는 이미지
  원문은 열지 못해 2차 정리글(min-inter.co.kr, blrank.co.kr)로 확인 · 조사일 2026-11-23
점검 8가지(통과 1개 = 1점)는 mvp.html의 blogChecks()와 같아요.
통과 기준: 8점 중 5점 이상 + 제목에 광고 주의 말 없음 (가정: 네이버가 공개한 점수선은 없어요)
이미지 5장, 1년 같은 기준선도 (가정)이에요.
"""
import html, re, subprocess, time
from datetime import date

UA_M = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148"
PASS = 5
RISK = re.compile(r'(\d[\d,]*\s*만?\s*원|가격|할인|이벤트|특가|후기|전후|비포|애프터|최고|1위|유일|완치|100\s*%|부작용 ?없|통증 ?없)', re.I)
STOP = {'이유', '방법', '기준', '정리', '확인', '차이', '비용', '효과'}


def _get(url):
    r = subprocess.run(['curl', '-s', '-L', '--max-time', '20', '-A', UA_M, url], capture_output=True)
    return r.stdout.decode('utf-8', 'ignore')


def read_post(link):
    m = re.search(r'blog\.naver\.com/([\w-]+)/(\d+)', link or '')
    if not m:
        return None
    t = _get(f'https://m.blog.naver.com/PostView.naver?blogId={m.group(1)}&logNo={m.group(2)}')
    i = t.find('se-main-container')
    if i < 0:
        return None
    body = t[i:]
    j = body.find('class="post_footer')
    body = body[:j] if j > 0 else body
    clean = lambda x: re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', x))).replace('​', '').strip()
    paras = [clean(p) for p in re.findall(r'<p class="se-text-paragraph[^"]*"[^>]*>(.*?)</p>', body, re.S)]
    text = '\n'.join(p for p in paras if p)
    heads = [clean(q) for q in re.findall(r'se-section-quotation.*?</blockquote>', body, re.S)]
    heads = [h.split('>', 1)[-1].strip() if '>' in h else h for h in heads]
    heads = [h for h in heads if h][:8]
    imgs = len(set(re.findall(r'data-lazy-src="([^"]+)"', body)))
    return {'text': text, 'chars': len(re.sub(r'\s', '', text)), 'imgs': imgs, 'heads': heads}


def checks(title, topic, pub, p):
    words = [w for w in (topic.split(' - ', 1)[1] if ' - ' in topic else '').split() if len(w) >= 2 and w not in STOP]
    txt = p['text']
    heads = [h for h in p['heads'] if h != title]
    try:
        days = (date.today() - date.fromisoformat(pub)).days
    except Exception:
        days = 9999
    return [
        ('제목에 환자 고민 말', any(w in title for w in words)),
        ('비교·대안 설명', bool(re.search(r'(비교|차이|vs|대신|다른 방법|장단점|고르는|선택)', txt + ' ' + title, re.I))),
        ('이미지 5장 이상', p['imgs'] >= 5),
        ('순서가 보이는 구성', len(heads) >= 3),
        ('요약·Q&A', bool(re.search(r'(요약|정리하면|정리해 ?보면|핵심 정리|한눈에|Q\s*\d|Q&A|자주 묻는|체크리스트)', txt))),
        ('참고문헌(출처)', bool(re.search(r'(참고 ?문헌|참고 ?자료|출처|논문|학회|가이드라인|et al)', txt, re.I))),
        ('원장 진료 경험', bool(re.search(r'(원장입니다|대표원장|전문의|저는|제가|진료실|진료 현장|직접 진료)', txt))),
        ('최근 1년 안에 올림', days <= 365),
    ]


def judge(link, title, topic, pub):
    """좋은 글이면 research.csv에 채울 칸을, 아니면 None과 이유를 돌려줘요."""
    p = read_post(link)
    time.sleep(1.5)
    if not p:
        return None, '글을 못 읽음'
    cs = checks(title, topic, pub, p)
    score = sum(ok for _, ok in cs)
    risk = RISK.search(title)
    if risk:
        return None, f'제목에 광고 주의 말 「{risk.group(0)}」'
    if score < PASS:
        return None, f'블로그 점검 {score}/8 (기준 {PASS}점 미만)'
    good = [k for k, ok in cs if ok and k in ('비교·대안 설명', '요약·Q&A', '참고문헌(출처)', '원장 진료 경험')]
    heads = [h for h in p['heads'] if h != title]
    return {
        '형식': f'글 {p["chars"]:,}자, 이미지 {p["imgs"]}장',
        '구성 방식': ' → '.join(heads[:6]) if len(heads) >= 3 else '못 찾음',
        '잘 만든 점(배울 점)': f'블로그 점검 {score}/8 통과(자동 판별)' + (': ' + ', '.join(good) if good else ''),
    }, f'블로그 점검 {score}/8'
