(() => {
  const $ = id => document.getElementById(id);
  const cases = {
    folding: {url: 'https://junior-workbench.vercel.app/editor?sample=ps2026-folding', image: './media/folding-open.webp', label: 'PS 2026 / HINGE & PIN–SLOT', alt: '实际工作台中的 PS 2026 折叠椅，含折叠与滑动控制', instructions: '拖动折叠进度，观察座面、后架与滑销联动；可改尺寸、编辑限位并保存姿态。'},
    studio: {url: 'https://junior-workbench.vercel.app/editor?sample=studio-chair', image: './media/studio-editor.webp', label: 'STUDIO CHAIR / EDITABLE SAMPLE', alt: '已部署的 Junior 编辑器，显示 Studio Chair 的 17 个真实部件与连接', instructions: '旋转模型，选中部件，再用“移动”工具拖动坐标轴，预览位置变化。'},
    examples: {url: 'https://junior-workbench.vercel.app/?new=1', image: './media/sample-entry.webp', label: 'OPEN A SAMPLE / START HERE', alt: 'Junior AI 工作台的示例选择入口，尚未载入模型', instructions: '选择打开示例后，可依次体验入门：Cafe Chair、进阶：Studio Chair、高级：复刻宜家 IKEA PS 2026。'}
  };
  let selectedCase = 'examples';
  const statusLabel = () => ({folding:'高级：复刻宜家 IKEA PS 2026',studio:'进阶：Studio Chair',examples:'选择打开示例 · AI 工作台'})[selectedCase];
  let frame = null;
  function selectCase(key) {
    if (!cases[key]) return;
    selectedCase = key;
    const item = cases[key];
    document.querySelectorAll('[data-workbench-case]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.workbenchCase === key)));
    $('workbench-open').href = item.url;
    $('workbench-poster-image').src = item.image;
    $('workbench-poster-image').alt = item.alt;
    $('workbench-case-label').textContent = item.label;
    $('workbench-instructions').textContent = item.instructions;
    if (frame) { frame.src = item.url; $('workbench-status').textContent = statusLabel(); }
  }
  function startWorkbench() {
    if (!frame) {
      frame = document.createElement('iframe');
      frame.className = 'workbench-frame';
      frame.title = 'Junior 真实公开工作台：模型选择、拖动与编辑';
      frame.allow = 'fullscreen; clipboard-write';
      frame.setAttribute('allowfullscreen', '');
      frame.src = cases[selectedCase].url;
      $('workbench-stage').append(frame);
      $('workbench-poster').hidden = true;
      $('workbench-controls').hidden = false;
    }
    $('workbench-status').textContent = statusLabel();
  }
  $('workbench-start').addEventListener('click', startWorkbench);
  $('workbench-close').addEventListener('click', () => {
    frame?.remove(); frame = null;
    $('workbench-poster').hidden = false;
    $('workbench-controls').hidden = true;
  });
  $('workbench-fullscreen').addEventListener('click', async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else if ($('playground').requestFullscreen) await $('playground').requestFullscreen();
      else window.open(cases[selectedCase].url, '_blank', 'noopener');
    } catch { $('workbench-status').textContent = '无法全屏时，可使用“独立打开工作台”。'; }
  });
  document.addEventListener('fullscreenchange', () => { $('workbench-fullscreen').textContent = document.fullscreenElement ? '退出全屏' : '全屏体验'; });
  document.querySelectorAll('[data-workbench-case]').forEach(button => button.addEventListener('click', () => selectCase(button.dataset.workbenchCase)));

  const modes = [
    {title: '先看一个完整方案', text: '从 CAFE CHAIR 的预置案例开始，观察模型，再决定是否采用。这里展示的是固定案例，不是对新参考的在线识别。', image: 'cafe-reference', caption: '公开版操作记录 · 复原案例待采用。点击截图查看原尺寸。'},
    {title: '比较一批适己建议', text: '示例调整按批次呈现，可以只选其中一项；保留原样也有效。截图中的尺寸建议是案例预置结果。', image: 'cafe-fit', caption: '公开版操作记录 · 选择本次希望预览的示例调整。点击截图查看原尺寸。'},
    {title: '先预览，再决定是否采用', text: '先观察候选带来的变化。预览不会直接写入当前设计，采用后才形成新的版本。', image: 'cafe-fit-preview', caption: '公开版操作记录 · 同一案例的采用前预览。点击截图查看原尺寸。'},
    {title: '直接编辑具体对象', text: '进入编辑器后，选中具体部件，查看尺寸、使用移动工具或输入数值。真实操作可在上方工作台中体验。', image: 'cafe-transform', caption: '公开版操作记录 · 选中座板，显示移动工具与属性。点击截图查看原尺寸。'}
  ];
  document.querySelectorAll('[data-mode]').forEach(button => button.addEventListener('click', () => {
    const mode = modes[Number(button.dataset.mode)];
    document.querySelectorAll('[data-mode]').forEach(item => item.setAttribute('aria-pressed', String(item === button)));
    $('modeTitle').textContent = mode.title;
    $('modeText').textContent = mode.text;
    $('process-image').src = './media/' + mode.image + '.webp';
    $('process-image').alt = mode.caption;
    $('process-image-link').href = $('process-image').getAttribute('src');
    $('process-caption').textContent = mode.caption;
    $('process-launch').dataset.launchWorkbench = Number(button.dataset.mode) === 3 ? 'studio' : 'examples';
  }));
  document.querySelectorAll('[data-launch-workbench]').forEach(link => link.addEventListener('click', () => {
    selectCase(link.dataset.launchWorkbench);
    startWorkbench();
  }));
})();
