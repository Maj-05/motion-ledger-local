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
            if i == 2:
                assert "负时间 1 · 超时 1 · 非有限 1 · 非数字字段 1" in page.inner_text("#counts")
                assert page.locator("#bars div").count()==10
                assert page.locator(".lane button:visible").count()==4
                assert page.evaluate("document.documentElement.scrollWidth")<=width
        with page.expect_file_chooser() as chooser:
            page.click("#open")
        chooser.value.set_files({"name":"sensitive.json","mimeType":"application/json",
                                 "buffer":json.dumps(fixture).encode()})
        page.wait_for_selector("#animation option[value='1']",state="attached")
        page.select_option("#animation","1")
        assert page.locator(".row").count()==2
        page.fill("#filter","ARM")
        page.select_option("#track","position")
        assert page.locator(".row").count()==0
        page.select_option("#track","rotation")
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
        candidate = {"animations":{"turn":{"animation_length":2,"bones":{
            "arm<img>":{"rotation":{"1":12345},"position":[1,2,3]},
            "leg":{"position":{"0":1}}
        }}}}
        with page.expect_file_chooser() as chooser:
            page.click("#next")
        chooser.value.set_files({"name":"alternate.json","mimeType":"application/json",
                                 "buffer":json.dumps(candidate).encode()})
        page.wait_for_selector("#comparison")
        diff = page.text_content("#diff")
        for part in ("差值 +1 s","静态 → 关键帧","新增时间 1 s","移除时间 0, 2 s","移除 动画"):
            assert part in diff
        assert all(x not in diff for x in ("12345","private","alternate.json","sensitive.json","7,8,9"))
        assert page.evaluate("document.documentElement.scrollWidth")<=width
        page.click("#baseView")
        assert page.locator("#animation option").count()==2
        page.click("#nextView")
        assert page.locator("#animation option").count()==1
        for slot,buf,reason in [("#file",b"{}","缺少非空 animations"),
                                ("#candidate",b"x"*1048577,"超过 1 MiB"),
                                ("#candidate",b'{"animations":{"a":{}}}',"缺少非空 bones")]:
            page.set_input_files(slot,{"name":"bad.json","mimeType":"application/json","buffer":buf})
            page.locator("#status").filter(has_text=reason).wait_for()
            assert page.text_content("#diff")==diff
        with page.expect_download() as download:
            page.click("#downloadDiff")
        assert download.value.path().read_text()==diff
        page.click("#reset")
        assert not page.is_visible("#work") and not page.is_visible("#comparison")
        assert not page.text_content("#diff") and not errors, errors
        print(width, "offline passed")
        ctx.close()
    browser.close()
server.shutdown()
