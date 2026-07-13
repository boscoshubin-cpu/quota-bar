# Quota Bar

A tiny macOS menu bar app that shows two numbers at a glance:

- **Claude subscription usage** — your 5‑hour and 7‑day rolling windows (the same data as `/usage`)
- **DeepSeek account balance** — the balance of the DeepSeek key your local tooling uses

The menu bar reads like `C 75% · DS ¥7.82`. Click it for details, a reset countdown, and a manual refresh. Refreshes every 2 minutes by default.

> 一个极简的 macOS 菜单栏小工具，一眼看两个额度：**Claude 订阅用量窗口**（5 小时 / 7 天）和 **DeepSeek 账户余额**。

## 🔒 Privacy — everything stays on your Mac

This is a **100% local** tool. There is **no server, no telemetry, no analytics, no third party**.

- It only ever makes two HTTPS calls, both to the official upstreams you already use:
  - `GET https://api.anthropic.com/api/oauth/usage`
  - `GET https://api.deepseek.com/user/balance`
- Your Claude OAuth token is **read from the Claude desktop app's own local storage and used only to call Anthropic's own API**. It is never written to disk, never logged, never sent anywhere else.
- Your DeepSeek API key is read from your local env file and used only to call DeepSeek. Same story.
- No credentials are bundled in this repo. The app resolves them at runtime from your machine.
- The code is short and single‑file ([`quota_bar.py`](quota_bar.py)) — read it before you run it.

> 完全本地运行：没有服务器、没有埋点、没有任何第三方。只调用你本来就在用的两个官方接口；token/key 只在本机读取、只用于调对应官方 API，不落盘、不打日志、不外发。

## How it gets the data

| Data | Source | Notes |
|------|--------|-------|
| Claude usage | `GET /api/oauth/usage` | Uses the OAuth token the **Claude desktop app** stores in `~/Library/Application Support/Claude/config.json` (key `oauth:tokenCacheV2`). It is Electron `safeStorage` `v10` = AES‑128‑CBC; the AES key is derived via `PBKDF2‑SHA1(keychain password "Claude Safe Storage", salt="saltysalt", 1003, 16)`, IV = 16×`0x20`. The token is **re‑decrypted on every refresh**, so when the desktop app rotates it, this app follows automatically — no refresh logic of its own. |
| DeepSeek balance | `GET /user/balance` | API key read from `DEEPSEEK_API_KEY` in an env file (default `~/.hermes/.env`; `DEEPSEEK_BASE_URL` optional). |

**Requirement:** you keep using the Claude desktop app (it owns login and token rotation). If the token has expired *and* the app is closed, only the Claude row shows “open the Claude desktop app once to refresh”. The DeepSeek row is unaffected.

macOS will prompt once for keychain access to `Claude Safe Storage`; click **Always Allow** to avoid repeat prompts.

## Install / Uninstall

```bash
git clone <your-fork-url> quota-bar && cd quota-bar
./install.sh     # creates the venv, installs rumps, registers a login LaunchAgent, starts it
./uninstall.sh   # stops and removes it
```

`install.sh` creates the virtualenv on first run. If you prefer to do it manually:

```bash
python3.12 -m venv .venv
./.venv/bin/pip install rumps
```

## Configuration

Top of [`quota_bar.py`](quota_bar.py):

- `REFRESH_SECONDS` — refresh interval
- `HERMES_ENV` — path to the env file holding `DEEPSEEK_API_KEY` (change if you don't use hermes)

After editing, re‑run `./install.sh` or `launchctl kickstart -k gui/$(id -u)/com.quotabar.menubar`.

## Files

- `quota_bar.py` — the whole app (a [rumps](https://github.com/jaredks/rumps) menu bar program)
- `com.quotabar.menubar.plist` — LaunchAgent template (`install.sh` fills in real paths)
- `install.sh` / `uninstall.sh`
- Log: `~/Library/Logs/quotabar.log`

## Caveats

- `/api/oauth/usage` is an **undocumented** endpoint used by Claude's own apps; Anthropic may change it. The code keeps a fallback for the older response shape.
- macOS + a Claude **Pro/Max** subscription (not API billing) is the intended setup.

## License

MIT — see [LICENSE](LICENSE).
