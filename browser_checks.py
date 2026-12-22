"""Run with Playwright Python and Chromium, using a dedicated test instance."""

import os, secrets
from playwright.sync_api import sync_playwright, expect

base = os.getenv("BASE_URL", "http://127.0.0.1:3018")
expect.set_options(timeout=30000)
with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
    a = b.new_page()
    errors = []
    a.on("pageerror", lambda err: errors.append(str(err)))
    a.set_default_timeout(30000)

    def button(name):
        return a.get_by_role("button", name=name, exact=True)

    def send(text):
        a.locator("#msg").fill(text)
        button("Send").click()

    for w, h in [(1440, 900), (390, 844), (320, 690)]:
        a.set_viewport_size(dict(width=w, height=h))
        for path in ["/", "/examples", "/connect", "/status", "/demo"]:
            a.goto(base + path)
            expect(a.locator("h1:visible")).to_have_count(1)
            if path == "/status":
                expect(a.locator("#time")).not_to_be_empty()
            if path == "/demo":
                expect(a.locator("#budget")).not_to_be_empty()
            assert a.evaluate("document.documentElement.scrollWidth") <= w, (path, w)
        print("routes passed", w, flush=True)
    a.set_viewport_size(dict(width=1400, height=920))
    a.goto(base + "/demo?open=login")
    button("Create account").click()
    email = secrets.token_hex(9) + "@example.com"
    pwtest = secrets.token_hex(14)

    def creds(pwd):
        a.locator("[name=email]").fill(email)
        a.locator("[name=password]").fill(pwd)

    creds(pwtest)
    button("Create account").click()
    expect(a.locator("#login")).to_have_text("Account")
    assert not a.evaluate(
        "localStorage.getItem('token') || document.cookie.includes('genie_session=')"
    )
    button("Account").click()
    a.locator("[name=budget]").fill("750")
    button("Save preferences").click()
    expect(a.locator("#budget")).to_have_text("₹750")
    button("Account").click()
    button("Sign out").click()
    expect(a.locator("#budget")).to_have_text("₹500")
    a.locator("#login").click()
    creds("notcorrect")
    a.locator("form#fields .primary").click()
    expect(a.locator("#hint")).to_contain_text("Invalid")
    creds(pwtest)
    a.locator("form#fields .primary").click()
    expect(a.locator("#budget")).to_have_text("₹750")
    print("session and account passed", flush=True)
    send("something nice")
    expect(a.locator(".bubble").last).to_contain_text("?")
    send("spicy paneer")
    expect(button("Yes")).to_be_visible()
    button("No").click()
    expect(a.locator(".bubble").last).to_contain_text("stopped")
    button("Review cart").click()
    button("Yes").click()
    expect(a.locator("#status")).to_contain_text("PLACED")
    send("Cancel my order")
    expect(a.locator("#status")).to_contain_text("CANCELLED")
    a.set_viewport_size(dict(width=390, height=844))
    a.goto(base + "/examples")
    a.locator(".sample a").first.click()
    expect(a.locator("#msg")).to_have_value("Something spicy under ₹300 in 30 minutes")
    button("Send").click()
    button("Yes").click()
    expect(a.locator("#status")).to_contain_text("PLACED")
    expect(a.locator("#feed")).to_contain_text("ACCEPTED")
    assert not errors, errors
    print("PASS browser flows and live tracking")
    b.close()
