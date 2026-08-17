from __future__ import annotations

from playwright.sync_api import sync_playwright


def main() -> None:
    jicoo_requests: list[str] = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.on(
            "request",
            lambda request: jicoo_requests.append(request.url)
            if "jicoo.com" in request.url
            else None,
        )
        page.goto("http://127.0.0.1:8000", wait_until="networkidle")
        assert page.locator("h1").inner_text() == "Meeting Setup Agent"
        assert "株式会社サンプル" in page.locator("#title").inner_text()
        assert "Jicoo承認後に生成されます。" in page.locator("#reply").inner_text()
        assert jicoo_requests == []
        browser.close()


if __name__ == "__main__":
    main()
