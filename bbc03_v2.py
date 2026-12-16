# bbc03 / gkk54 TVBox Python spider
# 站点页面为服务端加密 HTML：div[data-content] 内为 base64 密文，
# 首个 div 前 16 字符为 AES-128 密钥（IV 相同），AES-CBC 解密后 gzip 解压得 HTML。
# 域名轮换频繁，ext 可传新域名覆盖，如 ext="https://xxx.top:2549"
try:
    from base.spider import BaseSpider
except Exception:
    try:
        from base import BaseSpider
    except Exception:
        class BaseSpider:
            pass

import base64
import gzip
import html as _html
import json
import re
import ssl
import urllib.parse
import urllib.request

try:
    import requests as _requests
except Exception:
    _requests = None

HOSTS = [
    'https://pmbefurhcb9.top:2549',
    'https://pmvllcb.top:2549',
    'https://rnip52.top:2549',
]
UA = ('Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) '
      'AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1')

# 分类兜底（bbc03 一套；gkk54 一套 type_id 小 11，homeContent 会动态解析覆盖）
CATS = [
    ('732', '日韩无码'), ('733', '中文字幕'), ('734', '日韩有码'),
    ('735', '欧美无码'), ('736', '卡通动漫'), ('737', '三级剧情'),
    ('738', '国产偷拍'), ('739', '国产自拍'),
]

_CUR = [HOSTS[0]]
_CACHE = {}

# ---------- 纯 Python AES-128-CBC 解密（无第三方加密库时使用） ----------
def _make_sboxes():
    p = q = 1
    sbox = [0] * 256
    while True:
        p = p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)
        q ^= (q << 1) & 0xFF
        q ^= (q << 2) & 0xFF
        q ^= (q << 4) & 0xFF
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q
        s = x
        for _ in range(4):
            x = ((x << 1) | (x >> 7)) & 0xFF
            s ^= x
        sbox[p] = (s ^ 0x63) & 0xFF
        if p == 1:
            break
    sbox[0] = 0x63
    inv = [0] * 256
    for i, v in enumerate(sbox):
        inv[v] = i
    return sbox, inv

_SBOX, _INV_SBOX = _make_sboxes()
_RCON = [1, 2, 4, 8, 16, 32, 64, 128, 27, 54]

def _xtime(a):
    return ((a << 1) ^ (0x1B if a & 0x80 else 0)) & 0xFF

def _gmul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = _xtime(a)
        b >>= 1
    return r

def _expand_key(key):
    w = list(key)
    for i in range(4, 44):
        t = w[4 * (i - 1):4 * i]
        if i % 4 == 0:
            t = [_SBOX[t[1]] ^ _RCON[i // 4 - 1], _SBOX[t[2]], _SBOX[t[3]], _SBOX[t[0]]]
        for j in range(4):
            w.append(w[4 * (i - 4) + j] ^ t[j])
    return [w[16 * r:16 * (r + 1)] for r in range(11)]

def _decrypt_block(block, rks):
    s = [b ^ k for b, k in zip(block, rks[10])]
    for rnd in range(9, 0, -1):
        s = [_INV_SBOX[b] for b in s]
        # InvShiftRows
        s = [s[0], s[13], s[10], s[7],
             s[4], s[1], s[14], s[11],
             s[8], s[5], s[2], s[15],
             s[12], s[9], s[6], s[3]]
        s = [b ^ k for b, k in zip(s, rks[rnd])]
        # InvMixColumns
        out = [0] * 16
        for c in range(4):
            a = s[4 * c:4 * c + 4]
            out[4 * c + 0] = _gmul(a[0], 14) ^ _gmul(a[1], 11) ^ _gmul(a[2], 13) ^ _gmul(a[3], 9)
            out[4 * c + 1] = _gmul(a[0], 9) ^ _gmul(a[1], 14) ^ _gmul(a[2], 11) ^ _gmul(a[3], 13)
            out[4 * c + 2] = _gmul(a[0], 13) ^ _gmul(a[1], 9) ^ _gmul(a[2], 14) ^ _gmul(a[3], 11)
            out[4 * c + 3] = _gmul(a[0], 11) ^ _gmul(a[1], 13) ^ _gmul(a[2], 9) ^ _gmul(a[3], 14)
        s = out
    s = [_INV_SBOX[b] for b in s]
    s = [s[0], s[13], s[10], s[7],
         s[4], s[1], s[14], s[11],
         s[8], s[5], s[2], s[15],
         s[12], s[9], s[6], s[3]]
    return bytes(b ^ k for b, k in zip(s, rks[0]))

def _aes_cbc_decrypt(data, key):
    rks = _expand_key(key)
    out = b''
    prev = key  # IV = key
    for i in range(0, len(data) - 15, 16):
        blk = data[i:i + 16]
        dec = _decrypt_block(blk, rks)
        out += bytes(d ^ p for d, p in zip(dec, prev))
        prev = blk
    if out:
        pad = out[-1]
        if 1 <= pad <= 16:
            out = out[:-pad]
    return out

# ---------- 页面抓取与解密 ----------
def _ctx():
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx

def _fetch_raw(url, referer=None, timeout=20):
    headers = {'User-Agent': UA, 'Referer': referer or (_CUR[0] + '/main.html')}
    if _requests is not None:
        r = _requests.get(url, headers=headers, timeout=timeout, verify=False)
        r.encoding = 'utf-8'
        return r.text
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout, context=_ctx()) as resp:
        return resp.read().decode('utf-8', 'ignore')

def _decrypt_page(page):
    divs = re.findall(r'<div[^>]*data-content[^>]*>(.*?)</div>', page or '', re.S)
    if not divs:
        return page or ''
    key = divs[0].strip()[:16].encode('utf-8')
    parts = []
    for i, d in enumerate(divs):
        ct = d.strip()
        if i == 0:
            ct = ct[16:]
        raw = base64.b64decode(ct)
        plain = _aes_cbc_decrypt(raw, key)
        parts.append(gzip.decompress(plain).decode('utf-8', 'ignore'))
    return ''.join(parts)

def _get_path(path, must=None):
    """按 HOSTS 轮换抓取并解密页面，成功后记住当前域名。
    must 为页面必须包含的标记，避免拿错域名返回的空壳页当成功。"""
    if path in _CACHE:
        return _CACHE[path]
    hosts = [_CUR[0]] + [h for h in HOSTS if h != _CUR[0]]
    last_err = None
    fallback = ''
    for host in hosts:
        try:
            page = _decrypt_page(_fetch_raw(host + path, referer=host + '/main.html'))
            if must and must not in page:
                fallback = fallback or page
                continue
            if 'listpic' in page or len(page) > 5000:
                _CUR[0] = host
                _CACHE[path] = page
                return page
        except Exception as e:
            last_err = e
    if fallback:
        return fallback
    raise last_err or RuntimeError('all hosts failed')

def _clean(t):
    t = re.sub(r'[​-‏⁠-⁤﻿]', '', t or '')
    t = re.sub(r'<[^>]+>', ' ', t)
    return _html.unescape(re.sub(r'\s+', ' ', t)).strip()

def _parse_cards(page):
    items = []
    seen = set()
    for m in re.finditer(
            r'href="/vod/detail\.html\?id=(\d+)&(?:amp;)?type_id=(\d+)[^"]*"[^>]*>(.*?)</a>',
            page or '', re.S):
        vid, tid, inner = m.group(1), m.group(2), m.group(3)
        if vid in seen:
            continue
        name_m = re.search(r'class="vodname"[^>]*>([^<]+)<', inner)
        if not name_m:
            continue
        seen.add(vid)
        pic_m = re.search(r'data-original="([^"]+)"', inner)
        time_m = re.search(r'class="time"[^>]*>\s*([\d-]+)', inner)
        items.append({
            'vod_id': '%s_%s' % (vid, tid),
            'vod_name': _clean(name_m.group(1)),
            'vod_pic': pic_m.group(1) if pic_m else '',
            'vod_remarks': time_m.group(1) if time_m else '',
        })
    return items

def _parse_cats(page):
    pairs = {}
    for tid, name in re.findall(
            r'/vod/list\.html\?type_id=(\d+)"[^>]*>\s*([^<\s]{2,12})\s*<', page or ''):
        pairs.setdefault(tid, name.strip())
    cats = [(t, n) for t, n in pairs.items() if n]
    cats.sort(key=lambda x: int(x[0]))
    return cats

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

def _split_vid(raw):
    raw = _norm_id(raw)
    if '$' in raw:
        raw = raw.split('$')[-1]
    m = re.match(r'(\d+)(?:_(\d+))?', raw)
    if not m:
        return '', ''
    return m.group(1), (m.group(2) or '')

class Spider(BaseSpider):
    def getName(self):
        return 'bbc03'

    def getDependence(self):
        return []

    def init(self, extend=''):
        _CACHE.clear()
        _CUR[0] = HOSTS[0]
        ext = str(extend or '').strip()
        if ext:
            try:
                obj = json.loads(ext)
                ext = str(obj.get('host') or obj.get('url') or '')
            except Exception:
                pass
            if ext.startswith('http'):
                host = ext.rstrip('/')
                if host not in HOSTS:
                    HOSTS.insert(0, host)
                _CUR[0] = host

    def destroy(self):
        pass

    def homeContent(self, filter=''):
        cats = CATS
        items = []
        try:
            page = _get_path('/main.html')
            parsed = _parse_cats(page)
            if len(parsed) >= 4:
                cats = parsed
            items = _parse_cards(page)
        except Exception:
            pass
        return {
            'class': [{'type_id': c[0], 'type_name': c[1]} for c in cats],
            'list': items,
        }

    def homeVideoContent(self):
        try:
            items = _parse_cards(_get_path('/main.html'))
        except Exception:
            items = []
        return {'list': items, 'page': 1, 'pagecount': 0, 'total': len(items)}

    def categoryContent(self, tid=None, pg=1, filter=False, extend=None):
        pg = _norm_pg(pg)
        cid = _norm_id(tid) or CATS[0][0]
        path = '/vod/list.html?type_id=%s&page=%d' % (cid, pg)
        items, pagecount = [], 0
        try:
            page = _get_path(path, must='listpic')
            items = _parse_cards(page)
            dm = re.search(r'drawPage\("[^"]+",\s*(\d+)\s*,\s*\d+\s*,\s*(\d+)', page)
            if dm:
                total, limit = int(dm.group(1)), max(int(dm.group(2)), 1)
                pagecount = (total + limit - 1) // limit
        except Exception:
            pass
        if not items:
            items = _diag('分类暂时打不开，域名可能已轮换')
        return {'list': items, 'page': pg, 'pagecount': pagecount, 'total': 0}

    def detailContent(self, ids=None):
        vid, tid = _split_vid(ids)
        if not vid:
            return {'list': []}
        path = '/vod/detail.html?id=%s&type_id=%s&cate_id=0' % (vid, tid or '0')
        try:
            page = _get_path(path, must='正在播放')
        except Exception:
            page = ''
        title = ''
        tm = re.search(r'正在播放：([^<]+)<', page or '')
        if tm:
            title = _clean(tm.group(1))
        if not title:
            return {'list': _diag('详情暂时打不开，稍后再试')}
        return {'list': [{
            'vod_id': '%s_%s' % (vid, tid),
            'vod_name': title,
            'vod_pic': '',
            'vod_actor': '',
            'vod_director': '',
            'vod_remarks': '',
            'vod_year': '',
            'vod_area': '',
            'vod_content': title,
            'type_name': '',
            'vod_tag': '',
            'vod_play_from': '在线播放',
            'vod_play_url': '播放$%s_%s' % (vid, tid),
            'stills': [],
        }]}

    def searchContent(self, key='', quick=False, pg=1):
        # 站点无搜索功能（keyword 参数被忽略），返回空结果
        return {'list': [], 'page': _norm_pg(pg), 'pagecount': 0, 'total': 0}

    def playerContent(self, flag='', id='', vipFlags=None):
        raw = _norm_id(id)
        header = {'User-Agent': UA, 'Referer': _CUR[0] + '/'}
        if raw.startswith('http') and ('.m3u8' in raw or '.mp4' in raw):
            return {'parse': 0, 'playUrl': raw, 'url': raw, 'header': header}
        vid, tid = _split_vid(raw)
        if not vid:
            return {'parse': 0, 'playUrl': '', 'url': '', 'header': header, 'msg': '播放地址无效'}
        path = '/vod/detail.html?id=%s&type_id=%s&cate_id=0' % (vid, tid or '0')
        try:
            page = _get_path(path, must='.m3u8')
        except Exception:
            page = ''
        stream = ''
        sm = re.search(r'<source[^>]+src="(https?://[^"]+\.m3u8[^"]*)"', page or '')
        if not sm:
            sm = re.search(r'https?://[^\s"\'<>\\]+\.m3u8[^\s"\'<>\\]*', page or '')
        if sm:
            stream = sm.group(1) if sm.lastindex else sm.group(0)
        if not stream:
            return {'parse': 1, 'playUrl': _CUR[0] + path, 'url': _CUR[0] + path, 'header': header}
        return {'parse': 1, 'playUrl': _CUR[0] + path, 'url': _CUR[0] + path, 'header': header}

    def localProxy(self, param=None):
        return [404, 'text/plain', '', {}]

    def isVideoFormat(self, url):
        url = (url or '').lower()
        return '.m3u8' in url or '.mp4' in url

    def manualVideoCheck(self):
        return False

    def action(self, action=None):
        return {}
