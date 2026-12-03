# -*- coding: utf-8 -*-
"""
把本机扫码成功获得的抖音会话 Cookie 导入线上系统。
用法:
    .venv\\Scripts\\python scripts\\import_session.py
可选参数:
    --base 系统地址（默认本机演示环境 http://127.0.0.1:8300；线上地址自行传入）
    --account-id 工作空间账号 ID（默认 1 = 枫1）
    --password 管理员密码（默认 Demo-Toker-2026!）
    --cookies 会话 Cookie 文件（默认 var/qrlogin/session-cookies.json）
"""
import argparse
import json
import sys
import urllib.request

DEFAULT_BASE = 'http://127.0.0.1:8300'

# 核心会话 Cookie（按需补充）；只保留抖音主域，避免白名单外的 .bytedance.com 等被拒
CORE_NAMES = [
    'sessionid', 'sessionid_ss', 'sid_guard', 'sid_tt', 'uid_tt', 'uid_tt_ss',
    'passport_csrf_token', 'passport_csrf_token_default', 'passport_auth_mix_state',
    'passport_mfa_token', 'ttwid', 'odin_tt', 'session_tlb_tag', 'd_ticket',
]
OK_DOMAINS = ('.douyin.com', 'douyin.com', 'creator.douyin.com', '.creator.douyin.com')


def call(method, base, path, body=None, token=None, timeout=180):
    req = urllib.request.Request(base + path, method=method)
    req.add_header('Content-Type', 'application/json')
    if token:
        req.add_header('Authorization', 'Bearer ' + token)
    data = json.dumps(body).encode() if body is not None else None
    try:
        with urllib.request.urlopen(req, data, timeout=timeout) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read())
        except Exception:
            return e.code, {'detail': str(e)}
    except Exception as e:
        return 0, {'detail': str(e)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default=DEFAULT_BASE)
    ap.add_argument('--account-id', type=int, default=1)
    ap.add_argument('--password', default='Demo-Toker-2026!')
    ap.add_argument('--cookies', default=r'var\qrlogin\session-cookies.json')
    args = ap.parse_args()

    try:
        cookies = json.load(open(args.cookies, encoding='utf-8'))
    except Exception as e:
        print(f'读取 Cookie 文件失败: {e}')
        sys.exit(1)

    filtered = [c for c in cookies if c['name'] in CORE_NAMES and c['domain'] in OK_DOMAINS]
    print(f'Cookie 总数 {len(cookies)}，选用核心会话 Cookie {len(filtered)} 个:')
    print(' ', [c['name'] for c in filtered])

    st, login = call('POST', args.base, '/api/v1/auth/login',
                     {'username': 'admin', 'password': args.password})
    token = login.get('token')
    if not token:
        print('管理员登录失败:', login)
        sys.exit(1)
    print('管理员登录: OK')

    payload = {'platform': 'douyin', 'session': {'cookies': filtered, 'nickname': '测试号'}}
    st, r = call('POST', args.base, f'/api/v1/workspace/accounts/{args.account_id}/session-import',
                 payload, token)
    print('session-import:', st, json.dumps(r, ensure_ascii=False)[:400])

    st, s = call('GET', args.base, f'/api/v1/workspace/accounts/{args.account_id}/session',
                 token=token)
    print('线上账号状态:', s.get('status'), '| nickname:', s.get('nickname'),
          '| session_expires_at:', s.get('session_expires_at'))
    if s.get('status') == 'connected':
        print('✅ 导入成功，线上账号已连接！')


if __name__ == '__main__':
    main()
