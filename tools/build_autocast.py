"""Create an independent unpacked AutoCast 1.7.45 adapter from a user-provided copy."""
import argparse
import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXTRA = HERE / 'autocast'


def between(text, start, end, replacement):
    pos = text.index(start)
    return text[:pos] + replacement + text[text.index(end, pos):]


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('Unexpected AutoCast source near ' + old[:45])
    return text.replace(old, new)


def build(src, dest):
    if dest.resolve().is_relative_to(src.resolve()):
        raise ValueError('Build outside the source directory')
    manifest = json.loads((src / 'manifest.json').read_text(encoding='utf8'))
    if manifest['version'] != '1.7.45' or manifest['manifest_version'] != 3:
        raise ValueError('Expected AutoCast 1.7.45')
    for field in ('update_url', 'key'):
        manifest.pop(field, None)
    manifest['name'] = 'Job Gap · AutoCast 联动版'
    manifest['content_scripts'].append(dict(matches=['http://127.0.0.1/*'],
        include_globs=['http://127.0.0.1:8767/career/apply'], js=['jg-bridge.js']))

    def read(name):
        return (src / name).read_text(encoding='utf8')

    html = once(read('sidepanel/index.html'), '<section class="panel active" id="tab-task">', """
          <section class="panel active" id="tab-task">
            <div class="card">
              <div class="card-title">Job Gap · 本机投递助手</div>
              <p>读取会替换筛选和话术。扫描后交给 Agent 复核，只处理在 Agent 勾选的岗位。</p>
              <div class="btn-row"><button class="btn" id="jgPlan">读取方案</button>
              <button class="btn" id="jgReview">交给 Agent</button></div>
            </div>""")
    html = once(html, '>批量投递</button>', '>核对并投递</button>')
    html = between(html, '目标模式会持续刷新', '">任务控制', '请在投递助手复核岗位后再确认沟通。')
    html = once(html, '全选通过项', '请在投递助手勾选')
    for name in ('scheduledDeliveryEnabled', 'autoSendImageResume'):
        html = once(html, f'id="{name}"', f'id="{name}" disabled')
    panel = read('sidepanel/app.js')
    # Remove the upstream debug message handler from the local derivative.
    panel = between(panel, "    if (data.source !== 'bht-agent')", "  $('btnPreview').addEventListener", "  });\n")
    panel = once(panel, 'const res = await api(MSG.RUN_PREVIEW,', 'jgBatch = ""; state.jgPreview = false;\n      const res = await api(MSG.RUN_PREVIEW,')
    panel = once(panel, '} else if (res.summary) {', '} else if (res.summary) {\n        state.jgPreview = !!jgSignature;')
    panel = once(panel, "toast('预览完成', 'success');", "state.jgPreview = !!jgSignature; toast('预览完成', 'success');")
    panel = between(panel, "  $('btnStart').addEventListener('click'", "    $('btnStart').disabled = true;", """
  $('btnStart').addEventListener('click', async event => {
    if (!event.isTrusted || state.isBoss === false || state.jgBusy) return;
    state.jgBusy = true;
    let selectedJobIds;
    try { selectedJobIds = await jgAuthorize(); }
    catch (err) { toast(err.message, 'error', 5000); return; }
    finally { state.jgBusy = false; }
    if (!selectedJobIds?.length) return;
    const targetMode = false, targetCount = 0, targetNoNewRetryLimit = 0;
    state.selected = new Set(selectedJobIds);
""")
    panel = once(panel, 'const res = await api(MSG.CONFIRM_AND_START, {',
                 'const res = await api(MSG.CONFIRM_AND_START, { jgScan,')
    panel += '\n' + (EXTRA / 'panel.js').read_text(encoding='utf8')
    worker = read('background/service-worker.js')
    worker = "import {project, exactSelection, snapshot} from '../shared/jg-selection.js';\n" + worker
    worker = once(worker, 'const targetMode = payload?.targetMode === true;', """
        const reviewed = project(task, collectDoneJobIds(task.items, task.queue, task.testedJobIds));
        if (payload?.targetMode || payload?.jgScan !== snapshot(task, all, reviewed))
          return {ok:false, error:'请重新扫描并复核岗位'};
        try { exactSelection(reviewed, payload.selectedJobIds); }
        catch (error) { return {ok:false, error:error.message}; }
        const targetMode = false;""")
    worker = between(worker, '        if (!selectedIds.length) {\n          // 自动勾选',
                     '        if (!selectedIds.length && !targetMode)', '')
    storage = once(read('shared/storage.js'),
                   'normalized.scheduledDeliveryEnabled = normalized.scheduledDeliveryEnabled === true;',
                   'normalized.scheduledDeliveryEnabled = false; normalized.autoSendImageResume = false; normalized.neverRepeatJob = true;')
    dest.mkdir(parents=True, exist_ok=False)
    for folder in ('assets', 'background', 'content', 'popup', 'shared', 'sidepanel', '_locales'):
        shutil.copytree(src / folder, dest / folder)
    for name, value in {'manifest.json': json.dumps(manifest, ensure_ascii=False, indent=2),
                        'sidepanel/index.html': html, 'sidepanel/app.js': panel,
                        'shared/storage.js': storage, 'background/service-worker.js': worker}.items():
        (dest / name).write_text(value, encoding='utf8', newline='\n')
    with (dest / 'sidepanel/styles.css').open('a', encoding='utf8') as f:
        f.write('\n#btnTestOne,.target-mode-controls,#previewList input[data-job],#selectAllPass{display:none!important}\n')
    shutil.copyfile(EXTRA / 'bridge.js', dest / 'jg-bridge.js')
    shutil.copyfile(EXTRA / 'selection.js', dest / 'shared/jg-selection.js')
    shutil.copyfile(HERE / 'AutoCast-LICENSE', dest / 'LICENSE')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    build(args.source, args.output)
