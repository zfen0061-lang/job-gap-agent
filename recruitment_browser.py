import os
import re
from threading import BoundedSemaphore
from urllib.parse import urlsplit

from company_registry import recruitment_source


DETAIL_PATH = re.compile(r'/(?:campus|index|intern|ponycampus|experienced|\d{1,18})(?:/m)?/position/\d{12,25}/detail/?')
ASSET_HOSTS = {
    'lf-package-cn.feishucdn.com', 'lf3-cdn-tos.bytescm.com', 'lf-cdn-tos.bytescm.com',
    'verify.snssdk.com', 'starling.zijieapi.com',
}
SLOTS = BoundedSemaphore(2)


def is_dynamic_posting(url: str) -> bool:
    parsed = urlsplit(url)
    return bool(parsed.hostname and parsed.hostname.endswith('.jobs.feishu.cn')
                and DETAIL_PATH.fullmatch(parsed.path) and recruitment_source(url))


def _allow_request(request, target) -> bool:
    parsed = urlsplit(request.url)
    if (parsed.scheme != 'https' or parsed.netloc != parsed.hostname
            or request.method not in ('GET', 'HEAD')):
        return False
    if request.is_navigation_request():
        return parsed.netloc == target.netloc and parsed.path == target.path
    return parsed.netloc == target.netloc or (
        parsed.netloc in ASSET_HOSTS and request.resource_type in ('script', 'xhr', 'fetch')
    )


def _launch(browser_type, error_cls):
    browser_path = os.environ.get('JOB_GAP_CHROMIUM') or None
    try:
        return browser_type.launch(executable_path=browser_path, headless=True)
    except error_cls:
        if browser_path:
            raise
        return browser_type.launch(channel='chrome', headless=True)


def read_rendered_posting(url: str) -> tuple[str, str, str]:
    if not is_dynamic_posting(url):
        return '', '', '该链接不属于已核验的公开招聘详情。'
    try:
        from playwright.sync_api import Error, TimeoutError, sync_playwright
    except ImportError:
        return '', '', '该公开职位需要浏览器加载正文。请安装项目的可选浏览器依赖。'

    if not SLOTS.acquire(timeout=1):
        return '', '', '浏览器读取任务较多，请稍后重试或打开招聘链接。'
    try:
        with sync_playwright() as driver:
            try:
                browser = _launch(driver.chromium, Error)
            except Error:
                return '', '', 'Chromium 未能启动。请安装可选浏览器运行环境或打开原始招聘链接。'
            try:
                context = browser.new_context(accept_downloads=False, service_workers='block')
                target = urlsplit(url)
                context.route(
                    '**/*', lambda route: route.continue_() if _allow_request(route.request, target) else route.abort(),
                )
                page = context.new_page()
                response = page.goto(url, wait_until='domcontentloaded', timeout=12000)
                if response is None or response.status >= 400:
                    return '', '', '招聘页面访问受限或不可用，请通过原始链接查看。'
                detail = page.locator('.jobDetail:visible')
                detail.locator('.block-title:visible').first.wait_for(timeout=8000)
                titles = detail.locator('.job-title:visible')
                if detail.count() != 1 or titles.count() != 1:
                    return '', '', '公开页面未显示可单独确认的岗位正文。'
                return titles.inner_text(timeout=2000).strip(), detail.inner_text(timeout=2000).strip(), ''
            finally:
                browser.close()
    except TimeoutError:
        return '', '', '浏览器加载超时，或页面需要额外验证才能显示公开岗位正文。'
    except Error:
        return '', '', '浏览器未能读取公开招聘页面，请通过原始链接查看。'
    finally:
        SLOTS.release()
