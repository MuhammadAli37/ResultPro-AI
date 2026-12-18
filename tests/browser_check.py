from playwright.sync_api import sync_playwright
from pathlib import Path
import os
base=os.environ.get("RESULTPRO_URL","http://127.0.0.1:8769/")
out=Path(__file__).resolve().parents[1]/"screenshots"
out.mkdir(exist_ok=True)
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=["--no-sandbox"])
    page=browser.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(base);page.get_by_role("heading",name="Welcome back").wait_for();page.screenshot(path=str(out/"01-login.png"))
    page.get_by_role("button",name="Admin",exact=True).click()
    page.get_by_role("button",name="Sign in →").click()
    page.get_by_role("heading",name="Academic dashboard").wait_for();page.screenshot(path=str(out/"02-admin-dashboard.png"))
    for nav, heading in [("Students","Students"),("Teachers","Teachers"),("Classes","Classes"),("Subjects","Subjects"),("Examinations","Examinations"),("Mark entry","Mark entry"),("Results","Examination results"),("Performance insights","Performance insights"),("Settings","Account settings")]:
        page.locator(f'[data-nav="{nav}"]').click();page.get_by_role("heading",name=heading,exact=True).first.wait_for()
        page.wait_for_timeout(150)
    page.locator('[data-nav="Classes"]').click();page.get_by_role("button",name="＋ Add class").click();page.get_by_label("Class name").fill("UI Demo Class");page.get_by_role("button",name="Save class").click();page.get_by_text("UI Demo Class",exact=True).wait_for()
    page.locator('[data-nav="Examinations"]').click();page.locator('[data-mark="4"]').click();page.locator('#marks-form input').first.wait_for();page.locator('#marks-form input').first.fill("77");page.get_by_role("button",name="Save marks").click();page.get_by_text("4 marks saved.",exact=True).wait_for();page.screenshot(path=str(out/"03-mark-entry.png"))
    page.locator('[data-nav="Results"]').click();page.locator('#exam-select').select_option("3");page.get_by_role("link",name="↓ Export Excel").wait_for()
    with page.expect_download() as d:page.get_by_role("link",name="↓ Export Excel").click()
    assert d.value.suggested_filename.endswith(".xlsx")
    page.get_by_role("button",name="Details",exact=True).first.wait_for();page.screenshot(path=str(out/"04-exam-results.png"))
    page.locator('[data-nav="Performance insights"]').click();page.get_by_role("heading",name="Support recommendations").wait_for();page.screenshot(path=str(out/"05-insights.png"))
    page.locator("[data-logout]").click();page.get_by_role("button",name="Teacher",exact=True).click();page.get_by_role("button",name="Sign in →").click();page.get_by_role("heading",name="Academic dashboard").wait_for();assert page.locator('[data-nav="Students"]').count()==0
    page.locator('[data-nav="Mark entry"]').click();page.locator('#marks-form input').first.wait_for();assert page.locator('#marks-form input').count()==8
    page.locator("[data-logout]").click();page.get_by_role("button",name="Student",exact=True).click();page.get_by_role("button",name="Sign in →").click();page.get_by_role("heading",name="My academic dashboard").wait_for();page.screenshot(path=str(out/"06-student-dashboard.png"))
    page.locator('[data-nav="Results"]').click();page.get_by_role("link",name="↓ Report card").wait_for()
    with page.expect_download() as d:page.get_by_role("link",name="↓ Report card").click()
    assert d.value.suggested_filename.endswith(".pdf")
    page.set_viewport_size({"width":390,"height":844});page.screenshot(path=str(out/"07-mobile-results.png"),full_page=True)
    assert not errors,errors
    print("PASS: login, 10 admin pages, class creation, mark editing, Excel export, teacher scope, student results, PDF export, mobile view; no uncaught JS errors.")
    browser.close()
