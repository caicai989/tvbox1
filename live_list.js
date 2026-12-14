// OK影视（TVBox / FongMi）JS 爬虫源：直播平台 -> 主播列表 -> 直接播放
// 按原 JSBox 脚本《直播 - 秋名山见》2.2 的逻辑移植，不需要填 ext：
//   1. 先请求作者配置文件，取其中 base64 的 turl 解出数据根地址
//   2. 根地址 + "json.txt" 返回平台列表 { pingtai: [{ xinimg, title, Number, address }] }
//   3. 根地址 + 平台 address 返回主播列表 { zhubo: [{ img, title, address }] }
// 如需换接口，可在 OK影视 配置的 ext 里填另一个同格式的配置文件地址覆盖。

let CONFIG_URL = 'https://iphone8.vip/config/qmszb.json';

const HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Linux; Android 4.4.2; OPPO R11 Build/NMF26X) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/30.0.0.0 Mobile Safari/537.36'
};

let platforms = [];
let baseUrl = '';

function fetchJson(url) {
    const res = req(url, { headers: HEADERS });
    const text = typeof res === 'string' ? res : (res.content || '');
    return JSON.parse(text);
}

// 纯 JS base64 解码（只用于解接口地址这类 ASCII 文本，不依赖引擎的 atob）
function b64decode(s) {
    const chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
    let out = '';
    let buf = 0;
    let bits = 0;
    const clean = String(s || '').replace(/[^A-Za-z0-9+/=]/g, '');
    for (let i = 0; i < clean.length; i++) {
        const c = clean[i];
        if (c === '=') break;
        buf = (buf << 6) | chars.indexOf(c);
        bits += 6;
        if (bits >= 8) {
            bits -= 8;
            out += String.fromCharCode((buf >> bits) & 0xff);
        }
    }
    return out;
}

function joinUrl(base, path) {
    const p = String(path || '').trim();
    if (/^https?:\/\//.test(p)) return p;
    if (!base) return p;
    return base.replace(/\/?$/, '/') + p.replace(/^\//, '');
}

function loadPlatforms() {
    if (platforms.length) return platforms;
    const cfg = fetchJson(CONFIG_URL);
    let list = [];
    if (cfg && cfg.turl) {
        // 原脚本格式：配置文件只给根地址，平台列表在根地址 + json.txt
        baseUrl = b64decode(cfg.turl);
        const raw = fetchJson(joinUrl(baseUrl, 'json.txt'));
        list = (raw && (raw.pingtai || raw.data || raw.list)) || [];
    } else if (Array.isArray(cfg)) {
        list = cfg;
    } else if (cfg) {
        list = cfg.pingtai || cfg.data || cfg.list || cfg.platforms || [];
    }
    platforms = list.map((j, i) => ({
        id: String(i),
        name: (j.title || j.name || ('平台' + (i + 1))) + (j.Number ? '(' + j.Number + ')' : ''),
        url: joinUrl(baseUrl, j.address || j.url || j.id || ''),
        img: j.xinimg || j.img || j.logo || ''
    })).filter(p => p.url);
    return platforms;
}

function loadStreamers(platform) {
    const raw = fetchJson(platform.url);
    const list = Array.isArray(raw) ? raw : ((raw && (raw.zhubo || raw.data || raw.list)) || []);
    return list.map((j, i) => ({
        name: j.title || j.name || ('主播' + (i + 1)),
        img: j.img || j.xinimg || j.logo || '',
        url: String(j.address || j.url || j.id || '').trim()
    })).filter(s => s.url);
}

function toVod(s, platformName) {
    return {
        vod_id: encodeURIComponent(JSON.stringify({ name: s.name, img: s.img, url: s.url, from: platformName })),
        vod_name: s.name,
        vod_pic: s.img,
        vod_remarks: platformName
    };
}

async function init(cfg) {
    if (cfg && cfg.ext && /^https?:\/\//.test(cfg.ext)) {
        CONFIG_URL = cfg.ext;
        platforms = [];
        baseUrl = '';
    }
}

async function home(filter) {
    const list = loadPlatforms();
    return JSON.stringify({
        class: list.map(p => ({ type_id: p.id, type_name: p.name })),
        filters: {}
    });
}

async function homeVod() {
    const list = loadPlatforms();
    if (!list.length) return JSON.stringify({ list: [] });
    try {
        const streamers = loadStreamers(list[0]);
        return JSON.stringify({ list: streamers.slice(0, 60).map(s => toVod(s, list[0].name)) });
    } catch (e) {
        return JSON.stringify({ list: [] });
    }
}

async function category(tid, pg, filter, extend) {
    const list = loadPlatforms();
    const platform = list.find(p => p.id === String(tid)) || list[0];
    const streamers = loadStreamers(platform);
    return JSON.stringify({
        page: 1,
        pagecount: 1,
        limit: streamers.length,
        total: streamers.length,
        list: streamers.map(s => toVod(s, platform.name))
    });
}

async function detail(id) {
    const info = JSON.parse(decodeURIComponent(id));
    return JSON.stringify({
        list: [{
            vod_id: id,
            vod_name: info.name,
            vod_pic: info.img,
            vod_play_from: info.from || '直播',
            vod_play_url: '播放$' + info.url
        }]
    });
}

async function play(flag, id, flags) {
    return JSON.stringify({
        parse: 0,
        url: id,
        header: HEADERS
    });
}

async function search(wd, quick, pg) {
    const list = loadPlatforms();
    const out = [];
    for (const p of list) {
        try {
            loadStreamers(p)
                .filter(s => s.name.indexOf(wd) >= 0)
                .forEach(s => out.push(toVod(s, p.name)));
        } catch (e) { /* 单个平台失败跳过 */ }
    }
    return JSON.stringify({ list: out });
}

export function __jsEvalReturn() {
    return { init, home, homeVod, category, detail, play, search };
}
