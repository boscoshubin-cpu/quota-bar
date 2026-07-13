#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Quota Bar — macOS 菜单栏小工具
在菜单栏同时显示：
  • Claude 订阅用量窗口（5 小时窗 / 7 天窗），数据来自 Claude 桌面 App 的 OAuth token
    调用 https://api.anthropic.com/api/oauth/usage
  • 本机 hermes 接的 DeepSeek(dsv4) 账户余额，来自 ~/.hermes/.env 里的 DEEPSEEK_API_KEY
    调用 https://api.deepseek.com/user/balance

不做任何 token 刷新：每次刷新都重新读取并解密 Claude 桌面 App 的 config.json，
所以只要平时在用 Claude 桌面 App（它会自动续期 token），这里就一直有效。
"""

import base64
import hashlib
import json
import os
import subprocess
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone

import rumps

# ---------- 配置 ----------
REFRESH_SECONDS = 120  # 每 2 分钟刷新一次
CLAUDE_CONFIG = os.path.expanduser(
    "~/Library/Application Support/Claude/config.json"
)
HERMES_ENV = os.path.expanduser("~/.hermes/.env")
SAFE_STORAGE_SERVICE = "Claude Safe Storage"
USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
DEEPSEEK_BALANCE_URL = "https://api.deepseek.com/user/balance"
DEEPSEEK_BASE_DEFAULT = "https://api.deepseek.com"


# ---------- Claude 用量 ----------
def _safe_storage_key():
    """从 macOS 钥匙串取 Electron safeStorage 的密码，派生 AES-128 key。"""
    pw = subprocess.run(
        ["security", "find-generic-password", "-s", SAFE_STORAGE_SERVICE, "-w"],
        capture_output=True, text=True, timeout=10,
    ).stdout.strip()
    if not pw:
        raise RuntimeError("读不到钥匙串 'Claude Safe Storage'")
    return hashlib.pbkdf2_hmac("sha1", pw.encode(), b"saltysalt", 1003, 16)


def _decrypt_v10(blob_b64, aes_key):
    """解密 Electron safeStorage 的 v10(AES-128-CBC) 数据。"""
    enc = base64.b64decode(blob_b64)
    if enc[:3] != b"v10":
        raise RuntimeError("token 格式不是 v10")
    out = subprocess.run(
        ["openssl", "enc", "-aes-128-cbc", "-d",
         "-K", aes_key.hex(), "-iv", "20" * 16],
        input=enc[3:], capture_output=True, timeout=10,
    )
    if out.returncode != 0:
        raise RuntimeError("解密失败：" + out.stderr.decode(errors="replace")[:120])
    return json.loads(out.stdout)


def _current_claude_token():
    """读取并解密 Claude 桌面 App 的 token，返回未过期的 access token。"""
    cfg = json.load(open(CLAUDE_CONFIG))
    blob = cfg.get("oauth:tokenCacheV2") or cfg.get("oauth:tokenCache")
    if not blob:
        raise RuntimeError("config.json 里没有 oauth token，先登录 Claude 桌面 App")
    entries = _decrypt_v10(blob, _safe_storage_key())
    now_ms = time.time() * 1000
    valid = [v for v in entries.values()
             if isinstance(v, dict) and v.get("token") and v.get("expiresAt", 0) > now_ms]
    if not valid:
        raise RuntimeError("token 已过期，打开一次 Claude 桌面 App 续期即可")
    valid.sort(key=lambda v: v.get("expiresAt", 0), reverse=True)
    return valid[0]["token"]


def fetch_claude_usage():
    """返回 dict：{'session':pct, 'weekly':pct, 'scoped':(name,pct)|None, 'reset':dt|None}。"""
    token = _current_claude_token()
    req = urllib.request.Request(
        USAGE_URL,
        headers={
            "Authorization": "Bearer " + token,
            "anthropic-beta": "oauth-2025-04-20",
            "User-Agent": "quota-bar/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.load(r)

    out = {"session": None, "weekly": None, "scoped": None, "reset": None}
    for lim in data.get("limits", []):
        kind = lim.get("kind")
        pct = lim.get("percent")
        if kind == "session":
            out["session"] = pct
            out["reset"] = _parse_dt(lim.get("resets_at"))
        elif kind == "weekly_all":
            out["weekly"] = pct
        elif kind == "weekly_scoped":
            name = (lim.get("scope") or {}).get("model", {}).get("display_name") or "scoped"
            out["scoped"] = (name, pct)
    # 兜底：老结构
    if out["session"] is None and isinstance(data.get("five_hour"), dict):
        out["session"] = round(data["five_hour"].get("utilization", 0))
        out["reset"] = _parse_dt(data["five_hour"].get("resets_at"))
    if out["weekly"] is None and isinstance(data.get("seven_day"), dict):
        out["weekly"] = round(data["seven_day"].get("utilization", 0))
    return out


# ---------- DeepSeek 余额 ----------
def _read_env(path, key):
    try:
        for line in open(path, encoding="utf-8", errors="replace"):
            line = line.strip()
            if line.startswith(key + "="):
                return line[len(key) + 1:].strip().strip('"').strip("'")
    except FileNotFoundError:
        pass
    return None


def fetch_deepseek_balance():
    """返回 dict：{'balance':str, 'currency':str, 'available':bool}。"""
    key = _read_env(HERMES_ENV, "DEEPSEEK_API_KEY")
    if not key:
        raise RuntimeError("~/.hermes/.env 里没有 DEEPSEEK_API_KEY")
    base = _read_env(HERMES_ENV, "DEEPSEEK_BASE_URL") or DEEPSEEK_BASE_DEFAULT
    url = base.rstrip("/") + "/user/balance"
    req = urllib.request.Request(
        url, headers={"Authorization": "Bearer " + key, "Accept": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.load(r)
    infos = data.get("balance_infos") or [{}]
    info = infos[0]
    return {
        "balance": info.get("total_balance", "?"),
        "currency": info.get("currency", ""),
        "available": data.get("is_available", False),
    }


# ---------- 工具 ----------
def _parse_dt(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None


def _fmt_reset(dt):
    if not dt:
        return "?"
    delta = dt - datetime.now(timezone.utc)
    mins = int(delta.total_seconds() // 60)
    if mins < 0:
        return "已重置"
    if mins < 60:
        return f"{mins} 分钟后重置"
    hours = mins / 60
    if hours < 24:
        return f"{hours:.1f} 小时后重置"
    return f"{hours/24:.1f} 天后重置"


def _cur_symbol(cur):
    return {"CNY": "¥", "USD": "$"}.get(cur, cur + " ")


# ---------- 菜单栏 App ----------
class QuotaBar(rumps.App):
    def __init__(self):
        super().__init__("Quota", title="… 额度", quit_button=None)
        self.m_claude = rumps.MenuItem("Claude：加载中…")
        self.m_claude_week = rumps.MenuItem("")
        self.m_claude_scoped = rumps.MenuItem("")
        self.m_claude_reset = rumps.MenuItem("")
        self.m_ds = rumps.MenuItem("DeepSeek：加载中…")
        self.m_updated = rumps.MenuItem("")
        self.menu = [
            self.m_claude,
            self.m_claude_week,
            self.m_claude_scoped,
            self.m_claude_reset,
            None,
            self.m_ds,
            None,
            self.m_updated,
            rumps.MenuItem("立即刷新", callback=self.on_refresh),
            rumps.MenuItem("退出", callback=rumps.quit_application),
        ]
        self.refresh(None)

    @rumps.timer(REFRESH_SECONDS)
    def _tick(self, _):
        self.refresh(None)

    def on_refresh(self, _):
        self.refresh(None)

    def refresh(self, _):
        title_bits = []

        # Claude
        try:
            c = fetch_claude_usage()
            sess = c["session"]
            week = c["weekly"]
            title_bits.append(f"C {sess}%")
            self.m_claude.title = f"Claude 5小时窗：{sess}%  {_bar(sess)}"
            self.m_claude_week.title = f"Claude 7天窗：{week}%  {_bar(week)}"
            if c["scoped"]:
                nm, p = c["scoped"]
                self.m_claude_scoped.title = f"  └ {nm}（周）：{p}%"
            else:
                self.m_claude_scoped.title = ""
            self.m_claude_reset.title = f"  5小时窗 {_fmt_reset(c['reset'])}"
        except Exception as e:
            self.m_claude.title = "Claude：读取失败"
            self.m_claude_week.title = f"  {e}"
            self.m_claude_scoped.title = ""
            self.m_claude_reset.title = ""
            title_bits.append("C —")

        # DeepSeek
        try:
            d = fetch_deepseek_balance()
            sym = _cur_symbol(d["currency"])
            bal = d["balance"]
            title_bits.append(f"DS {sym}{bal}")
            warn = "" if d["available"] else "（余额不足/不可用）"
            self.m_ds.title = f"DeepSeek 余额：{sym}{bal} {d['currency']}{warn}"
        except Exception as e:
            self.m_ds.title = f"DeepSeek：读取失败 — {e}"
            title_bits.append("DS —")

        self.title = " · ".join(title_bits) if title_bits else "额度"
        self.m_updated.title = "更新于 " + datetime.now().strftime("%H:%M:%S")


def _bar(pct, width=10):
    if pct is None:
        return ""
    pct = max(0, min(100, int(pct)))
    filled = round(pct / 100 * width)
    return "▓" * filled + "░" * (width - filled)


if __name__ == "__main__":
    QuotaBar().run()
