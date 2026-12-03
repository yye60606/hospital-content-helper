"""네이버 경쟁도 조사 (2026-12-02 일흔일곱 번째) — 사용자가 주제를 고르는 방법 ①을 그대로 옮겼어요.

사용자 방법 ① 네이버 블로그 탭에서 상위 10개 보기
  - 작성일: 최근 글만 있으면 경쟁이 셈. 오래된 글이 버티고 있으면 들어갈 틈이 있다.
  - 누가 썼나: 병원 블로그·큰 블로그만 있으면 어렵고, 개인 후기가 섞여 있으면 해볼 만하다.
  - 글의 수준: 사진 수, 글 길이, 소제목 구성을 보고 내 글이 더 친절할 수 있는지 판단.
  - 통합검색 탭도 보기: 블로그 글이 위쪽에 나오는지, 지식iN·영상에 밀려 있는지.
(② 검색량 · ③ 문서 수·포화도 · ④ 시기는 네이버 열쇠(API 키)가 있어야 해서 아직 못 해요.)

틈 신호 3가지 (각 1점, 가정)
  - 날짜 틈: 상위 10개 중 1년 넘은 글이 3개 이상
  - 작성자 틈: 개인 글(병원·업체가 아닌 글)이 3개 이상
  - 수준 틈: 상위 글의 가운데 값이 글 1,500자 미만 또는 소제목 3개 미만 (내가 더 친절하게 쓸 수 있음)
  → 틈 2~3개 = 경쟁 낮음, 1개 = 보통, 0개 = 높음
노출: 통합검색에서 블로그 글 앞에 있는 묶음(광고 빼고) 수. 3개 이하면 위쪽, 지식iN·클립(영상)이 앞에 있으면 밀림.
세부 키워드(네이버 자동완성 최대 4개)는 요청을 줄이려고 블로그 탭 날짜·작성자만 봐요(틈 2가지 중 2개 낮음, 1개 보통, 0개 높음).
병원·업체 구분은 블로그 이름의 낱말로 해요 (가정). 구독자 수는 블로그 탭에 안 나와서 못 봐요.

실행: python3 -I 자동조사/compete.py [검색어 …]   결과 → 자동조사/compete.json
"""
import csv, html, json, os, re, statistics, subprocess, sys, time, urllib.parse
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blog_check  # 글 읽기(사진 수·글자 수·소제목)는 블로그 점검과 같은 방법으로

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV = os.path.join(ROOT, 'research.csv')
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'compete.json')
UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36'
TODAY = date.today()
WAIT = 1.0
HOSP = re.compile(r'(피부과|의원|병원|클리닉|한의원|치과|성형|원장|전문의|닥터|의사|약사|Dr\.?|메디|안과|비뇨|산부인과|정형외과|약국|내과|외과)', re.I)
BIZ = re.compile(r'(뷰티|센터|에스테틱|샵|헤어|두피|모발|스토어|공식|브랜드|컴퍼니|코리아|매거진|뉴스|마케팅|관리실|스파|살롱)', re.I)
SKIP = re.compile(r'(가격|비용|잘하는|추천|병원|피부과|의원|한의원|치과|성형외과|안과|이벤트|할인|후기|강남|압구정|신사|청담|홍대|부산|대구|대전|광주|인천|수원|분당|일산|강릉|울산|창원|천안|청주|전주|제주|서울|역|맛집|관련주|주가|주식|테마주|ETF|실비|보험|쿠팡|올리브영|다이소|가격표|금액|값|무료|1위|연예인|카리나|양식|하는나라|관악구|남양주|부천|서면|일본)')


def get(url):
    r = subprocess.run(['curl', '-s', '-m', '20', '-A', UA, '-H', 'Accept-Language: ko-KR,ko;q=0.9', url], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError('curl ' + str(r.returncode))
    return r.stdout.decode('utf-8', 'ignore')


def suggest(q):
    u = 'https://ac.search.naver.com/nx/ac?' + urllib.parse.urlencode({'q': q, 'con': 1, 'frm': 'nv', 'ans': 2, 'r_format': 'json', 'r_enc': 'UTF-8', 'r_unicode': 0, 't_koreng': 1, 'run': 2, 'rev': 4, 'q_enc': 'UTF-8', 'st': 100})
    try:
        items = json.loads(get(u)).get('items') or [[]]
    except Exception:
        return []
    out = []
    for it in items[0]:
        k = (it[0] if isinstance(it, list) else str(it)).strip()
        if k and k.replace(' ', '') != q.replace(' ', '') and not SKIP.search(k) and len(k) <= 20:
            out.append(k)
    return out[:4]


def age_days(s):
    s = s.strip()
    m = re.match(r'^(\d+)(분|시간|일|주) 전$', s)
    if m:
        n = int(m.group(1)); u = m.group(2)
        return 0 if u in ('분', '시간') else n if u == '일' else n * 7
    m = re.match(r'^(\d{4})\.\s?(\d{1,2})\.\s?(\d{1,2})\.$', s)
    if m:
        return (TODAY - date(int(m.group(1)), int(m.group(2)), int(m.group(3)))).days
    return 1 if s == '어제' else None


def kind(author):
    return 'h' if HOSP.search(author) else 'b' if BIZ.search(author) else 'p'  # 병원 · 업체 · 개인


def blog_tab(q):
    """블로그 탭(관련도순) 상위 10개: 작성자·날짜, 그리고 글 주소(순서대로)"""
    s = get('https://search.naver.com/search.naver?' + urllib.parse.urlencode({'ssc': 'tab.blog.all', 'query': q}))
    t = re.sub(r'<script.*?</script>|<style.*?</style>', '', s, flags=re.S)
    t = html.unescape(re.sub(r'<[^>]+>', '\n', t))
    L = [x.strip() for x in t.split('\n') if x.strip() and x.strip() != '새 창 열림']
    st = next((i for i, x in enumerate(L) if x == '검색옵션 가이드'), 0)
    res = []
    for i in range(st + 1, len(L) - 1):
        d = age_days(L[i])
        if d is None or L[i + 1] != 'Keep에 저장' or L[i - 2] == '광고':
            continue
        res.append({'au': L[i - 1][:30], 'd': d, 'k': kind(L[i - 1])})
        if len(res) == 10:
            break
    links = []
    for m in re.finditer(r'blog\.naver\.com/([\w-]+)/(\d{9,})', s):
        u = f'https://blog.naver.com/{m.group(1)}/{m.group(2)}'
        if u not in links:
            links.append(u)
    return res, links[:len(res) or 10]


def quality(links):
    imgs, chars, heads = [], [], []
    for u in links:
        try:
            p = blog_check.read_post(u)
        except Exception:
            p = None
        time.sleep(WAIT)
        if p:
            imgs.append(p['imgs']); chars.append(p['chars']); heads.append(len(p['heads']))
    if len(chars) < 3:
        return None
    md = lambda a: int(statistics.median(a))
    return {'img': md(imgs), 'ch': md(chars), 'hd': md(heads), 'n': len(chars)}


def serp(q):
    """통합검색: 블로그 글 앞에 몇 묶음이 있나, 지식iN·클립(영상)이 앞에 있나"""
    s = get('https://search.naver.com/search.naver?' + urllib.parse.urlencode({'query': q}))
    hs = [(m.start(), re.sub(r'<[^>]+>', '', m.group(1)).strip()) for m in re.finditer(r'<h2[^>]*>(.*?)</h2>', s, re.S)]
    b = re.search(r'blog\.naver\.com(?:\\?/)[\w-]+(?:\\?/)\d{9,}', s)
    if not b:
        return {'before': None, 'kin': False, 'clip': False}
    pre = [h for p, h in hs if p < b.start() and '광고' not in h]
    return {'before': len(pre), 'kin': any('지식iN' in h for h in pre), 'clip': any(re.search(r'클립|동영상|영상', h) for h in pre), 'secs': pre[:6]}


def gaps(rs, q=None):
    g = {'old': sum(1 for x in rs if x['d'] > 365), 'per': sum(1 for x in rs if x['k'] == 'p'), 'n': len(rs)}
    sig = [g['old'] >= 3, g['per'] >= 3]
    if q is not None:
        sig.append(q['ch'] < 1500 or q['hd'] < 3)
    k = sum(sig)
    if q is None:
        g['lv'] = '낮음' if k >= 2 else '보통' if k == 1 else '높음'
    else:
        g['lv'] = '낮음' if k >= 2 else '보통' if k == 1 else '높음'
    g['gap'] = k
    return g


def main():
    rows = list(csv.reader(open(CSV, encoding='utf-8-sig')))
    h = rows[0]; qi = h.index('환자 검색어'); di = h.index('진료과')
    kws = []
    for r in rows[1:]:
        if len(r) > qi and r[qi] and r[qi] not in ('지켜볼 병원', '피부과 쇼츠', '못 찾음') and (r[di], r[qi]) not in kws:
            kws.append((r[di], r[qi]))
    only = sys.argv[1:]
    if only:
        kws = [k for k in kws if k[1] in only]
    out = {'조사일': TODAY.isoformat(),
           '출처': '네이버 블로그 탭(관련도순) 상위 10개 · 각 글 본문 · 네이버 통합검색 · 네이버 자동완성',
           '기준': '틈 3가지(1년 넘은 글 3개 이상 · 개인 글 3개 이상 · 상위 글 가운데 값 1,500자 미만이나 소제목 3개 미만) 중 2개 이상 낮음, 1개 보통, 0개 높음 (가정)',
           'kw': {}}
    if only and os.path.exists(OUT):  # 시험 실행은 기존 결과에 더해요
        try:
            old = json.load(open(OUT, encoding='utf-8')); out['kw'] = old.get('kw', {})
        except Exception:
            pass
    for n, (dept, q) in enumerate(kws, 1):
        item = {'dept': dept}
        try:
            rs, links = blog_tab(q); time.sleep(WAIT)
            qa = quality(links)
            se = serp(q); time.sleep(WAIT)
            item.update(gaps(rs, qa) if len(rs) >= 5 else {'lv': None})
            item['q'] = qa; item['se'] = se; item['top'] = rs
            subs = []
            for k in suggest(q):
                time.sleep(WAIT)
                try:
                    srs, _ = blog_tab(k)
                except Exception:
                    continue
                if len(srs) >= 5:
                    subs.append({'k': k, **gaps(srs)})
            item['sub'] = subs
        except Exception as e:
            item['err'] = str(e)[:80]
        out['kw'][q] = item
        print(n, '/', len(kws), q, item.get('lv'), 'old', item.get('old'), 'per', item.get('per'), 'q', item.get('q'), 'se', (item.get('se') or {}).get('before'), [(s['k'], s['lv']) for s in item.get('sub', [])], flush=True)
        json.dump(out, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)  # 중간에 멈춰도 남게
        time.sleep(WAIT)
    print('저장:', OUT)


if __name__ == '__main__':
    main()
