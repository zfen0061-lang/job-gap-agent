"""Offline local checks. Use a temporary browser, synthetic scan and a stubbed delivery boundary."""
import logging
import os
import shutil
import sys
import tempfile
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server
from web_app import create_app


def check_page(page, origin):
    page.goto(origin + '/career/apply')
    expect(page.locator('#greeting')).to_be_enabled()
    page.fill('#titles', 'Agent、后端')
    page.fill('#cities', '深圳')
    page.locator('#preferences summary').click()
    page.fill('#exclude', '驻场')
    with page.expect_download() as download:
        page.locator('#download').click()
    if os.environ.get('JG_TEST_OUTPUT'):
        download.value.save_as(Path(os.environ['JG_TEST_OUTPUT'])/'plan.json')
    page.locator('#sample').click()
    expect(page.locator('article')).to_have_count(3)
    page.locator('#reset').click()
    page.locator('#manual summary').click()
    page.fill('[name=title]', '测试岗')
    page.fill('[name=company]', '模拟公司')
    page.fill('[name=jd]', '要求使用 Python 编写测试脚本')
    page.locator('#paste button').click()
    page.get_by_text('加入待投递', exact=True).click()
    expect(page.get_by_text('已加入待投递', exact=True)).to_be_visible()
    page.goto(origin + '/companies')
    expect(page.locator('#company-summary')).to_contain_text('YC 线索')
    page.locator('#company-listed').check()
    page.fill('#company-query','002594')
    expect(page.locator('#company-results article')).to_contain_text('比亚迪')
    if os.environ.get('JG_TEST_OUTPUT'):
        page.fill('#company-query','')
        page.set_viewport_size({'width':1360,'height':1000})
        page.evaluate('document.activeElement.blur();scrollTo(0,0)')
        page.screenshot(path=Path(os.environ['JG_TEST_OUTPUT'])/'companies.png')
    page.fill('#company-query','')
    page.locator('#company-listed').uncheck()
    page.select_option('#company-size_band','small')
    expect(page.locator('#company-results article').first).to_contain_text('YC 岗位')
    page.locator('#company-issuers').click()
    page.select_option('#company-board','star')
    expect(page.locator('#company-results article').first).to_contain_text('科创板')
    expect(page.locator('#company-results article a').first).to_have_attribute('target','_blank')
    if os.environ.get('JG_TEST_OUTPUT'):
        page.evaluate('document.activeElement.blur();scrollTo(0,0)')
        page.screenshot(path=Path(os.environ['JG_TEST_OUTPUT'])/'issuers.png')
    page.request.post(origin+'/api/career/demo/start', headers={'X-Profile-Request':'1','X-Career-Demo':'1'})
    page.goto(origin + '/career/apply?demo=1')
    page.locator('#pick').click()
    expect(page.locator('article input:checked').first).to_be_visible()
    for width in (1360,390,320):
        page.set_viewport_size({'width':width,'height':1000})
        page.evaluate('scrollTo(0,0)')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
        if os.environ.get('JG_TEST_OUTPUT'):
            page.screenshot(path=Path(os.environ['JG_TEST_OUTPUT'])/f'apply{width}.png',full_page=True)


def fixture(source, dest):
    shutil.copytree(source,dest)
    file = dest/'sidepanel/app.js'
    text = file.read_text(encoding='utf8')
    prefix = 'async function api(type, payload) {'
    assert text.count(prefix) == 1
    file.write_text(text.replace(prefix, prefix + """
    if (type === MSG.CONFIRM_AND_START) { window.testStart = payload; return {ok:true}; }
    """) + """
    window.injectFixture = () => {
      state.isBoss = true;
      state.config.runner = {};
      state.config.task = {id:"fake",status:"awaiting_confirm",items:[],queue:[],testedJobIds:[],
        results:["pass","reject","pass"].map((decision,i)=>({decision,job:{
          jobId:"fake_"+i,title:"Agent 开发"+i,location:"深圳",company:"虚构公司"+i,
          hrName:"private",jd:"使用 Python 开发智能体。"}}))};
      state.jgPreview = true;
      $("btnStart").disabled = false;
    };
    window.getState = () => [jgSignature, jgBatch, !!state.config];
    """,encoding='utf8')


def extension_check(ctx, page, origin, errors):
    page.set_viewport_size({'width':1200,'height':850})
    page.goto(origin+'/career/apply')
    page.fill('#titles','Agent')
    worker = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event('serviceworker')
    panel = ctx.new_page()
    panel.on('pageerror',lambda err: errors.append(str(err)))
    panel.goto('chrome-extension://' + worker.url.split('/')[2] + '/sidepanel/index.html')
    def wait(check):
        for _ in range(60):
            if panel.evaluate(check):
                return
            panel.wait_for_timeout(100)
        raise AssertionError(check)
    wait('window.getState && getState()[2]')
    def click(button):
        panel.evaluate("document.querySelectorAll('dialog[open]').forEach(el=>el.close())")
        box = panel.locator('#'+button)
        # Remove only onboarding overlays from the throwaway test profile.
        panel.evaluate("""id=>{let b=document.getElementById(id);b.style.cssText='display:block!important;position:fixed;top:5px;left:5px;z-index:2147483647';document.body.append(b)}""", button)
        box.click(timeout=3000)
        box.evaluate("el=>el.style.display='none'")
    try:
        click('jgPlan')
        wait('getState()[0]')
        panel.evaluate('injectFixture()')
        click('jgReview')
        expect(page.locator('article')).to_have_count(3, timeout=6000)
        assert page.locator('article input:disabled').count()==1
        assert 'private' not in page.inner_text('body')
        page.locator('article input:enabled').first.check()
        click('btnStart')
        expect(panel.locator('dialog[open]')).to_contain_text('虚构公司0', timeout=4000)
        panel.locator('dialog[open] button').first.click(timeout=2000)
        assert not panel.evaluate('window.testStart')
        click('btnStart')
        panel.locator('dialog[open] button').last.click(timeout=3000)
        wait('window.testStart')
        assert panel.evaluate('testStart.selectedJobIds')==['fake_0']
        assert not panel.evaluate('testStart.targetMode')
    except Exception:
        print(panel.inner_text('body')[-180:],panel.evaluate('getState().map(Boolean)'),errors)
        raise


def main():
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        root = Path(tmp)
        app = create_app({'TESTING':True,'MASTER_RESUME_DB':root/'resume.db'})
        ext = len(sys.argv)>1
        server=make_server('127.0.0.1',8767 if ext else 0,app,threaded=True)
        thread=Thread(target=server.serve_forever,daemon=True)
        thread.start()
        errors=[]
        try:
            args=[]
            if ext:
                path=root/'extension'
                fixture(sys.argv[1],path)
                args=[f'--disable-extensions-except={path}',f'--load-extension={path}',
                      '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']
            ctx=pw.chromium.launch_persistent_context(root/'browser',channel='chromium' if ext else 'chrome',args=args)
            page=ctx.new_page()
            page.set_default_timeout(5000)
            page.on('pageerror', lambda err: errors.append(str(err)))
            origin=f'http://127.0.0.1:{server.server_port}'
            check_page(page,origin)
            if ext:
                extension_check(ctx,page,origin,errors)
            ctx.close()
            assert not errors,errors
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
    print('Apply checks passed.')


if __name__=='__main__':
    main()
