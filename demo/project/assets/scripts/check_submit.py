import os

from playwright.sync_api import expect


def test_case(page):
    applicant = os.environ['WEBUI_ACCOUNT']
    submit_expense(page, os.environ['DEMO_APP_URL'], applicant, str(CASE['amount']), CASE['reason'])
    if not CASE['valid']:
        expect(page.locator('#form-error')).to_have_text(CASE['expected_error'])
        expect(page.locator('.expense-row')).to_have_count(0)
        page.screenshot(path='result.png')
        return
    row = page.locator('.expense-row').filter(has_text=applicant)
    expect(row).to_have_count(1)
    expect(row).to_contain_text('待审批')
    badge = row.locator('.badge-director')
    if CASE['needs_director']:
        expect(badge).to_have_count(1)
    else:
        expect(badge).to_have_count(0)
    page.screenshot(path='result.png')
