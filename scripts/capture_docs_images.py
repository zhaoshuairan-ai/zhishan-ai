"""重新生成 README / 演示文档使用的最新版页面截图。

用法：
    python scripts/capture_docs_images.py --base-url http://127.0.0.1:8000

默认使用演示账号 demo / demo123456；后台沿用同一账号（演示账号具备管理员角色）。
输出直接覆盖 docs/images/ 下同名 JPEG。
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "images"
DESKTOP = {"width": 1440, "height": 900}
MOBILE = {"width": 390, "height": 844}


def solve_captcha(alt: str) -> str:
    numbers = [int(item) for item in re.findall(r"\d+", alt or "")]
    if len(numbers) < 2:
        raise RuntimeError(f"无法解析验证码：{alt!r}")
    a, b = numbers[0], numbers[1]
    return str(a - b if "-" in alt or "−" in alt else a + b)


def wait_page(page: Page, ms: int = 1800) -> None:
    page.wait_for_timeout(ms)
    try:
        page.evaluate("() => document.fonts.ready.then(() => true)")
    except Exception:
        pass
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(180)


def shot(page: Page, name: str) -> None:
    wait_page(page)
    OUT.mkdir(parents=True, exist_ok=True)
    page.screenshot(
        path=str(OUT / name),
        type="jpeg",
        quality=88,
        animations="disabled",
        caret="hide",
    )
    print(f"生成 docs/images/{name}  {page.viewport_size['width']}x{page.viewport_size['height']}")


def fill_captcha(page: Page, image_selector: str = ".captcha-image img") -> None:
    image = page.locator(image_selector)
    image.wait_for(state="visible", timeout=10000)
    page.get_by_placeholder("计算结果").fill(solve_captcha(image.get_attribute("alt") or ""))


def login_user(page: Page) -> None:
    page.goto(f"{BASE}/login", wait_until="domcontentloaded")
    page.wait_for_timeout(500)
    page.get_by_role("button", name=re.compile("填入演示账号")).click()
    page.wait_for_timeout(250)
    fill_captcha(page)
    page.locator(".submit-btn").click()
    page.wait_for_url(lambda url: "/login" not in url, timeout=20000)
    page.wait_for_timeout(1500)


def login_admin(page: Page) -> None:
    page.goto(f"{BASE}/admin/login", wait_until="domcontentloaded")
    page.wait_for_timeout(500)
    page.get_by_placeholder("请输入管理员用户名").fill("demo")
    page.get_by_placeholder("请输入密码").fill("demo123456")
    fill_captcha(page)
    page.locator(".login-btn").click()
    page.wait_for_url(re.compile(r"/admin/dashboard"), timeout=20000)
    page.wait_for_timeout(1500)


def login_supply(page: Page, portal: str, username: str) -> None:
    response = page.request.post(
        f"{BASE}/api/supply/auth/login",
        data={"portal": portal, "username": username, "password": "demo123456"},
    )
    payload = response.json()
    if response.status != 200 or not payload.get("data", {}).get("token"):
        raise RuntimeError(f"企业版登录失败：{portal} {payload}")
    data = payload["data"]
    page.evaluate(
        """([token, user]) => {
          localStorage.setItem('fsai_supply_token', token);
          localStorage.setItem('fsai_supply_user', JSON.stringify(user));
          localStorage.removeItem('fsai_supply_role');
          localStorage.removeItem('fsai_supply_current_store');
        }""",
        [data["token"], data["user"]],
    )
    # 只改 localStorage 不会刷新已初始化的 Pinia 身份，必须整页重载。
    page.reload(wait_until="domcontentloaded")
    page.wait_for_timeout(1200)


def open_page(page: Page, path: str, wait: int = 1800) -> None:
    page.goto(f"{BASE}{path}", wait_until="domcontentloaded")
    page.wait_for_timeout(wait)


def capture_login(browser) -> None:
    desktop = browser.new_context(viewport=DESKTOP, locale="zh-CN", service_workers="block")
    page = desktop.new_page()
    open_page(page, "/login", 1200)
    shot(page, "login-desktop.jpg")
    desktop.close()

    mobile = browser.new_context(
        viewport=MOBILE, locale="zh-CN", is_mobile=True, has_touch=True, service_workers="block"
    )
    page = mobile.new_page()
    open_page(page, "/login", 1200)
    shot(page, "login-mobile.jpg")
    mobile.close()


def capture_user(browser) -> None:
    desktop = browser.new_context(viewport=DESKTOP, locale="zh-CN", service_workers="block")
    page = desktop.new_page()
    login_user(page)

    open_page(page, "/", 1900)
    shot(page, "dashboard-desktop.jpg")

    open_page(page, "/history", 1500)
    shot(page, "history-desktop.jpg")

    record_id = page.evaluate(
        """
        async () => {
          const token = localStorage.getItem('fsai_token') || '';
          const resp = await fetch('/api/records?per_page=20', {
            headers: token ? { Authorization: `Bearer ${token}` } : {},
          });
          const data = await resp.json();
          return data?.data?.items?.find((item) => item.status === 'analyzed')?.id ?? null;
        }
        """
    )
    if record_id:
        open_page(page, f"/result/{record_id}", 1900)
        shot(page, "result-desktop.jpg")
        shutil.copyfile(OUT / "result-desktop.jpg", OUT / "ai-mode-result.jpg")
        open_page(page, f"/report/{record_id}", 1900)
        shot(page, "report-desktop.jpg")
    else:
        print("[警告] 没有找到已分析记录，跳过结果页与报告页")

    open_page(page, "/knowledge", 2300)
    shot(page, "knowledge-desktop.jpg")

    open_page(page, "/pantry?tab=ai", 3200)
    shot(page, "assistant-desktop.jpg")

    open_page(page, "/settings", 1600)
    shot(page, "settings.jpg")
    service_shot = False
    service_row = page.locator(".settings-row", has_text="服务状态").first
    if service_row.count():
        service_row.click()
        page.wait_for_timeout(700)
        if page.locator(".el-dialog").last.is_visible():
            shot(page, "settings-service.jpg")
            service_shot = True
            page.keyboard.press("Escape")
            page.wait_for_timeout(300)
    if not service_shot:
        shutil.copyfile(OUT / "settings.jpg", OUT / "settings-service.jpg")

    # 企业版三端独立账号：每端重新签发 Token，不再写本地角色缓存。
    family_state = desktop.storage_state()

    open_page(page, "/supply/login", 1400)
    shot(page, "supply-login-store.jpg")
    page.get_by_role("button", name=re.compile("供货商")).first.click()
    page.wait_for_timeout(500)
    shot(page, "supply-login-supplier.jpg")
    page.get_by_role("button", name=re.compile("退出")).first.click()
    page.wait_for_timeout(350)
    page.get_by_role("button", name="退出登录").click()
    page.wait_for_timeout(1200)
    page.get_by_role("button", name=re.compile("指挥台")).first.click()
    page.wait_for_timeout(500)
    shot(page, "supply-login-admin.jpg")

    login_supply(page, "admin", "demo")
    open_page(page, "/supply?view=overview", 2800)
    shot(page, "supply-overview-desktop.jpg")
    open_page(page, "/supply?view=command-invites", 2600)
    shot(page, "supply-admin-invites-desktop.jpg")
    open_page(page, "/supply?view=command-network", 2400)
    shot(page, "supply-admin-network-desktop.jpg")
    open_page(page, "/supply?view=audit", 2600)
    shot(page, "supply-audit-desktop.jpg")

    login_supply(page, "supplier", "supplier_demo")
    open_page(page, "/supply?view=supplier", 2800)
    shot(page, "supply-supplier-desktop.jpg")
    open_page(page, "/supply?view=supplier-orders", 2600)
    shot(page, "supply-supplier-orders-desktop.jpg")
    open_page(page, "/supply?view=supplier-fulfillment", 2600)
    shot(page, "supply-supplier-fulfillment-desktop.jpg")
    open_page(page, "/supply?view=supplier-logistics", 2400)
    shot(page, "supply-supplier-logistics-desktop.jpg")
    open_page(page, "/supply?view=supplier-bind", 2400)
    shot(page, "supply-binding-desktop.jpg")
    open_page(page, "/supply?view=trace", 2800)
    shot(page, "supply-trace-desktop.jpg")

    login_supply(page, "store", "store_demo")
    open_page(page, "/supply?view=overview", 2600)
    shot(page, "supply-store-desktop.jpg")
    open_page(page, "/supply?view=receipt", 2400)
    shot(page, "supply-receipt-desktop.jpg")
    open_page(page, "/supply?view=trace", 2800)
    shot(page, "supply-store-trace-desktop.jpg")

    desktop.close()

    mobile = browser.new_context(
        viewport=MOBILE,
        locale="zh-CN",
        is_mobile=True,
        has_touch=True,
        storage_state=family_state,
        service_workers="block",
    )
    page = mobile.new_page()
    open_page(page, "/", 1900)
    shot(page, "dashboard-mobile.jpg")
    open_page(page, "/analyze", 1500)
    shot(page, "analyze-mobile.jpg")
    if record_id:
        open_page(page, f"/result/{record_id}", 1900)
        shot(page, "result-mobile.jpg")
    open_page(page, "/pantry?tab=ai", 3200)
    shot(page, "assistant-mobile.jpg")
    mobile.close()


def capture_admin(browser) -> None:
    context = browser.new_context(viewport=DESKTOP, locale="zh-CN", service_workers="block")
    page = context.new_page()
    login_admin(page)
    page.wait_for_selector(".admin-shell", timeout=15000)
    open_page(page, "/admin/dashboard", 2000)
    shot(page, "admin-dashboard-desktop.jpg")

    page.set_viewport_size(MOBILE)
    open_page(page, "/admin/dashboard", 1800)
    shot(page, "admin-dashboard-mobile.jpg")
    context.close()


def main() -> int:
    global BASE
    parser = argparse.ArgumentParser(description="生成最新版 README 页面截图")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    BASE = args.base_url.rstrip("/")
    OUT.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        capture_login(browser)
        capture_user(browser)
        capture_admin(browser)
        browser.close()

    print(f"\n截图已更新：{OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
