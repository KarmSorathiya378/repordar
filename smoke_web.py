"""Browser smoke check for the built app. Requires Playwright and Chromium."""
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright, expect

import server
from engine import RepoRadarEngine


def check(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 920}, reduced_motion="reduce")
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url, wait_until="domcontentloaded")
    expect(page.locator("article.repo")).to_have_count(12)
    expect(page.locator(".catalog-head .count")).to_have_count(0)
    expect(page.get_by_role("contentinfo").get_by_role("button", name="Index activity", exact=True)).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.evaluate("""async () => {
        const visible = [...document.images].filter(el => el.getBoundingClientRect().top < innerHeight)
        await Promise.race([Promise.allSettled(visible.map(img => img.decode())),
                            new Promise(resolve => setTimeout(resolve, 3500))])
    }""")
    page.screenshot(path=f"screenshots/home-{width}.png")
    print("Viewport", width, "layout", page.evaluate("""() => Object.fromEntries(
        ['.hero', '.radar', 'h1', '.searchbox', '.topics', '.repo', '.repo-foot'].map(sel => {
            const { x, y, width, height } = document.querySelector(sel).getBoundingClientRect()
            return [sel, [x, y, width, height].map(Math.round)]
        }))"""))
    page.get_by_role("button", name="More", exact=True).click()
    page.get_by_role("dialog").get_by_text("Accessibility", exact=False).click()
    expect(page.locator('section[aria-label="Accessibility"] article.repo').first).to_be_visible()
    page.get_by_role("button", name="All topics").click()
    expect(page.locator("article.repo")).to_have_count(12)
    page.get_by_role("button", name="Filters", exact=True).click()
    page.get_by_role("combobox", name="Language", exact=True).select_option("Python")
    page.get_by_role("button", name="Apply filters").click()
    expect(page.locator("article.repo .language").first).to_have_text("Python")
    page.get_by_role("button", name="Reset filters").click()
    box = page.get_by_role("textbox", name="Search repositories")
    box.fill("zzqjwmxvkf")
    box.press("Enter")
    expect(page.get_by_role("heading", name="No matching projects")).to_be_visible()
    expect(page.locator(".catalog-head .count")).to_have_count(0)
    expect(page.get_by_role("link", name="Report a missing project")).to_have_attribute(
        "href", "https://github.com/KarmSorathiya378/repordar/issues/new?template=search-feedback.yml")
    box.fill("godot")
    box.press("Enter")
    save = page.get_by_role("button", name="Save godotengine/godot", exact=True)
    save.click()
    page.get_by_role("button", name="Inspect godotengine/godot", exact=True).click()
    expect(page.get_by_role("dialog")).to_contain_text("godotengine/godot")
    page.keyboard.press("Escape")
    page.get_by_role("navigation").get_by_text("Saved", exact=False).click()
    expect(page.locator("article.repo")).to_have_count(1)
    page.reload(wait_until="domcontentloaded")
    expect(page.get_by_role("button", name="Unsave godotengine/godot")).to_be_visible()
    with page.expect_download() as download:
        page.get_by_role("button", name="Export displayed projects as Markdown").click()
    assert "godotengine/godot" in download.value.path().read_text()
    page.keyboard.press("Control+k")
    expect(page.get_by_role("dialog")).to_contain_text("Quick search")
    page.keyboard.press("Escape")
    page.get_by_role("navigation").get_by_text("Discover").click()
    page.get_by_role("button", name="Next", exact=True).click()
    expect(page).to_have_url(url + "?page=2")
    page.go_back()
    expect(page).to_have_url(url)
    page.get_by_role("button", name="Use light theme").click()
    expect(page.get_by_role("button", name="Use dark theme")).to_be_visible()
    assert not errors, errors
    page.close()


def main():
    assert Path("web/dist/index.html").is_file(), "Build the frontend first"
    server._engine = RepoRadarEngine(semantic=False)
    server._engine._skip_llm = True
    with server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler) as http:
        Thread(target=http.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch()
                for width in (1440, 390):
                    check(browser, f"http://127.0.0.1:{http.server_port}/", width)
                browser.close()
        finally:
            http.shutdown()


if __name__ == "__main__":
    main()
