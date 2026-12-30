"""Requires Playwright for Python and a system Chromium."""
import json
import shutil
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from playwright.sync_api import sync_playwright

fixture = {"animations": {
    "idle": {"bones": {"base": {"scale": 1}}},
    "turn": {"animation_length": 1, "bones": {
        "arm<img>": {"rotation": {"0": "private", "2": {"post": [7,8,9]}}},
        "leg": {"position": [1,2,3]}
    }}
}}
server = ThreadingHTTPServer(("127.0.0.1", 0), SimpleHTTPRequestHandler)
Thread(target=server.serve_forever, daemon=True).start()
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=shutil.which("chromium"))
    for width in (320,390,1440):
        ctx = browser.new_context(viewport={"width":width,"height":850},
                                  permissions=["clipboard-read","clipboard-write"])
        page = ctx.new_page()
        page.set_default_timeout(3500)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        ctx.set_offline(True)
        page.on("request", lambda r: errors.append(r.url))
        for i in (1,2,3):
            page.select_option("#sample",index=i)
            assert page.is_visible("#work")
        with page.expect_file_chooser() as chooser:
            page.click("#open")
        chooser.value.set_files({"name":"sensitive.json","mimeType":"application/json",
                                 "buffer":json.dumps(fixture).encode()})
        page.wait_for_selector("#animation option[value='1']",state="attached")
        page.select_option("#animation","1")
        assert page.locator(".row").count()==2
        page.fill("#filter","ARM")
        assert page.locator(".row").count()==1 and not page.locator("img").count()
        page.click(".lane .bad")
        assert "[7,8,9]" in page.inner_text("#detail")
        page.locator(".times button").first.press("Enter")
        assert "未解析" in page.inner_text("#detail")
        assert "超出声明时长" in page.inner_text("#issues")
        assert page.evaluate("document.documentElement.scrollWidth")<=width
        page.click("#copy")
        page.get_by_text("已复制").wait_for()
        with page.expect_download() as download:
            page.click("#save")
        report = download.value.path().read_text()
        assert report == page.evaluate("navigator.clipboard.readText()")
        assert "turn" in report and all(x not in report for x in ("sensitive","private","7,8,9"))
        page.set_input_files("#file",{"name":"bad.json","mimeType":"application/json","buffer":b"{}"})
        page.get_by_text("缺少非空 animations 对象。").wait_for()
        assert not page.is_visible("#work") and not errors, errors
        print(width, "offline passed")
        ctx.close()
    browser.close()
server.shutdown()
