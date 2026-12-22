"""Optional real-browser smoke test. Run python -m tests.browser_workspace with local Chrome."""
import logging
import os
import tempfile
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

from tests.test_bc_career_routes import JD, RESUME
from web_app import create_app


def exercise(page, origin):
    page.goto(origin)
    page.locator('#workspace-next').click()
    page.locator('#bc-files').set_input_files({
        'name': 'practice.txt', 'mimeType': 'text/plain', 'buffer': RESUME.encode()
    })
    page.locator('#bc-upload-form button').click()
    expect(page.locator('.opportunity-draft')).to_be_visible()
    page.goto(origin)
    expect(page.locator('#workspace-next')).to_have_text('继续审核')
    page.locator('#workspace-next').click()
    page.get_by_text('保存并找岗位', exact=True).click()
    expect(page.locator('#bc-results')).to_be_visible()
    page.locator('.job-tabs a[href="#job-target-title"]').click()
    page.fill('#bc-job-title', 'Synthetic JD')
    page.fill('#bc-jd', JD)
    page.locator('#bc-target-form button').click()
    expect(page.locator('#bc-recommendations h3')).to_have_text('Synthetic JD')
    page.locator('.job-tabs a[href="#job-search"]').click()
    expect(page.locator('#bc-results')).to_be_visible()
    expect(page.locator('#bc-recommendations h3')).to_have_count(0)
    page.goto(origin)
    expect(page.locator('.recent-job')).to_contain_text('Synthetic JD')

    page.goto(origin + '/career')
    page.locator('[data-launch-demo]').click()
    rows = page.locator('#bc-recommendations .jobs-list button')
    expect(rows).to_have_count(2)
    rows.last.click()
    page.locator('#bc-recommendations [data-favorite]').click()
    expect(page.locator('#bc-saved-jobs .jobs-list button')).to_have_count(1)
    page.locator('.job-tabs a[href="#bc-favorites"]').click()
    page.get_by_text('用当前档案核对收藏的 JD',exact=True).click()
    expect(page.locator('#bc-saved-jobs .evidence-pair')).to_be_visible()
    page.locator('.job-tabs a[href="#job-search"]').click()
    page.get_by_text('加入投递记录', exact=True).first.click()
    expect(page.get_by_text('查看投递进度 →', exact=True)).to_be_visible()
    page.locator('#bc-recommendations .workspace-primary').click()
    page.locator('#tailor-generate').click()
    page.locator('#tailor-accept-all').click()
    page.locator('#tailor-save').click()
    expect(page.locator('#tailor-download')).to_be_enabled()
    page.select_option('#tailor-mode', 'standard')
    for ext, signature in [('docx', b'PK'), ('pdf', b'%PDF')]:
        page.select_option('#tailor-format', ext)
        with page.expect_download() as download:
            page.locator('#tailor-download').click()
        assert download.value.path().read_bytes().startswith(signature)
    page.goto(origin + '/career/activity?demo=1')
    expect(page.locator('#activity-records a[href*="resumes"]')).to_have_count(1)
    page.goto(origin + '/?demo=1')
    expect(page.locator('#workspace-jobs')).not_to_contain_text('Synthetic JD')
    expect(page.locator('.recent-job')).to_have_count(2)
    for width in (320, 390, 768):
        page.set_viewport_size({'width': width, 'height': 820})
        page.goto(origin + '/career?demo=1&sample=1')
        expect(rows).to_have_count(2)
        rows.first.click()
        expect(page.locator('#bc-recommendations .job-detail')).to_be_visible()
        assert page.evaluate('document.body.scrollWidth <= innerWidth')
        if width <= 730:
            page.locator('#bc-recommendations .back-list').click()
            expect(rows.first).to_be_visible()


def main():
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    with tempfile.TemporaryDirectory() as directory, sync_playwright() as playwright:
        app = create_app({'TESTING': True, 'MASTER_RESUME_DB': Path(directory) / 'profile.sqlite3',
                          'CAREER_SOURCE_FACTORY': lambda: None, 'CAREER_DISCOVER': lambda *_: ([], [])})
        server = make_server('127.0.0.1', 0, app, threaded=True)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            browser = playwright.chromium.launch(channel=os.getenv('BROWSER_CHANNEL', 'chrome'))
            page = browser.new_page(viewport={'width': 1360, 'height': 890})
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            exercise(page, f'http://127.0.0.1:{server.server_port}')
            assert not errors, errors
            browser.close()
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
    print('Workspace smoke test passed.')


if __name__ == '__main__':
    main()
