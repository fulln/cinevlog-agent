"""
Sanitized Playwright Chrome-DevTools-Protocol (CDP) Bilibili Batch Publisher.
Reuses an existing logged-in Chrome browser session via CDP (zero cookie scraping or password storage)
to upload Vlog MP4s, custom 16:9 magazine covers, tags, chapter descriptions, and verify 100% submission.
"""

import os
import time
from typing import Any, Dict, List, Optional


def resolve_chrome_cdp_ws_url(explicit_ws_url: Optional[str] = None) -> str:
    """Resolve Chrome CDP WebSocket URL from explicit arg, env var, or Chrome's DevToolsActivePort file."""
    if explicit_ws_url:
        return explicit_ws_url
    env_ws = os.environ.get("CHROME_CDP_WS_URL", "").strip()
    if env_ws:
        return env_ws

    candidates = []
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        candidates.append(os.path.join(local_app_data, "Google", "Chrome", "User Data", "DevToolsActivePort"))

    home = os.path.expanduser("~")
    candidates.extend([
        os.path.join(home, "Library", "Application Support", "Google", "Chrome", "DevToolsActivePort"),
        os.path.join(home, ".config", "google-chrome", "DevToolsActivePort"),
        os.path.join(home, ".config", "chromium", "DevToolsActivePort"),
    ])

    for port_file in candidates:
        if port_file and os.path.isfile(port_file):
            with open(port_file, "r", encoding="utf-8") as f:
                lines = [l.strip() for l in f if l.strip()]
            if len(lines) >= 2:
                return f"ws://127.0.0.1:{lines[0]}{lines[1]}"

    raise FileNotFoundError(
        "Could not find Chrome DevToolsActivePort. Start Chrome with `--remote-debugging-port=9222` "
        "(or enable remote debugging in `chrome://inspect/#remote-debugging`) or pass `--cdp-url`."
    )


def _cdp_set_file_input(cdp, js_expr: str, file_path: str) -> None:
    res = cdp.send("Runtime.evaluate", {"expression": js_expr, "returnByValue": False})
    obj_id = res.get("result", {}).get("objectId")
    if not obj_id:
        raise RuntimeError(f"Upload file input element not found for selector: {js_expr}")
    cdp.send("DOM.setFileInputFiles", {"objectId": obj_id, "files": [os.path.abspath(file_path)]})


def _upload_custom_cover(page, cdp, cover_path: Optional[str]) -> None:
    if not cover_path or not os.path.isfile(cover_path):
        return
    print(f"[Bilibili] Uploading custom cover: {cover_path}", flush=True)
    page.evaluate("""() => {
        const els = Array.from(document.querySelectorAll('div, span, button')).filter(
            e => e.innerText && (e.innerText.trim().includes('添加封面') || e.innerText.trim().includes('更改封面'))
        );
        els.sort((a, b) => a.children.length - b.children.length);
        if (els.length > 0) {
            els[0].scrollIntoView({ behavior: 'instant', block: 'center' });
            els[0].click();
        }
    }""")
    time.sleep(2.0)

    page.evaluate("""() => {
        const tabs = Array.from(document.querySelectorAll('div, span, button')).filter(
            e => e.children.length === 0 && e.innerText && e.innerText.trim() === '上传封面'
        );
        if (tabs.length > 0) tabs[0].click();
    }""")
    time.sleep(1.0)

    inputs_info = page.evaluate("""() => {
        return Array.from(document.querySelectorAll('input[type="file"]')).map((el, idx) => ({
            idx,
            accept: el.accept || ''
        }));
    }""")

    target_idx = -1
    for item in inputs_info:
        acc = item["accept"].lower()
        if any(ext in acc for ext in ("image", "png", "jpg", "jpeg")):
            target_idx = item["idx"]
    if target_idx == -1 and len(inputs_info) > 1:
        target_idx = inputs_info[-1]["idx"]

    if target_idx != -1:
        _cdp_set_file_input(cdp, f"document.querySelectorAll('input[type=\"file\"]')[{target_idx}]", cover_path)
        time.sleep(3.0)
        page.evaluate("""() => {
            const btns = Array.from(document.querySelectorAll('button, .bcc-button, div, span')).filter(
                b => b.children.length === 0 && b.innerText && ['完成', '确定', '确认上传'].includes(b.innerText.trim())
            );
            if (btns.length > 0) btns[btns.length - 1].click();
        }""")
        time.sleep(2.0)


def _wait_for_upload_complete(page, max_wait_sec: int = 720) -> bool:
    print("[Bilibili] Waiting for video upload to reach 100%...", flush=True)
    checks = max(1, max_wait_sec // 2)
    for wait_i in range(checks):
        st = page.evaluate("""() => {
            const bodyTxt = document.body ? document.body.innerText : '';
            const hasUploaded = bodyTxt.includes('上传完成') || bodyTxt.includes('已完成上传');
            const isUploading = bodyTxt.includes('上传中') || bodyTxt.includes('当前速度') || bodyTxt.includes('剩余时间');
            const lines = bodyTxt.split('\\n').filter(
                l => l.includes('已经上传') || l.includes('上传完成') || l.includes('上传中')
            );
            return {
                done: hasUploaded && !isUploading,
                progressLine: lines.slice(0, 3).join(' | ')
            };
        }""")
        if st.get("done"):
            print(f"[Bilibili] Video 100% uploaded ({st.get('progressLine')})", flush=True)
            return True
        if wait_i % 5 == 0:
            print(f"  ... [{wait_i * 2}s] {st.get('progressLine')}", flush=True)
        time.sleep(2.0)
    return False


def publish_episodes_bilibili(
    episodes: List[Dict[str, Any]],
    cdp_ws_url: Optional[str] = None,
    screenshot_dir: Optional[str] = None,
    auto_submit: bool = True,
) -> None:
    """
    Batch upload one or more Vlog episodes to Bilibili Creator Studio over CDP.
    """
    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except ImportError as exc:
        raise RuntimeError("Install playwright (`pip install playwright`) to use Bilibili publisher.") from exc

    ws_url = resolve_chrome_cdp_ws_url(cdp_ws_url)
    print(f"[Bilibili] Connecting to local Chrome over CDP: {ws_url}", flush=True)

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(ws_url, timeout=600000)
        ctx = browser.contexts[0]
        page = next((pg for pg in ctx.pages if "bilibili.com" in pg.url), None) or ctx.new_page()

        for idx, ep in enumerate(episodes, start=1):
            label = ep.get("id", f"Episode_{idx}")
            video_path = os.path.abspath(ep["video"])
            cover_path = os.path.abspath(ep["cover"]) if ep.get("cover") else None
            title = str(ep["title"])[:80]
            tags = ep.get("tags", [])
            desc = str(ep.get("desc", ""))

            print(f"\n========== [Bilibili] ({idx}/{len(episodes)}) {title} ==========", flush=True)
            page.bring_to_front()
            cdp = page.context.new_cdp_session(page)

            page.goto(
                "https://member.bilibili.com/platform/upload/video/frame",
                wait_until="domcontentloaded",
                timeout=60000,
            )
            time.sleep(3.5)
            page.wait_for_selector('input[type="file"]', state="attached", timeout=30000)
            time.sleep(1.5)
            _cdp_set_file_input(
                cdp, "document.querySelector('input[type=\"file\"][accept*=\"mp4\"], input[type=\"file\"]')", video_path
            )

            title_input = page.locator("input[placeholder*='标题'], input.input-val").first
            title_input.wait_for(state="visible", timeout=60000)
            time.sleep(2.0)

            title_input.click()
            page.keyboard.press("Control+A")
            page.keyboard.press("Backspace")
            time.sleep(0.2)
            title_input.fill(title)

            if cover_path:
                _upload_custom_cover(page, cdp, cover_path)

            # Select Original ("自制")
            page.evaluate("""() => {
                const items = Array.from(document.querySelectorAll('span, div, label')).filter(
                    e => e.children.length === 0 && e.innerText && e.innerText.trim() === '自制'
                );
                if (items.length > 0) items[0].click();
            }""")
            time.sleep(0.4)

            # Fill Tags
            tag_input = page.locator("input[placeholder*='按回车键Enter创建标签'], input[placeholder*='标签']").first
            if tag_input.is_visible():
                body_txt = page.evaluate("() => document.body ? document.body.innerText : ''")
                for t in tags:
                    if t not in body_txt:
                        tag_input.click()
                        tag_input.fill(t)
                        time.sleep(0.25)
                        page.keyboard.press("Enter")
                        time.sleep(0.35)

            # Fill Description & Chapters
            desc_box = page.locator("div[contenteditable='true'], textarea[placeholder*='简介'], .ql-editor").first
            if desc_box.is_visible() and desc:
                desc_box.click()
                page.keyboard.press("Control+A")
                page.keyboard.press("Backspace")
                time.sleep(0.2)
                page.keyboard.insert_text(desc)
                time.sleep(0.5)

            _wait_for_upload_complete(page)

            if screenshot_dir:
                os.makedirs(screenshot_dir, exist_ok=True)
                page.screenshot(path=os.path.join(screenshot_dir, f"bilibili_{label}_ready.png"))

            if auto_submit:
                for attempt in range(3):
                    page.evaluate("""() => {
                        const btns = Array.from(document.querySelectorAll('span, button, div')).filter(
                            e => e.children.length === 0 && e.innerText && e.innerText.trim() === '立即投稿'
                        );
                        if (btns.length > 0) {
                            btns[0].scrollIntoView({ behavior: 'instant', block: 'center' });
                            btns[0].click();
                        }
                    }""")
                    time.sleep(4.5)
                    res_txt = page.evaluate("() => document.body ? document.body.innerText : ''")
                    if any(k in res_txt for k in ("投递成功", "稿件管理", "再投一个")):
                        print(f"[Bilibili] Submitted successfully: {title}", flush=True)
                        break

                if screenshot_dir:
                    page.screenshot(path=os.path.join(screenshot_dir, f"bilibili_{label}_submitted.png"))
