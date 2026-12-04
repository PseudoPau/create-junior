// One settings surface for both workspaces. Closing the panel keeps its draft.
export function createSettingsPanel({ api, getProject, onImportProject, onAIChange = () => {} }) {
  const trigger = document.getElementById('settings-button');
  const panel = document.createElement('section');
  panel.className = 'settings-popover';
  panel.hidden = true;
  panel.setAttribute('role', 'dialog');
  panel.setAttribute('aria-label', '工作室设置');
  panel.innerHTML = `<div class="settings-popover-head"><strong>工作室设置</strong><button type="button" data-close aria-label="关闭设置">×</button></div>
    <div class="settings-popover-content"><div class="settings-popover-tabs" role="tablist" aria-label="设置分类">
      <button type="button" role="tab" data-tab="ai" aria-selected="true">AI 连接</button><button type="button" role="tab" data-tab="data" aria-selected="false">数据</button><button type="button" role="tab" data-tab="commercial" aria-selected="false">商业化</button></div>
      <div data-pane="ai" class="settings-pane"><div class="settings-status">当前状态 <strong data-status>正在读取…</strong></div>
        <label>提供方<select data-provider><option value="openai">OpenAI（Responses）</option><option value="openai_compatible">OpenAI 兼容接口</option><option value="session">会话协作</option><option value="prototype">本地原型</option><option value="none">关闭 AI</option></select></label>
        <label>服务地址 · Base URL<input data-base placeholder="https://api.openai.com/v1"></label>
        <label>模型名称<input data-model placeholder="支持图片的模型"></label>
        <label>API 密钥<input data-key type="password" autocomplete="new-password" placeholder="留空不修改"></label>
        <p class="settings-hint" data-draft hidden>有未保存的修改，关闭后会暂时保留。</p>
        <div class="settings-panel-actions"><button type="button" data-test>测试已保存配置</button><button type="button" data-save class="settings-primary">保存配置</button></div></div>
      <div data-pane="data" class="settings-pane" hidden><p class="settings-hint">导入模型会打开为新项目；导入仓库会追加条目。</p><div class="settings-data-actions"><button type="button" data-export-project>导出当前项目</button><button type="button" data-import-project>导入模型 JSON</button><button type="button" data-export-warehouse>导出仓库</button><button type="button" data-import-warehouse>导入仓库</button></div><input data-project-file type="file" accept=".json,application/json" hidden><input data-warehouse-file type="file" accept=".json,application/json" hidden></div>
      <div data-pane="commercial" class="settings-pane" hidden><p class="settings-hint">按版本出包、材料与五金报价、加工店撮合和工作室席位均为待验证方向；当前版本不计费。</p></div>
      <p class="settings-message" role="status" aria-live="polite" hidden></p></div>`;
  document.body.append(panel);
  trigger.setAttribute('aria-haspopup', 'dialog');
  trigger.setAttribute('aria-expanded', 'false');
  const find = selector => panel.querySelector(selector);
  const payload = (method, body) => ({ method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  let initialized = false, dirty = false, busy = false;
  function message(value, error = false) { const node = find('.settings-message'); node.hidden = !value; node.textContent = value || ''; node.classList.toggle('error', error); }
  function setDirty(value) { dirty = value; find('[data-draft]').hidden = !value; }
  function updateAI(ai) {
    find('[data-status]').textContent = ai.label || '尚未读取';
    if(ai.public_demo){
      find('[data-tab="commercial"]').hidden=true;
      for(const control of panel.querySelectorAll('[data-provider],[data-base],[data-model],[data-key]'))control.closest('label').hidden=true;
      find('[data-test]').hidden=true;find('[data-save]').hidden=true;
      find('[data-status]').textContent='公开案例使用预置结果；模型与仓库保存在当前浏览器。下载源码后可在本地配置自己的 AI。';
    }
    if (!dirty) {
      find('[data-provider]').value = ai.provider || ai.mode || 'openai_compatible';
      find('[data-base]').value = ai.base_url || '';
      find('[data-model]').value = ai.model || '';
      find('[data-key]').value = '';
      find('[data-key]').placeholder = ai.configured?.API_KEY ? '已保存，留空不修改' : '输入密钥';
    }
    onAIChange(ai);
  }
  async function run(fn) { if (busy) return; busy = true; message(''); try { await fn(); } catch (error) { message(error.message || '操作未完成，请重试。', true); } finally { busy = false; } }
  function close() { panel.hidden = true; trigger.setAttribute('aria-expanded', 'false'); }
  async function open() {
    panel.hidden = false; trigger.setAttribute('aria-expanded', 'true');
    if (!initialized) await run(async () => { updateAI(await api('/ai/status')); initialized = true; });
  }
  function saveJSON(name, value) { const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], { type: 'application/json' })); const link = document.createElement('a'); link.href = url; link.download = name; link.click(); setTimeout(() => URL.revokeObjectURL(url), 5000); }
  for (const control of panel.querySelectorAll('[data-provider],[data-base],[data-model],[data-key]')) control.addEventListener('input', () => setDirty(true));
  panel.addEventListener('click', event => {
    const tab = event.target.closest('[data-tab]');
    if (tab) { for (const button of panel.querySelectorAll('[data-tab]')) button.setAttribute('aria-selected', String(button === tab)); for (const pane of panel.querySelectorAll('[data-pane]')) pane.hidden = pane.dataset.pane !== tab.dataset.tab; message(''); }
  });
  find('[data-close]').addEventListener('click', () => { close(); trigger.focus(); });
  document.addEventListener('pointerdown', event => { if (!panel.hidden && !panel.contains(event.target) && !trigger.contains(event.target)) close(); });
  document.addEventListener('keydown', event => { if (event.key === 'Escape' && !panel.hidden) { event.stopImmediatePropagation(); close(); trigger.focus(); } }, true);
  window.addEventListener('beforeunload', event => { if (dirty) { event.preventDefault(); event.returnValue = ''; } });
  find('[data-save]').addEventListener('click', () => run(async () => {
    const result = await api('/ai/config', payload('PUT', { provider: find('[data-provider]').value, base_url: find('[data-base]').value, model: find('[data-model]').value, api_key: find('[data-key]').value }));
    setDirty(false); updateAI(result); message('配置已保存。');
  }));
  find('[data-test]').addEventListener('click', () => run(async () => { const result = await api('/ai/test', { method: 'POST' }); updateAI(await api('/ai/status')); message(result.message, !result.ok); }));
  find('[data-export-project]').addEventListener('click', () => run(async () => { const project = getProject(); if (!project) throw new Error('先打开一个项目。'); const data = await api('/projects/' + encodeURIComponent(project.id)); saveJSON('junior-' + data.id.slice(0, 8) + '-v' + data.revision + '.json', data); }));
  find('[data-export-warehouse]').addEventListener('click', () => run(async () => { const data = await api('/warehouse'); saveJSON('junior-warehouse.json', data.items || []); }));
  find('[data-import-project]').addEventListener('click', () => find('[data-project-file]').click());
  find('[data-import-warehouse]').addEventListener('click', () => find('[data-warehouse-file]').click());
  find('[data-project-file]').addEventListener('change', event => run(async () => { const file = event.target.files[0]; if (!file) return; if (file.size > 2 * 1024 * 1024) throw new Error('模型文件最多 2 MB。'); const imported = await api('/projects/import', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: await file.text() }); await onImportProject(imported); event.target.value = ''; close(); }));
  find('[data-warehouse-file]').addEventListener('change', event => run(async () => { const file = event.target.files[0]; if (!file) return; let data; try { data = JSON.parse(await file.text()); } catch { throw new Error('仓库文件不是有效 JSON。'); } const items = Array.isArray(data) ? data : data.items; if (!Array.isArray(items)) throw new Error('仓库文件需要是数组或 { items: [] }。'); let count = 0; try { for (const item of items) { await api('/warehouse', payload('POST', item)); count++; } } catch (error) { throw new Error('已导入 ' + count + ' 条；后续导入失败：' + error.message); } event.target.value = ''; message('已导入 ' + count + ' 条仓库记录。'); }));
  return { open, close, toggle: () => panel.hidden ? open() : close() };
}
