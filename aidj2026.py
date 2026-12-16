try:
    from base.spider import BaseSpider
except Exception:
    try:
        from base import BaseSpider
    except Exception:
        class BaseSpider:
            pass


import gzip
import html as _html
import http.cookiejar
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

try:
    import requests as _requests
except Exception:
    _requests = None

HOSTS = [
    'https://12031852.2026aidj456.click',
    'https://2026aidj.youliantz.top',
    'https://2026aidj456.click',
]
UA = 'Mozilla/5.0 (Linux; Android 14; HarmonyOS; HUAWEI) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36'

CATS = [
    ('2427808755', '国产自拍'),
    ('1821390968', 'AI短剧'),
    ('4211939055', '日本无码'),
    ('1335262090', '欧美'),
    ('3725810177', '主播'),
]

_CUR = [HOSTS[0]]
_CACHE = {}
_JAR = http.cookiejar.CookieJar()
_OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_JAR))
_SESS = [None]


def _ctx():
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _clean(t):
    t = re.sub(r'[\u200b-\u200f\u2060-\u2064\ufeff]', '', t or '')
    t = re.sub(r'<[^>]+>', ' ', t)
    return _html.unescape(re.sub(r'\s+', ' ', t)).strip()


def _fetch(url, referer=None, timeout=20):
    hit = _CACHE.get(url)
    if hit and time.time() - hit[0] < 300:
        return hit[1]
    hdr = {'User-Agent': UA, 'Accept-Language': 'zh-CN,zh;q=0.9'}
    if referer:
        hdr['Referer'] = referer
    if _requests is not None:
        try:
            if _SESS[0] is None:
                _SESS[0] = _requests.Session()
            resp = _SESS[0].get(url, headers=hdr, timeout=timeout, verify=False)
            if resp.status_code == 200 and resp.content:
                txt = resp.content.decode('utf-8', 'replace')
                _CACHE[url] = (time.time(), txt)
                return txt
        except Exception:
            pass
    try:
        req = urllib.request.Request(url, headers=hdr)
        with _OPENER.open(req, timeout=timeout, context=_ctx()) as resp:
            raw = resp.read()
            enc = (resp.headers.get('Content-Encoding') or '').lower()
            if enc == 'gzip' or raw[:2] == b'\x1f\x8b':
                try:
                    raw = gzip.decompress(raw)
                except Exception:
                    pass
            txt = raw.decode('utf-8', 'replace')
            if txt:
                _CACHE[url] = (time.time(), txt)
            return txt
    except Exception:
        return ''


def _get_path(path):
    order = [_CUR[0]] + [h for h in HOSTS if h != _CUR[0]]
    for host in order:
        txt = _fetch(host + path, referer=host + '/')
        if txt and ('shipin' in txt or 'list' in txt):
            _CUR[0] = host
            return txt
    return ''


def _abs(u):
    u = _html.unescape((u or '').strip())
    if not u or u.lower().startswith('data:'):
        return ''
    if u.startswith('//'):
        return 'https:' + u
    if u.startswith('/'):
        return _CUR[0] + u
    return u


def _parse_cards(page):
    page = re.sub(r'[\u200b-\u200f\u2060-\u2064\ufeff]', '', page or '')
    out = []
    seen = set()
    for m in re.finditer(r'(?s)<a[^>]+href="(/shipin/(\d+))"[^>]*>(.*?)</a>', page):
        vid = m.group(2)
        if vid in seen:
            continue
        body = m.group(0)
        title = ''
        tm = re.search(r'title="([^"]+)"', body)
        if tm:
            title = _clean(tm.group(1))
        if not title:
            am = re.search(r'alt="([^"]+)"', body)
            title = _clean(am.group(1)) if am else ''
        if not title:
            continue
        cover = ''
        for im in re.finditer(r'(?:src|data-src|data-original)="([^"]+)"', body):
            cand = _abs(im.group(1))
            if cand and '/_up/' not in cand and re.search(r'\.(?:jpe?g|png|webp)(?:\?|$)', cand, re.I):
                cover = cand
                break
        remark = ''
        rm = re.search(r'(更新至第\d+集|第\d+集|已完结|全\d+集)', _clean(m.group(3)))
        if rm:
            remark = rm.group(1)
        seen.add(vid)
        out.append({'vod_id': vid, 'vod_name': title, 'vod_pic': cover, 'vod_remarks': remark})
    return out


def _page_count(page, cid):
    nums = [int(n) for n in re.findall(r'/list/%s/(\d+)' % cid, page or '')]
    return max(nums) if nums else 0


def _norm_id(ids):
    if isinstance(ids, (list, tuple)):
        ids = ids[0] if ids else ''
    return str(ids or '').strip().split(',')[0].strip()


def _norm_pg(pg):
    try:
        pg = int(pg)
    except Exception:
        pg = 1
    return pg if pg >= 1 else 1


def _diag(msg):
    return [{'vod_id': '', 'vod_name': msg, 'vod_pic': '', 'vod_remarks': '诊断'}]


class Spider(BaseSpider):
    def getName(self):
        return '2026AI短剧'

    def getDependence(self):
        return []

    def init(self, extend=''):
        _CACHE.clear()
        _CUR[0] = HOSTS[0]

    def destroy(self):
        pass

    def homeContent(self, filter=''):
        items = []
        try:
            items = _parse_cards(_get_path('/'))
        except Exception:
            items = []
        return {
            'class': [{'type_id': c[0], 'type_name': c[1]} for c in CATS],
            'list': items,
        }

    def homeVideoContent(self):
        try:
            items = _parse_cards(_get_path('/'))
        except Exception:
            items = []
        return {'list': items, 'page': 1, 'pagecount': 0, 'total': len(items)}

    def categoryContent(self, tid=None, pg=1, filter=False, extend=None):
        pg = _norm_pg(pg)
        cid = _norm_id(tid) or CATS[1][0]
        path = '/list/%s' % cid if pg <= 1 else '/list/%s/%d' % (cid, pg)
        try:
            page = _get_path(path)
            items = _parse_cards(page)
            total = _page_count(page, cid)
        except Exception:
            items, total = [], 0
        if not items:
            items = _diag('分类暂时打不开，稍后再试')
        return {'list': items, 'page': pg, 'pagecount': total, 'total': 0}

    def detailContent(self, ids=None):
        vid = _norm_id(ids)
        if '$' in vid:
            vid = vid.split('$')[-1]
        m = re.search(r'(\d+)', vid)
        if not m:
            return {'list': []}
        vid = m.group(1)
        try:
            page = _get_path('/shipin/%s' % vid)
        except Exception:
            page = ''
        clean = re.sub(r'[\u200b-\u200f\u2060-\u2064\ufeff]', '', page or '')
        title = ''
        tm = re.search(r'<title[^>]*>([^<]*)</title>', clean)
        if tm:
            title = _clean(tm.group(1))
            title = re.sub(r'\s*第\d+集\s*-\s*2026AI短剧\s*$', '', title)
            title = re.sub(r'\s*-\s*2026AI短剧\s*$', '', title)
        cover = ''
        cm = re.search(r'og:image" content="([^"]+)"', clean)
        if cm:
            cover = _abs(cm.group(1))
        desc = ''
        dm = re.search(r'name="description" content="([^"]*)"', clean)
        if dm:
            desc = _clean(dm.group(1))
        eps = []
        seen = set()
        for em in re.finditer(r'href="/shipin/%s(?:\?j=(\d+))?"[^>]*>(.*?)</a>' % vid, clean, re.S):
            n = int(em.group(1) or 1)
            if n in seen:
                continue
            name = _clean(em.group(2))
            if not re.search(r'第\d+集', name):
                continue
            seen.add(n)
            eps.append((n, '第%02d集$%s?j=%d' % (n, vid, n)))
        eps.sort()
        play_url = '#'.join(e[1] for e in eps) if eps else '播放$%s?j=1' % vid
        if not title:
            return {'list': _diag('详情暂时打不开，稍后再试')}
        return {'list': [{
            'vod_id': vid,
            'vod_name': title,
            'vod_pic': cover,
            'vod_actor': '',
            'vod_director': '',
            'vod_remarks': '共%d集' % len(eps) if eps else '',
            'vod_year': '',
            'vod_area': '',
            'vod_content': desc,
            'type_name': '',
            'vod_tag': '',
            'vod_play_from': '在线播放',
            'vod_play_url': play_url,
            'stills': [],
        }]}

    def searchContent(self, key='', quick=False, pg=1):
        pg = _norm_pg(pg)
        try:
            page = _get_path('/seek?wd=%s' % urllib.parse.quote(str(key or '')))
            items = _parse_cards(page)
        except Exception:
            items = []
        if not items:
            items = _diag('搜索暂时无结果')
        return {'list': items, 'page': pg, 'pagecount': 1, 'total': len(items)}

    def playerContent(self, flag='', id='', vipFlags=None):
        raw = _norm_id(id)
        if '$' in raw:
            raw = raw.split('$')[-1]
        header = {'User-Agent': UA, 'Referer': _CUR[0] + '/'}
        if raw.startswith('http') and ('.m3u8' in raw or '.mp4' in raw):
            return {'parse': 0, 'playUrl': raw, 'url': raw, 'header': header}
        m = re.search(r'(\d+)(?:\?j=(\d+))?', raw)
        if not m:
            return {'parse': 0, 'playUrl': '', 'url': '', 'header': header, 'msg': '播放地址无效'}
        vid, ep = m.group(1), int(m.group(2) or 1)
        path = '/shipin/%s' % vid if ep <= 1 else '/shipin/%s?j=%d' % (vid, ep)
        try:
            page = _get_path(path)
        except Exception:
            page = ''
        stream = ''
        sm = re.search(r'https?://[^\s"\'<>\\]+\.m3u8[^\s"\'<>\\]*', (page or '').replace('\\/', '/'))
        if sm:
            stream = sm.group(0)
        if not stream:
            sm = re.search(r'https?://[^\s"\'<>\\]+\.mp4[^\s"\'<>\\]*', (page or '').replace('\\/', '/'))
            stream = sm.group(0) if sm else ''
        if not stream:
            return {'parse': 1, 'playUrl': _CUR[0] + path, 'url': _CUR[0] + path, 'header': header}
        return {'parse': 0, 'playUrl': stream, 'url': stream, 'header': header}

    def localProxy(self, param=None):
        return [404, 'text/plain', '', {}]

    def isVideoFormat(self, url):
        url = (url or '').lower()
        return '.m3u8' in url or '.mp4' in url

    def manualVideoCheck(self):
        return False

    def action(self, action=None):
        return {}
