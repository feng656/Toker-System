# -*- coding: utf-8 -*-
"""
本地抖音扫码登录复现实验（诊断用）
- 用本机真实 Chrome（headed）打开创作者中心登录页
- 持续抓取官方登录二维码 → 本地 HTTP 页面展示（http://127.0.0.1:8310）
- 手机扫码确认后，记录 check_qrconnect 响应、页面跳转与 Cookie 变化
- 成功后把会话 Cookie 存到 var/qrlogin/session-cookies.json
"""
import asyncio
import base64
import io
import json
import os
import re
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

from playwright.async_api import async_playwright

WORK = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'var', 'qrlogin'))
os.makedirs(WORK, exist_ok=True)
QR_PATH = os.path.join(WORK, 'qr.png')
STATUS_PATH = os.path.join(WORK, 'status.json')
LOG_PATH = os.path.join(WORK, 'flow.log')

STATE = {
    'status': 'starting',
    'detail': '',
    'updated': datetime.now(timezone.utc).isoformat(),
    'qr_updated': 0,
    'confirm_seen': False,
}
_lock = threading.Lock()
LOG = []


def log(msg):
    line = f"{datetime.now().strftime('%H:%M:%S')} {msg}"
    LOG.append(line)
    print(line, flush=True)
    try:
        with open(LOG_PATH, 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except Exception:
        pass


def set_state(**kw):
    with _lock:
        STATE.update(kw)
        STATE['updated'] = datetime.now(timezone.utc).isoformat()
        with open(STATUS_PATH, 'w', encoding='utf-8') as f:
            json.dump(STATE, f, ensure_ascii=False)


HTML = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>抖音扫码登录（本地实验）</title>
<style>
body{font-family:"Microsoft YaHei",sans-serif;background:#111;color:#eee;display:flex;flex-direction:column;align-items:center;padding-top:40px}
h2{font-weight:400}.box{background:#fff;padding:14px;border-radius:10px;margin:16px}
img{width:280px;height:280px;image-rendering:pixelated}
#st{color:#7fd17f;font-size:15px;min-height:40px;max-width:640px;line-height:1.6}
#d{color:#999;font-size:12px;margin-top:8px}
</style></head><body>
<h2>请用手机抖音扫下方二维码（约 60 秒自动换新，页面每 2 秒刷新）</h2>
<div class="box"><img id="q" src="/qr.png" alt="二维码"></div>
<div id="st">等待二维码…</div><div id="d"></div>
<script>
async function tick(){
  try{
    const r=await fetch('/status.json?t='+Date.now());const s=await r.json();
    document.getElementById('st').textContent='状态：'+s.status+(s.detail?(' — '+s.detail):'');
    document.getElementById('d').textContent='更新 '+s.updated;
    if(s.qr_updated!==window._q){window._q=s.qr_updated;
      const img=document.getElementById('q');img.src='/qr.png?t='+Date.now();}
  }catch(e){}
}
setInterval(tick,2000);tick();
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split('?')[0]
        if path == '/':
            body = HTML.encode('utf-8')
            ctype = 'text/html; charset=utf-8'
        elif path == '/qr.png':
            try:
                with open(QR_PATH, 'rb') as f:
                    body = f.read()
                ctype = 'image/png'
            except Exception:
                body = b''
                ctype = 'image/png'
        elif path == '/status.json':
            with _lock:
                body = json.dumps(STATE, ensure_ascii=False).encode('utf-8')
            ctype = 'application/json; charset=utf-8'
        else:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def start_server():
    srv = HTTPServer(('127.0.0.1', 8310), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


QR_SELECTORS = [
    '#douyin_login_comp_scan_code_qrcode img',
    '[class*="qrcode"] img',
    '[class*="qr"] img[src^="data:image"]',
    'img[src^="data:image/png;base64"]',
    'img[src^="data:image/jpeg;base64"]',
]

LOGIN_OK_PATTERNS = [
    'creator-micro/home',
    'creator.douyin.com/creator-micro',
]


def looks_logged_in(url: str) -> bool:
    # SPA 页面 URL 不变，不能用 URL 判断；改用会话 Cookie
    return False


async def main():
    start_server()
    log('HTTP 服务已启动: http://127.0.0.1:8310')
    set_state(status='启动浏览器', detail='正在打开抖音创作者中心…')
    async with async_playwright() as p:
        try:
            browser = await p.chromium.launch(channel='chrome', headless=False)
        except Exception as e:
            log(f'用本机 Chrome 启动失败: {e}，退回 playwright 自带 chromium')
            browser = await p.chromium.launch(headless=False)
        ctx = await browser.new_context(viewport={'width': 1280, 'height': 900},
                                        locale='zh-CN', timezone_id='Asia/Shanghai')
        page = await ctx.new_page()
        confirm_seen = False

        async def on_response(resp):
            nonlocal confirm_seen
            u = resp.url.lower()
            if 'check_qrconnect' in u:
                try:
                    payload = await resp.json()
                    data = payload.get('data') if isinstance(payload, dict) else None
                    status = data.get('status') if isinstance(data, dict) else None
                    log(f'[check_qrconnect] http={resp.status} status={status} body_head={json.dumps(payload, ensure_ascii=False)[:200]}')
                    if status in ('1', '2', 'CONFIRMED', 'confirmed') or (isinstance(status, str) and '确认' in status):
                        confirm_seen = True
                        set_state(status='手机已确认！', detail='passport 已收到确认，等待页面跳转…', confirm_seen=True)
                except Exception as e:
                    log(f'[check_qrconnect] http={resp.status} 解析失败 {e}')
            elif 'get_qrcode' in u:
                log(f'[get_qrcode] http={resp.status}')

        page.on('response', lambda r: asyncio.create_task(on_response(r)))
        page.on('framenavigated', lambda f: log(f'[导航] {f.url.split("?")[0][:140]}'))

        last_poll_status = None

        async def on_response(resp):
            nonlocal confirm_seen, last_poll_status
            u = resp.url.lower()
            if 'check_qrconnect' in u:
                try:
                    payload = await resp.json()
                    data = payload.get('data') if isinstance(payload, dict) else None
                    status = data.get('status') if isinstance(data, dict) else None
                    if status != last_poll_status:
                        log(f'[check_qrconnect] 状态变化: {last_poll_status} -> {status} http={resp.status} body_head={json.dumps(payload, ensure_ascii=False)[:220]}')
                        last_poll_status = status
                        set_state(status=f'passport 状态: {status}', detail='手机确认后这里应变为 scanned/confirmed')
                    if status in ('scanned', 'confirmed', 'success') or (isinstance(status, str) and ('确认' in status or 'scan' in status)):
                        confirm_seen = True
                        set_state(status='手机已确认！', detail='passport 已收到确认，等待会话落定…', confirm_seen=True)
                except Exception as e:
                    log(f'[check_qrconnect] http={resp.status} 解析失败 {e}')
            elif 'get_qrcode' in u:
                log(f'[get_qrcode] http={resp.status}')

        log('打开创作者中心…')
        await page.goto('https://creator.douyin.com/creator-micro/home',
                        wait_until='domcontentloaded', timeout=45000)
        await page.wait_for_timeout(6000)

        qr_found = False
        for sel in QR_SELECTORS:
            try:
                loc = page.locator(sel).first
                if await loc.count() > 0:
                    qr_found = True
                    break
            except Exception:
                continue
        if not qr_found:
            log('未找到二维码元素，页面快照(前800字):')
            log((await page.content())[:800].replace('\n', ' ')[:800])
            set_state(status='未找到二维码', detail='页面结构与预期不同，查看 flow.log')
            await page.wait_for_timeout(30000)
            return

        qr_loc = page.locator(QR_SELECTORS[0]).first
        log('二维码元素已找到，开始轮询…')
        set_state(status='二维码已就绪', detail='请用手机抖音扫码并点确认')
        last_src = None
        start = time.time()
        while time.time() - start < 420:
            # 更新二维码
            try:
                src = await qr_loc.get_attribute('src') or ''
                if src and src != last_src and ';base64,' in src:
                    raw = base64.b64decode(src.split(',', 1)[1])
                    with open(QR_PATH, 'wb') as f:
                        f.write(raw)
                    last_src = src
                    set_state(status='等待扫码确认', detail='二维码有效，请尽快扫（自动换新）',
                              qr_updated=int(time.time() * 1000))
            except Exception as e:
                log(f'取二维码失败: {e}')
            # 登录成功判定：出现 sessionid* 会话 Cookie
            cookies = await ctx.cookies()
            names = sorted({c['name'] for c in cookies})
            session_cookies = [n for n in names if n.startswith('sessionid')]
            if session_cookies:
                log(f'[成功] 页面已登录: {page.url[:120]}')
                log(f'[成功] 会话 Cookie: {session_cookies}')
                log(f'[成功] 全部 Cookie 名称({len(names)}): {names[:40]}')
                with open(os.path.join(WORK, 'session-cookies.json'), 'w', encoding='utf-8') as f:
                    json.dump(cookies, f, ensure_ascii=False, indent=2)
                set_state(status='✅ 登录成功！正在自动导入线上系统…', detail='请稍候，正在把会话推送到线上')
                await page.screenshot(path=os.path.join(WORK, 'logged-in.png'))
                try:
                    import urllib.request
                    CORE = ['sessionid', 'sessionid_ss', 'sid_guard', 'sid_tt', 'uid_tt', 'uid_tt_ss',
                            'passport_csrf_token', 'passport_csrf_token_default', 'passport_auth_mix_state',
                            'passport_mfa_token', 'ttwid', 'odin_tt', 'session_tlb_tag', 'd_ticket']
                    OKD = ('.douyin.com', 'douyin.com', 'creator.douyin.com', '.creator.douyin.com')
                    filtered = [c for c in cookies if c['name'] in CORE and c['domain'] in OKD]
                    # 默认指向本机演示环境；线上部署地址请通过 TOKER_BASE 环境变量传入
                    base = os.environ.get('TOKER_BASE', 'http://127.0.0.1:8300')
                    pw = os.environ.get('TOKER_ADMIN_PASSWORD', 'Demo-Toker-2026!')

                    def call(method, path, body=None, token=None):
                        req = urllib.request.Request(base + path, method=method)
                        req.add_header('Content-Type', 'application/json')
                        if token:
                            req.add_header('Authorization', 'Bearer ' + token)
                        data = json.dumps(body).encode() if body is not None else None
                        with urllib.request.urlopen(req, data, timeout=180) as r:
                            return json.loads(r.read())

                    login_r = call('POST', '/api/v1/auth/login', {'username': 'admin', 'password': pw})
                    tok = login_r.get('token')
                    if tok:
                        aid = os.environ.get('TOKER_ACCOUNT_ID', '1')
                        label = os.environ.get('TOKER_ACCOUNT_LABEL', '枫1')
                        imp = call('POST', f'/api/v1/workspace/accounts/{aid}/session-import',
                                   {'platform': 'douyin', 'session': {'cookies': filtered, 'nickname': label}}, tok)
                        st = call('GET', f'/api/v1/workspace/accounts/{aid}/session', token=tok)
                        log(f'[导入] 账号#{aid} 线上状态: {st.get("status")} 到期: {st.get("session_expires_at")}')
                        set_state(status='🎉 全部完成！', detail=f'线上账号#{aid}（{label}）已连接（{st.get("status")}），可继续沙盒发布')
                    else:
                        log('[导入] 管理员登录失败，请手动运行 import_session.bat')
                        set_state(status='登录成功但导入失败', detail='请手动运行 import_session.bat')
                except Exception as e:
                    log(f'[导入] 异常: {e!r}')
                    set_state(status='登录成功但导入异常', detail='请手动运行 import_session.bat')
                await page.wait_for_timeout(90000)
                await browser.close()
                return
            await page.wait_for_timeout(3000)

        # 超时诊断
        url = page.url
        cookies = await ctx.cookies()
        log(f'[超时] 当前URL: {url[:140]}')
        log(f'[超时] Cookie 名称: {sorted({c["name"] for c in cookies})[:40]}')
        log(f'[超时] confirm_seen: {confirm_seen}')
        await page.screenshot(path=os.path.join(WORK, 'timeout-page.png'))
        set_state(status='超时未登录', detail=f'confirm_seen={confirm_seen}；详见 flow.log 与 timeout-page.png')
        await browser.close()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except Exception as e:
        log(f'异常: {e!r}')
        set_state(status='异常', detail=str(e)[:200])
