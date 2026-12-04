import { WorkshopViewport } from './viewport.js?v=20261129-ui20';
import { aiModeHref, readWorkspaceState, rememberEditorWorkspace } from './workspace-state.js?v=1';
import { createSettingsPanel } from './settings-panel.js?v=1';
import { workbenchFetch, publicDemo } from './workbench-client.js';
import { mechanismPose } from './kinematics.js';

const API = '/api/workbench';
const $ = id => document.getElementById(id);
const el = (tag, attrs = {}, ...children) => {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === 'class') node.className = value;
    else if (key.startsWith('on')) node.addEventListener(key.slice(2).toLowerCase(), value);
    else if (key in node) node[key] = value;
    else node.setAttribute(key, value);
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
};
const clamp = value => Math.round(Number(value) * 10) / 10;
const fmt = value => Number.isFinite(Number(value)) ? String(clamp(value)) : '—';

let project = null;
let selectedId = null;
let selectedIds = new Set();
let selectedKind = null;
let viewport = null;
let checkData = null;
let tool = 'select';
let dirty = false;
let proposal = null;
let conflict = null;
let previewParts = null;
let previewJoints = null;
let previewMaterials = null;
let leftTab = 'objects';
let warehouseItems = [];
let warehouseCategory = 'sheet';
let warehouseAdding = false;
let reviewData = null;
let packageData = null;
let inspectionData = null;
let docsData = null;
let productionData = null;
let currentExport = false;
let cutData = null;
let undoStack = [];
let redoStack = [];
let jointViewMode = 'whole';
let responsiveObserver = null;
let partPreviewTicket = 0;
let motionProgress = 0, motionMode = false, motionTimer = null;

function applyMotion(value) {
  if (!project?.mechanism || !viewport) return;
  motionProgress = Math.max(0, Math.min(1, Number(value)));
  const pose = mechanismPose(project, motionProgress);
  viewport.load(pose.parts, { hardware: [], joints: [], materials: project.materials });
  viewport.setTool('select');
  const range = $('motion-progress'); if (range) range.value = String(motionProgress);
  const status = $('motion-readout');
  if (status) status.textContent = `${Math.round(motionProgress*100)}% · 座面 ${fmt(pose.angle)}° · 滑移 ${fmt(pose.travel)} mm`;
  window.__editorMotion = pose;
}

function renderMotion() {
  let panel = $('motion-controls');
  if (!project.mechanism) { panel?.remove(); syncViewportOcclusion(); return; }
  if (!panel) {
    panel = el('section', { id: 'motion-controls', class: 'motion-controls', 'aria-label': '折叠与滑动控制' });
    document.querySelector('.canvas').append(panel);
    panel.append(
      el('div', { class: 'motion-heading' }, el('b', {}, '折叠 / 滑动'), el('output', { id: 'motion-readout', 'aria-live': 'off' })),
      el('input', { id: 'motion-progress', type: 'range', min: 0, max: 1, step: 0.005, value: motionProgress, 'aria-label': '折叠进度', oninput: e => { stopMotion(); applyMotion(e.target.value); } }),
      el('div', { class: 'motion-actions' },
        el('button', { type: 'button', onclick: () => { stopMotion(); applyMotion(0); } }, '展开'),
        el('button', { type: 'button', onclick: () => { stopMotion(); applyMotion(1); } }, '收合'),
        el('button', { type: 'button', id: 'motion-play', onclick: playMotion }, '播放'),
        el('button', { type: 'button', onclick: () => { motionMode=true; proposal=null; checkData=null; docsData=null; cutData=null; renderRight(); } }, '编辑机构'),
        el('button', { type: 'button', id: 'motion-save', onclick: saveMotion }, '保存姿态')),
      el('small', {}, '公开资料近似重建 · 未验证碰撞、锁止与制造公差'));
  }
  // Geometry edits and version changes always receive the same mechanism projection.
  if (!proposal) applyMotion(motionProgress);
  syncViewportOcclusion();
}

function stopMotion(){
  if(motionTimer) cancelAnimationFrame(motionTimer);
  motionTimer=null; if($('motion-play')) $('motion-play').textContent='播放';
}
function playMotion(){
  if(motionTimer){stopMotion();return;}
  const start=performance.now(), initial=motionProgress, target=initial<0.5?1:0;
  $('motion-play').textContent='暂停';
  const frame=now=>{const t=Math.min(1,(now-start)/3500);applyMotion(initial+(target-initial)*t);if(t<1)motionTimer=requestAnimationFrame(frame);else stopMotion();};
  motionTimer=requestAnimationFrame(frame);
}
async function saveMotion(){
  stopMotion(); const button=$('motion-save'); button.disabled=true;
  try {
    const mechanism={...project.mechanism,progress:motionProgress};
    project=await api('/projects/'+project.id,payload('PUT',{expected_revision:project.revision,patch:{mechanism}}));
    render();
  } catch(error){showRightError(error.message);} finally {button.disabled=false;}
}
function renderMechanism(){
  $('right-body').classList.add('mechanism-inspector');
  $('right-title').textContent='机构'; $('right-sub').textContent='两转轴 + 槽内滑销 · v'+project.revision;
  const m=project.mechanism;
  const angle=el('input',{type:'number',value:Math.round(m.closed_angle_deg*10000)/10000,min:-160,max:-10,step:'any','aria-label':'收合角度'});
  const low=el('input',{type:'number',value:m.slot_limits_mm[0],min:1,max:2000,step:1,'aria-label':'导槽下限'});
  const high=el('input',{type:'number',value:m.slot_limits_mm[1],min:1,max:2000,step:1,'aria-label':'导槽上限'});
  const error=el('p',{class:'error',role:'status'});
  const save=el('button',{type:'submit',class:'primary'},'保存机构参数');
  const form=el('form',{class:'section',onsubmit:async event=>{
    event.preventDefault(); stopMotion(); save.disabled=true; error.textContent='';
    try {
      const mechanism={...m,closed_angle_deg:Number(angle.value),slot_limits_mm:[Number(low.value),Number(high.value)],progress:motionProgress};
      project=await api('/projects/'+project.id,payload('PUT',{expected_revision:project.revision,patch:{mechanism}}));
      render();
    }catch(exc){error.textContent=exc.message;}finally{save.disabled=false;}
  }}, el('h3',{},'运动约束'),
  el('label',{},'收合角度 / °',angle), el('label',{},'销距后架轴最小值 / mm',low),el('label',{},'销距后架轴最大值 / mm',high),save,error);
  $('right-body').replaceChildren(
    el('div',{class:'section'},el('h3',{},m.name),el('p',{},'拖动折叠进度：座面是驱动件，后架角度和滑销位置由闭环约束求解。相同定义会随项目保存、导出和恢复。')),
    form,
    el('div',{class:'section'},el('h3',{},'刚体与节点'),
      el('p',{},`固定前架 ${m.ground_ids.length} 件 / 座框 ${m.driver_ids.length} 件 / 后架 ${m.follower_ids.length} 件 / 横销 ${m.pin_ids.length} 件`),
      el('p',{},`座面转轴 Y/Z: ${m.drive_pivot_mm.slice(1).join(' / ')} mm；后架转轴 Y/Z: ${m.follower_pivot_mm.slice(1).join(' / ')} mm；座后销臂 ${m.pin_radius_mm} mm。`)),
    referenceDesignForm(),
    el('div',{class:'section'},el('h3',{},'参考与边界'),el('p',{},m.reference_note),
      el('a',{href:'https://www.ikea.com/us/en/p/ikea-ps-2026-folding-chair-birch-blue-black-red-10617894/',target:'_blank',rel:'noopener'},'查看 IKEA 官方参考')));
  $('right-foot').hidden=true;
}

function referenceDesignForm(){
  const width=el('input',{type:'number',value:project.parts.find(p=>p.id==='seat')?.size_mm[0]||380,min:300,max:480,'aria-label':'机构座宽'});
  const depth=el('input',{type:'number',value:project.parts.find(p=>p.id==='seat')?.size_mm[2]||350,min:300,max:420,'aria-label':'机构座深'});
  const height=el('input',{type:'number',value:project.mechanism.drive_pivot_mm[1]+16,min:380,max:520,'aria-label':'机构座高'});
  const status=el('p',{role:'status',class:'error'});
  return el('form',{class:'section',onsubmit:async event=>{
    event.preventDefault();stopMotion();const button=event.target.querySelector('button');button.disabled=true;
    try{
      const result=await api('/projects/'+project.id+'/motion-design',payload('POST',{expected_revision:project.revision,seat_width_mm:Number(width.value),seat_depth_mm:Number(depth.value),seat_height_mm:Number(height.value)}));
      project=result;motionProgress=project.mechanism.progress;await refreshDerived();render();
    }catch(error){status.textContent=error.message;}finally{button.disabled=false;}
  }},el('h3',{},'修改参考构造'),el('p',{},'按尺寸重新生成此三刚体构造，并保存为新版本。会重建该案例的板件与机构参数。'),
  el('label',{},'座宽 / mm',width),el('label',{},'座深 / mm',depth),el('label',{},'座高 / mm',height),el('button',{type:'submit'},'更新构造并保存'),status);
}

async function api(path, options = {}) {
  const response = await workbenchFetch(API + path, options);
  let data;
  try { data = await response.json(); } catch { throw new Error('无法读取服务结果。'); }
  if (!response.ok) {
    const detail = data?.detail || data;
    const message = typeof detail === 'string' ? detail : detail?.message || detail?.code || '操作未完成';
    const error = new Error(message);
    error.detail = detail; error.status = response.status;
    throw error;
  }
  return data;
}
const payload = (method, body) => ({ method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

function showEmpty(message) {
  $('empty').hidden = false;
  if (message) $('empty-error').textContent = message;
  $('right-title').textContent = '属性';
  $('right-sub').textContent = '未选择';
  $('right-body').replaceChildren(el('p', { class: 'error' }, message || '打开一个项目，或从样例开始。'));
  $('right-foot').hidden = true;
  $('package-button').disabled = true;
}
function hideEmpty() { $('empty').hidden = true; }

function partDims(part) {
  const size = part.size_mm;
  const thickness = size.indexOf(Math.min(...size));
  const length = [0, 1, 2].find(index => index !== thickness);
  const width = [0, 1, 2].find(index => index !== thickness && index !== length);
  return { length, width, thickness, size };
}

function groupFor(partId) {
  return (reviewData?.board_groups || []).find(group => group.part_ids.includes(partId)) || null;
}

function semanticDims(part, group) {
  const axes = group?.dimensions?.axes || { length: 'local_z', width: 'local_x', thickness: 'local_y' };
  const index = { local_x: 0, local_y: 1, local_z: 2 };
  return {
    length: part.size_mm[index[axes.length]],
    width: part.size_mm[index[axes.width]],
    thickness: part.size_mm[index[axes.thickness]],
  };
}

function currentInspection() {
  return inspectionData?.revision === project?.revision ? inspectionData : null;
}

function inspectionPart(partId) {
  return currentInspection()?.parts?.find(part => part.id === partId) || null;
}

function inspectionFeatures(partId) {
  return (currentInspection()?.features || []).filter(feature => feature.part_id === partId);
}

function inspectionJoint(jointId) {
  return currentInspection()?.joints?.find(joint => joint.id === jointId) || null;
}

function jointKindLabel(kind) {
  return ({ screw: '螺钉 / 螺栓', dowel: '木销', half_lap: '半搭接', mortise_tenon: '榫卯', cam_lock: '偏心件 cam lock' })[kind] || kind || '未指定';
}

function viewportHardware() { return packageData?.hardware_instances || []; }

function syncViewportOcclusion() {
  if (!viewport) return;
  viewport.setBottomOcclusion(project?.mechanism ? ($('motion-controls')?.offsetHeight || 150)+28 : 0);
}

async function refreshDerived() {
  const [review, pkg, inspection, exports] = await Promise.allSettled([
    api('/projects/' + encodeURIComponent(project.id) + '/review'),
    api('/projects/' + encodeURIComponent(project.id) + '/package'),
    api('/projects/' + encodeURIComponent(project.id) + '/inspection'),
    api('/projects/' + encodeURIComponent(project.id) + '/exports'),
  ]);
  reviewData = review.status === 'fulfilled' ? review.value : null;
  packageData = pkg.status === 'fulfilled' ? pkg.value : null;
  inspectionData = inspection.status === 'fulfilled' && inspection.value?.revision === project.revision ? inspection.value : null;
  currentExport = exports.status === 'fulfilled' && (exports.value.exports || []).some(item => item.current);
  window.__editorInspection = inspectionData;
}

function initViewport() {
  viewport = new WorkshopViewport($('viewport'), {
    onSelect: (id, event) => {
      motionMode = false;
      if(project?.mechanism){stopMotion();applyMotion(0);}
      if (!id) { viewport?.clearInspection(); selectedId = null; selectedIds = new Set(); selectedKind = null; return render(); }
      pickPart(id, event);
    },
    onTransform: part => previewDragTransform(part),
    onError: message => showRightError(message),
  });
  window.__editorViewport = viewport;
  viewport.load(project.parts, { fit: true, hardware: viewportHardware(), joints: project.joints, materials: project.materials });
  viewport.setHardwareVisible(false);
  viewport.setTool('select');
  responsiveObserver = new ResizeObserver(syncViewportOcclusion);
  responsiveObserver.observe(document.querySelector('.right'));
  syncViewportOcclusion();
}

async function openProject(id) {
  project = await api('/projects/' + encodeURIComponent(id));
  stopMotion(); $('motion-controls')?.remove();
  motionProgress=project.mechanism?.progress||0;motionMode=Boolean(project.mechanism);
  const projects = await api('/projects');
  $('project-picker').replaceChildren(el('option', { value: '' }, '新的设计'), ...projects.map(item => el('option', { value: item.id }, item.name)));
  $('project-picker').value = project.id;
  await refreshDerived();
  const saved = readWorkspaceState(project.id).editor;
  const validParts = new Set(project.parts.map(part => part.id));
  const validJoints = new Set(project.joints.map(joint => joint.id));
  selectedIds = new Set((saved.selectedIds || []).filter(partId => validParts.has(partId)));
  selectedId = saved.selectedKind === 'joint' && validJoints.has(saved.selectedId) ? saved.selectedId : validParts.has(saved.selectedId) ? saved.selectedId : ([...selectedIds][0] || null);
  selectedKind = saved.selectedKind === 'joint' && validJoints.has(selectedId) ? 'joint' : selectedIds.size > 1 ? 'parts' : selectedId ? 'part' : null;
  previewJoints = null; warehouseCategory = 'sheet'; leftTab = saved.leftTab === 'warehouse' ? 'warehouse' : 'objects'; checkData = null; dirty = false; undoStack = []; redoStack = []; jointViewMode = saved.jointViewMode || 'whole'; tool = saved.tool || 'select';
  if (!project.parts.length) {
    showEmpty('这个项目还没有可编辑模型。先回主线形成第一版，或者打开样例。');
    return;
  }
  hideEmpty();
  if (!viewport) initViewport();
  else {
    viewport.setBottomOcclusion(0);
    viewport.load(project.parts, { fit: true, hardware: viewportHardware(), joints: project.joints, materials: project.materials });
    viewport.setHardwareVisible(false);
  }
  if (selectedKind === 'parts') viewport?.highlightParts([...selectedIds]);
  else if (selectedKind === 'part' && selectedId) viewport?.setSelection(selectedId);
  else if (selectedKind === 'joint' && selectedId) {
    const group = jointGroupFor(selectedId);
    if (group) setJointView(group, jointViewMode);
  }
  if (leftTab === 'warehouse') {
    try { warehouseItems = (await api('/warehouse')).items || []; } catch {}
  }
  history.replaceState({}, '', '/editor?project=' + encodeURIComponent(project.id));
  render();
}

async function openSample() {
  const button = $('open-sample');
  button.disabled = true; $('empty-error').textContent = '';
  try {
    const created = await api('/demos/cafe-chair', { method: 'POST' });
    const accepted = await api('/projects/' + created.project.id + '/proposal/accept',
      payload('POST', { expected_revision: created.project.revision, proposal_id: created.proposal.id, accept_connections: false }));
    await openProject(accepted.id);
  } catch (error) {
    $('empty-error').textContent = error.message;
    $('empty-error').hidden = false;
  } finally {
    button.disabled = false;
  }
}

function render() {
  if (!project) return;
  $('project-picker').value = project.id;
  $('save-status').textContent = dirty ? '有未采用修改 · v' + project.revision : (publicDemo ? '已保存在浏览器 · v' : '已保存本机 · v') + project.revision;
  $('left-revision').textContent = project.revision;
  const aiTargets = selectedIds.size ? [...selectedIds] : selectedId ? [selectedId] : [];
  const aiParams = new URLSearchParams({ step: 'R5', project: project.id, source: 'editor' });
  if (aiTargets.length) aiParams.set('target', aiTargets.join(','));
  $('main-link').href = '/#' + aiParams;
  $('main-link').title = aiTargets.length ? '让 AI 调整所选' : '让 AI 调整设计';
  $('main-link').setAttribute('aria-label', $('main-link').title);
  $('mode-ai').href = aiModeHref(project.id);
  $('package-button').disabled = !project.parts.length;
  $('package-button').textContent = currentExport ? '查看加工包' : '生成加工包';
  renderTree();
  renderRight();
  updateTools();
  renderMotion();
  $('undo-button').disabled = !undoStack.length;
  $('redo-button').disabled = !redoStack.length;
  rememberEditorWorkspace(project.id, { leftTab, selectedId, selectedIds: [...selectedIds], selectedKind, tool, jointViewMode });
}

async function showWarehouse() {
  if (!project) return;
  leftTab = 'warehouse'; docsData = null; cutData = null; checkData = null;
  viewport?.clearInspection(); viewport?.setHardwareVisible(false);
  if (selectedKind === 'parts') viewport?.highlightParts([...selectedIds]);
  else if (selectedKind === 'part' && selectedId) viewport?.setSelection(selectedId);
  render();
  try {
    const wh = await api('/warehouse');
    warehouseItems = wh.items || [];
  } catch (error) { showRightError(error.message); }
  if (leftTab === 'warehouse') render();
}

const WAREHOUSE_CATEGORIES = [
  { key: 'sheet', label: '板材', hint: '家里已有的整板', className: 'sheet' },
  { key: 'hardware', label: '五金', hint: '家里已有的连接件', className: 'hardware' },
  { key: 'offcut', label: '余料', hint: '值得保留的可用余料', className: 'offcut' },
];
const MATERIAL_PRESETS = [
  { name: '桦木海洋板', kind: 'sheet', material_kind: 'panel', grain_axis: 'x', color: '#c9b58d', stock_dimensions_mm: [2440, 1220, 18], dims: '2440 × 1220 × 18 mm', spec: '多层板' },
  { name: '白蜡木实木板', kind: 'sheet', material_kind: 'solid_wood', grain_axis: 'x', color: '#c4aa78', stock_dimensions_mm: [2000, 600, 24], dims: '2000 × 600 × 24 mm', spec: '直纹实木' },
  { name: '榉木实木板', kind: 'sheet', material_kind: 'solid_wood', grain_axis: 'x', color: '#b98f67', stock_dimensions_mm: [2000, 600, 24], dims: '2000 × 600 × 24 mm', spec: '细纹实木' },
];
function warehouseIconButton(kind, title, handler) {
  return el('button', { type: 'button', class: 'mini ' + kind, title, 'aria-label': title, onclick: handler }, kind === 'add' ? '+' : '−');
}
function warehouseTrashIcon() {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  for (const [key, value] of Object.entries({ viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': '1.6', 'aria-hidden': 'true' })) svg.setAttribute(key, value);
  const path = document.createElementNS(ns, 'path');
  for (const [key, value] of Object.entries({ d: 'M4 7h16M9 7V4h6v3m3 0-1 13H7L6 7m4 4v6m4-6v6', 'stroke-linecap': 'round', 'stroke-linejoin': 'round' })) path.setAttribute(key, value);
  svg.append(path);
  return svg;
}
function warehouseQty(quantity) { return el('span', { class: 'qty-badge' }, '×' + quantity); }
function warehouseCategoryItems() { return warehouseItems.filter(item => (item.kind || 'sheet') === warehouseCategory); }
function warehouseItemCard(item) {
  const category = WAREHOUSE_CATEGORIES.find(entry => entry.key === (item.kind || 'sheet')) || WAREHOUSE_CATEGORIES[0];
  const detail = [item.dims, item.spec].filter(Boolean).join(' · ') || category.hint;
  const note = String(item.note || '').startsWith('来自本项目') ? '历史入库记录；请按家中实际库存核对数量。' : item.note || '用户手动记录的本地库存。';
  return el('details', { class: 'wh-card' },
    el('summary', {}, el('div', { class: 'wh-visual ' + category.className }),
      el('div', { class: 'wh-copy' }, el('b', {}, item.name), el('small', {}, detail)), warehouseQty(item.quantity)),
    el('div', { class: 'wh-detail' },
      el('p', {}, note),
      ...(item.material_kind ? [el('button', { type: 'button', class: 'apply-material', disabled: !activeEditorIds().length, onclick: () => previewWarehouseMaterial(item) }, activeEditorIds().length ? '应用到选中板件' : '先选择板件')] : []),
      el('div', { class: 'qty-actions' },
        warehouseIconButton('remove', '出库 1 件（到 0 时删除）', () => updateWarehouseQuantity(item.id, -1)),
        warehouseIconButton('add', '入库 1 件', () => updateWarehouseQuantity(item.id, 1)),
        el('button', { type: 'button', class: 'wh-delete', title: '删除这条库存', 'aria-label': '删除库存：' + item.name, onclick: () => {
          if (window.confirm('删除“' + item.name + '”这条库存记录（' + item.quantity + ' 件）？')) deleteWarehouse(item.id);
        } }, warehouseTrashIcon()))));
}
function addWarehouseFromForm() {
  const name = document.querySelector('[data-wh-name]')?.value.trim();
  const detail = document.querySelector('[data-wh-detail]')?.value.trim();
  const quantity = Number(document.querySelector('[data-wh-qty]')?.value || 1);
  const error = document.querySelector('[data-wh-error]');
  if (!name) { error.textContent = '请填写名称。'; document.querySelector('[data-wh-name]')?.focus(); return; }
  if (!Number.isInteger(quantity) || quantity < 1) { error.textContent = '数量请输入大于 0 的整数。'; document.querySelector('[data-wh-qty]')?.focus(); return; }
  addWarehouse({ name, kind: warehouseCategory, dims: warehouseCategory === 'hardware' ? '' : detail, spec: warehouseCategory === 'hardware' ? detail : '', quantity, note: '手动入库' });
}
function renderWarehouse() {
  const tree = $('tree');
  tree.replaceChildren();
  $('left-count').textContent = '仓库 · ' + warehouseItems.length + ' 项';
  tree.append(el('p', { class: 'wh-intro' }, '这里只记录你家里实际还有的材料和五金。项目用料与采购清单不会自动进入仓库。'));
  const counts = Object.fromEntries(WAREHOUSE_CATEGORIES.map(category => [category.key, warehouseItems.filter(item => (item.kind || 'sheet') === category.key).length]));
  tree.append(el('div', { class: 'wh-tabs' }, ...WAREHOUSE_CATEGORIES.map(category => el('button', { type: 'button', class: warehouseCategory === category.key ? 'on' : '', 'aria-pressed': warehouseCategory === category.key, onclick: () => { warehouseCategory = category.key; warehouseAdding = false; render(); } }, category.label + (counts[category.key] ? ' · ' + counts[category.key] : '')))));
  const category = WAREHOUSE_CATEGORIES.find(entry => entry.key === warehouseCategory) || WAREHOUSE_CATEGORIES[0];
  tree.append(el('div', { class: 'wh-heading wh-category-heading' },
    el('div', { class: 'wh-heading-copy' }, el('b', {}, category.label), el('small', {}, category.hint)),
    el('button', { type: 'button', class: 'wh-add-toggle', 'aria-label': category.label + '入库', 'aria-expanded': warehouseAdding, title: category.label + '入库', onclick: () => {
      warehouseAdding = !warehouseAdding; render();
      if (warehouseAdding) document.querySelector('[data-wh-name]')?.focus();
    } }, el('span', { 'aria-hidden': 'true' }, '+'), el('span', {}, '入库'))));
  if (warehouseAdding) tree.append(el('div', { class: 'wh-add' },
    el('input', { placeholder: category.key === 'hardware' ? '名称，如 M6 螺栓' : category.key === 'offcut' ? '名称，如 桦木板余料' : '名称，如 桦木海洋板', 'aria-label': '库存名称', 'data-wh-name': '' }),
    el('input', { placeholder: category.key === 'hardware' ? '规格，如 M6 × 60' : '尺寸，如 320 × 180 mm', 'aria-label': category.key === 'hardware' ? '规格' : '尺寸', 'data-wh-detail': '' }),
    el('input', { type: 'number', min: '1', step: '1', value: '1', placeholder: '数量', 'aria-label': '数量', 'data-wh-qty': '' }),
    el('button', { type: 'button', class: 'primary', onclick: addWarehouseFromForm }, '保存入库'),
    el('p', { class: 'wh-form-error', 'data-wh-error': '', role: 'alert' })));
  const items = warehouseCategoryItems();
  if (items.length) tree.append(el('div', { class: 'wh-list' }, ...items.map(warehouseItemCard)));
  else tree.append(el('div', { class: 'warehouse-empty' }, '这个类别还没有入库记录。'));
  if (warehouseCategory === 'sheet') tree.append(el('div', { class: 'wh-presets' },
    el('div', { class: 'wh-heading' }, el('b', {}, '常用材质'), el('small', {}, '快捷加入；不代表你已有库存')),
    ...MATERIAL_PRESETS.map(item => el('button', { type: 'button', class: 'wh-preset', onclick: () => addWarehouse({ ...item, quantity: 1, note: '由常用材质加入；请按实际库存核对。' }) },
      el('i', { style: 'background:' + item.color }), el('span', {}, el('b', {}, item.name), el('small', {}, item.dims)), el('strong', {}, '+ 加入')))));
}

async function addWarehouse(item) {
  try {
    await api('/warehouse', payload('POST', item));
    const wh = await api('/warehouse');
    warehouseItems = wh.items || [];
    warehouseAdding = false;
    render();
  } catch (error) {
    const formError = document.querySelector('[data-wh-error]');
    if (warehouseAdding && formError) formError.textContent = error.message;
    else showRightError(error.message);
  }
}

async function updateWarehouseQuantity(id, delta) {
  const item = warehouseItems.find(entry => entry.id === id);
  if (!item) return;
  const quantity = Number(item.quantity) + delta;
  try {
    if (quantity <= 0) { await deleteWarehouse(id); return; }
    const wh = await api('/warehouse/' + encodeURIComponent(id), payload('PATCH', { quantity }));
    warehouseItems = wh.items || [];
    render();
  } catch (error) {
    showRightError(error.message);
  }
}

async function deleteWarehouse(id) {
  try {
    const wh = await api('/warehouse/' + encodeURIComponent(id), { method: 'DELETE' });
    warehouseItems = wh.items || [];
    render();
  } catch (error) {
    showRightError(error.message);
  }
}

function previewWarehouseMaterial(item) {
  const ids = activeEditorIds();
  if (!ids.length) { showRightError('先选择要更换材质的板件。'); return; }
  const materialId = 'warehouse_' + String(item.id).replace(/[^a-zA-Z0-9_-]/g, '').slice(0, 48);
  const next = structuredClone(project);
  next.materials[materialId] = {
    name: item.name, kind: item.material_kind, grain_axis: item.grain_axis || 'unknown',
    properties: { color: item.color || '#bda77f' }, stock_dimensions_mm: item.stock_dimensions_mm || null,
    price_per_stock: null, currency: 'CNY', price_note: '来自用户仓库；库存数量未自动扣减。',
  };
  let count = 0;
  for (const part of next.parts) if (ids.includes(part.id)) { part.material_id = materialId; count += 1; }
  previewParts = next.parts; previewMaterials = next.materials;
  proposal = { kind: 'warehouse-material', summary: count + ' 件板件预览为 ' + item.name + '；采用后写入项目，仓库数量保持不变。' };
  conflict = null;
  viewport?.load(previewParts, { fit: false, hardware: [], joints: project.joints, materials: previewMaterials });
  if (ids.length === 1) viewport?.setSelection(ids[0]); else viewport?.highlightParts(ids);
  render();
}

function renderTree() {
  $('objects-tab').classList.toggle('on', leftTab === 'objects');
  $('warehouse-tab').classList.toggle('on', leftTab === 'warehouse');
  if (leftTab === 'warehouse') { renderWarehouse(); return; }
  const tree = $('tree');
  tree.replaceChildren();
  const boardGroups = reviewData?.board_groups?.length ? reviewData.board_groups : project.parts.map(part => ({ id: part.id, name: part.name, part_ids: [part.id], quantity: 1 }));
  const nodeGroups = reviewData?.node_groups?.length ? reviewData.node_groups : project.joints.map(joint => ({ id: joint.id, name: joint.name || joint.id, joint_ids: [joint.id], part_ids: joint.part_ids || [], quantity: 1, kind: joint.kind }));
  const partGroup = el('div', { class: 'group-title' }, el('span', {}, '板件'), el('span', {}, project.parts.length + ' 件'));
  tree.append(partGroup);
  const parts = el('div', { class: 'tree' });
  for (const group of boardGroups) {
    const part = project.parts.find(item => group.part_ids?.includes(item.id));
    if (!part) continue;
    const semantic = semanticDims(part, group);
    const active = group.part_ids.length === selectedIds.size && group.part_ids.every(id => selectedIds.has(id));
    parts.append(el('button', {
      type: 'button', class: 'row object-row' + (active ? ' on' : ''),
      onclick: event => selectPartGroup(group, event),
    }, el('span', { class: 'object-mark' }),
      el('span', { class: 'object-copy' }, el('b', {}, group.name || part.name), el('small', {}, [semantic.length, semantic.width, semantic.thickness].map(fmt).join(' × ') + ' mm')),
      el('span', { class: 'object-count' }, (group.quantity || group.part_ids.length) + ' 件')));
  }
  tree.append(parts);
  tree.append(el('div', { class: 'group-title' }, el('span', {}, '连接'), el('span', {}, project.joints.length + ' 处')));
  const joints = el('div', { class: 'tree' });
  for (const group of nodeGroups) {
    const joint = project.joints.find(item => group.joint_ids?.includes(item.id));
    if (!joint) continue;
    joints.append(el('button', {
      type: 'button', class: 'row object-row' + (selectedKind === 'joint' && group.joint_ids.includes(selectedId) ? ' on' : ''),
      onclick: () => selectJointGroup(group),
    }, el('span', { class: 'object-mark joint' }),
      el('span', { class: 'object-copy' }, el('b', {}, group.name || joint.name || joint.id), el('small', {}, jointKindLabel(group.kind || joint.kind))),
      el('span', { class: 'object-count' }, (group.quantity || group.joint_ids.length) + ' 处')));
  }
  tree.append(joints);
  const modules = project.modules || [];
  if (modules.length) {
    tree.append(el('div', { class: 'group-title' }, '模度 · ' + modules.length));
    const list = el('div', { class: 'tree' });
    for (const module of modules) {
      list.append(el('div', { class: 'row' }, module.name || module.kind, el('small', {}, module.status || '')));
    }
    tree.append(list);
  }
  $('left-count').textContent = project.parts.length + ' 件 · ' + project.joints.length + ' 处连接';
}

function clearPreview() {
  partPreviewTicket += 1;
  if (!proposal && !previewParts) return;
  proposal = null; conflict = null; previewParts = null;
  if (project && viewport) viewport.load(project.parts, { fit: false, hardware: viewportHardware(), joints: project.joints });
}

function pickPart(id, event = null) {
  if(project?.mechanism){stopMotion();motionMode=false;applyMotion(0);}
  clearPreview();
  viewport?.clearInspection();
  viewport?.setHardwareVisible(false);
  leftTab = 'objects';
  if (event?.shiftKey || event?.metaKey || event?.ctrlKey) {
    if (selectedIds.has(id)) selectedIds.delete(id); else selectedIds.add(id);
    selectedId = selectedIds.has(id) ? id : ([...selectedIds][0] || null);
    selectedKind = selectedIds.size > 1 ? 'parts' : selectedIds.size ? 'part' : null;
  } else {
    selectedIds = new Set([id]); selectedId = id; selectedKind = 'part';
  }
  checkData = null; docsData = null; cutData = null;
  viewport?.setSelection(selectedId);
  if (selectedKind === 'parts') viewport?.highlightParts([...selectedIds]);
  render();
}

function selectPart(id, event = null) { pickPart(id, event); }
function selectPartGroup(group, event = null) {
  const ids = (group.part_ids || []).filter(id => project.parts.some(part => part.id === id));
  if (!ids.length) return;
  if ((event?.shiftKey || event?.metaKey || event?.ctrlKey) && ids.length === 1) return pickPart(ids[0], event);
  clearPreview(); viewport?.clearInspection(); viewport?.setHardwareVisible(false); leftTab = 'objects'; selectedIds = new Set(ids); selectedId = ids[0]; selectedKind = ids.length > 1 ? 'parts' : 'part';
  checkData = null; docsData = null; cutData = null;
  if (ids.length > 1) { viewport?.setSelection(null); viewport?.highlightParts(ids); }
  else viewport?.setSelection(ids[0]);
  render();
}
function jointGroupFor(jointId) {
  return (reviewData?.node_groups || []).find(group => group.joint_ids?.includes(jointId)) || null;
}
function setJointView(group, mode = 'whole') {
  jointViewMode = mode;
  viewport?.setHardwareVisible(true);
  viewport?.setJointGroup(group, {
    mode,
    label: group.name || '连接',
    joints: project.joints,
    defined: true,
    onModeChange: next => { setJointView(group, next); renderRight(); },
  });
  renderRight();
}
function selectJointGroup(group) {
  const jointId = group.joint_ids?.find(id => project.joints.some(joint => joint.id === id));
  if (!jointId) return;
  selectedKind = 'joint'; selectedId = jointId; selectedIds = new Set(group.part_ids || []); leftTab = 'objects'; checkData = null; docsData = null; cutData = null;
  setJointView(group, 'whole');
  render();
}
function selectJoint(id) {
  const joint = project.joints.find(item => item.id === id);
  if (!joint) return;
  const group = jointGroupFor(id);
  if (group) return selectJointGroup(group);
  selectedKind = 'joint'; selectedId = id; selectedIds = new Set([...joint.part_ids]); leftTab = 'objects'; checkData = null; docsData = null; cutData = null;
  setJointView({ id: joint.id, name: joint.name || joint.id, joint_ids: [joint.id], part_ids: joint.part_ids || [] }, 'whole');
  render();
}

function showRightError(message) {
  $('right-body').replaceChildren(el('p', { class: 'error' }, message));
}

function field(label, value, attrs = {}) {
  const input = el('input', { value: fmt(value), inputmode: 'decimal', ...attrs });
  return { node: el('label', { class: 'field' }, label, input), input };
}

function propertyField(label, value, unit = '', attrs = {}) {
  const input = el('input', { class: 'property-input', value: fmt(value), inputmode: 'decimal', 'aria-label': label, ...attrs });
  return {
    input,
    node: el('label', { class: 'property-row' }, el('span', { class: 'property-label' }, label),
      el('span', { class: 'property-value' }, input, unit && el('em', {}, unit))),
  };
}

function propertyText(label, value, unit = '') {
  return el('div', { class: 'property-row' }, el('span', { class: 'property-label' }, label),
    el('span', { class: 'property-value property-static' }, value, unit && el('em', {}, unit)));
}

function inspectorObject(name, meta, kind = 'part') {
  return el('div', { class: 'inspector-object' }, el('span', { class: 'inspector-glyph ' + kind }),
    el('span', { class: 'inspector-object-copy' }, el('strong', {}, name), el('small', {}, meta)));
}

function inspectorSection(title, ...content) {
  return el('section', { class: 'inspector-section' }, el('h3', {}, title), ...content);
}

function jointRelatedGroups(joint) {
  const groups = [];
  const seen = new Set();
  for (const partId of joint.part_ids || []) {
    const group = groupFor(partId);
    const key = group?.id || partId;
    if (seen.has(key)) continue;
    seen.add(key);
    const partIds = (group?.part_ids || [partId]).filter(id => project.parts.some(part => part.id === id));
    const representative = project.parts.find(part => part.id === partIds[0]);
    groups.push({ key, group: group || { part_ids: partIds }, name: group?.name || representative?.name || partId, count: partIds.length });
  }
  return groups;
}

function svgNode(tag, attrs, text = null) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  if (text !== null) node.textContent = text;
  return node;
}

function sheetSvg(sheet, stock) {
  const [length, width] = stock;
  const rects = [];
  for (const shelf of sheet.shelves || []) {
    for (const item of shelf.items || []) {
      rects.push(svgNode('rect', { x: item.x, y: item.y, width: item.width, height: item.height }));
      if (item.width > 150 && item.height > 60) {
        rects.push(svgNode('text', { x: item.x + 8, y: item.y + 22 }, item.name));
      }
    }
  }
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', `0 0 ${length} ${width}`);
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', '第 ' + sheet.number + ' 张开料图');
  for (const node of rects) svg.append(node);
  return el('div', { class: 'sheet' }, svg);
}

function renderCut() {
  const title = $('right-title'), sub = $('right-sub'), body = $('right-body'), foot = $('right-foot');
  const plan = cutData?.material_plan;
  title.textContent = '开料'; sub.textContent = 'v' + (cutData?.revision || project.revision);
  if (!plan || !plan.materials?.length) {
    body.replaceChildren(el('p', { class: 'error' }, '这一版还没有整板开料计划。'));
    foot.hidden = true; return;
  }
  body.replaceChildren(
    el('div', { class: 'section' }, el('h3', {}, '整板'),
      el('p', {}, '共 ' + plan.sheet_total + ' 张 · 材料 ' + fmt(plan.material_subtotal) + ' ' + (plan.currency || 'CNY'))),
    ...plan.materials.map(line => el('div', { class: 'section' },
      el('h3', {}, line.name),
      el('p', {}, (line.sheet_count ?? '—') + ' 张 · 利用率 ' + (line.utilization == null ? '—' : Math.round(line.utilization * 100) + '%')),
      ...(line.sheets || []).map(sheet => sheetSvg(sheet, line.stock_dimensions_mm)))),
    el('p', { class: 'error' }, '矩形毛坯、3 mm 锯缝、10 mm 切边，货架式估算；不是最优排版。'),
  );
  foot.hidden = true;
}

function renderRight() {
  const title = $('right-title'), sub = $('right-sub'), body = $('right-body'), foot = $('right-foot');
  body.classList.remove('mechanism-inspector');
  if(motionMode && project.mechanism && !cutData && !docsData && !checkData && !proposal) return renderMechanism();
  if (cutData) return renderCut();
  if (docsData) {
    title.textContent = '加工包'; sub.textContent = 'v' + project.revision;
    const records = docsData.exports || [];
    const checks = productionData?.experience_checks || [];
    const generate = el('div', { class: 'section' },
      el('h3', {}, records.length ? '生成当前设计的新版本' : '生成当前设计'),
      el('p', {}, '以视口中的当前版本为准，一次固定板件、连接、PDF、清单和装配资料。'),
      el('button', { type: 'button', class: 'primary', onclick: generatePackage,
        disabled: Boolean(project.mechanism) || checks.some(check => check.key === 'collision' && check.status === 'fail') },
        project.mechanism ? '机构制造条件尚未验证' : checks.some(check => check.key === 'collision' && check.status === 'fail') ? '先处理碰撞' : '以当前设计生成加工包'));
    body.replaceChildren(
      ...(checks.length ? [el('div', { class: 'checks' }, ...checks.map(check => el('section', { class: 'experience-check ' + check.status },
        el('div', { class: 'experience-head' }, el('b', {}, check.label), el('span', {}, ({ pass: '通过', fail: '不通过', pending: '待补充 · 不阻塞' })[check.status] || '待补充')),
        el('p', {}, check.summary),
        ...(check.suggestions?.length ? [el('ol', {}, ...check.suggestions.map(item => el('li', {}, item)))] : []))))] : []),
      generate,
      ...(records.length ? [el('div', { class: 'section' }, el('h3', {}, '已生成版本'),
        ...records.map(record => el('div', { class: 'section' },
          el('h3', {}, 'v' + record.revision + (record.current ? ' · 当前版本' : ' · 历史')),
          el('p', {}, record.created_at || ''),
          el('a', { class: 'ghost', href: record.pdf_url, target: '_blank', rel: 'noopener' }, 'PDF'),
          el('a', { class: 'ghost', href: record.download_url }, '下载 ZIP'))))] : []),
    );
    foot.hidden = true; return;
  }
  if (checkData) {
    title.textContent = '检查'; sub.textContent = 'v' + checkData.revision;
    const list = el('div', { class: 'checks' });
    const checks = checkData.experience_checks || [];
    if (!checks.length) list.append(el('p', { class: 'error' }, '没有返回检查结果。'));
    for (const check of checks) {
      const label = ({ pass: '通过', fail: '不通过', pending: '待补充' })[check.status] || '待补充';
      const locate = () => {
        const ids = (check.part_ids || []).filter(id => project.parts.some(part => part.id === id));
        if (!ids.length) return;
        selectedIds = new Set(ids); selectedId = ids[0]; selectedKind = ids.length > 1 ? 'parts' : 'part';
        viewport?.highlightParts(ids); viewport?.focus(ids[0]);
      };
      list.append(el('section', { class: 'experience-check ' + check.status },
        el('div', { class: 'experience-head' }, el('b', {}, check.label), el('span', {}, label)),
        el('p', {}, check.summary),
        ...(check.suggestions?.length ? [el('ol', {}, ...check.suggestions.map(item => el('li', {}, item)))] : []),
        ...(check.part_ids?.length ? [el('button', { type: 'button', class: 'locate-check', onclick: locate }, '在模型中定位')] : []),
        ...(check.coverage ? [el('details', { class: 'check-coverage' }, el('summary', {}, '检查范围'), el('p', {}, check.coverage))] : [])));
    }
    body.replaceChildren(list, el('button', { type: 'button', class: 'ghost', onclick: runCheck }, '重新检查'));
    foot.hidden = true;
    return;
  }
  if (proposal) {
    const previewSelection = proposal.target_id || selectedId;
    const selected = (previewParts || project.parts).find(part => part.id === previewSelection) || project.joints.find(joint => joint.id === previewSelection);
    title.textContent = '预览修改'; sub.textContent = (selected?.name || '未命名') + ' · 未采用';
    body.replaceChildren(
      el('div', { class: 'section' }, el('h3', {}, '修改预览'),
        el('p', {}, proposal.summary || '修改已显示在模型上。'),
        ...(proposal.redesign ? [el('p', { class: 'direct-hint' }, '新增、复制或删除板件会把当前项目标记为改款；原始版本仍保留在历史记录中。')] : []),
        el('p', { class: 'error' }, '预览不是保存；采用后才会写入新版本，并重新跑检查。')),
    );
    foot.hidden = false;
    $('apply-edit').textContent = '采用修改';
    $('apply-edit').onclick = () => acceptPreview();
    $('cancel-edit').onclick = () => cancelPreview();
    return;
  }
  if (tool === 'inspect') return renderInspection();
  if (selectedKind === 'parts' && selectedIds.size) {
    title.textContent = '属性'; sub.textContent = selectedIds.size + ' 个对象';
    const chosen = project.parts.filter(part => selectedIds.has(part.id));
    const materials = new Set(chosen.map(part => part.material_id));
    const thicknesses = new Set(chosen.map(part => semanticDims(part, groupFor(part.id)).thickness));
    const commonMaterial = materials.size === 1 ? [...materials][0] : '';
    const batchMaterial = el('select', { class: 'property-select', 'aria-label': '批量更换材料', onchange: event => previewBatchMaterial(event.target.value) },
      ...(commonMaterial ? [] : [el('option', { value: '', disabled: true, selected: true }, '多种材料')]),
      ...Object.entries(project.materials || {}).map(([id, item]) => el('option', { value: id, selected: id === commonMaterial }, item.name)));
    body.replaceChildren(
      inspectorObject('多选', chosen.length + ' 件板件', 'multi'),
      inspectorSection('共同属性',
        el('label', { class: 'property-row' }, el('span', { class: 'property-label' }, '材料'), el('span', { class: 'property-value' }, batchMaterial)),
        propertyText('厚度', thicknesses.size === 1 ? fmt([...thicknesses][0]) : '多种', thicknesses.size === 1 ? 'mm' : '')),
      inspectorSection('对象',
        el('div', { class: 'relation-list' }, ...chosen.map(part => el('button', { type: 'button', class: 'relation-row', onclick: () => selectPart(part.id) }, el('span', {}, part.name), el('small', {}, '板件'))))),
    );
    foot.hidden = true; return;
  }
  if (selectedKind === 'part' && selectedId) {
    const part = project.parts.find(item => item.id === selectedId);
    if (!part) { selectedKind = null; return renderRight(); }
    title.textContent = '属性'; sub.textContent = '1 个对象';
    const group = groupFor(part.id);
    const dims = semanticDims(part, group);
    const length = propertyField('长', dims.length, 'mm', { 'data-axis': 'length' });
    const width = propertyField('宽', dims.width, 'mm', { 'data-axis': 'width' });
    const thickness = propertyField('厚', dims.thickness, 'mm', { 'data-axis': 'thickness' });
    const material = el('select', { class: 'property-select', 'aria-label': '材料' }, ...Object.entries(project.materials || {}).map(([id, item]) => el('option', { value: id, selected: id === part.material_id }, item.name)));
    const joints = (project.joints || []).filter(joint => joint.part_ids.includes(part.id));
    const jointList = el('div', { class: 'relation-list' }, ...joints.map(joint => el('button', { type: 'button', class: 'relation-row', onclick: () => selectJoint(joint.id) },
      el('span', {}, joint.name || joint.id), el('small', {}, jointKindLabel(joint.kind)))));
    if (conflict) {
      title.textContent = '需要决定'; sub.textContent = part.name;
      body.replaceChildren(
        el('div', { class: 'section' }, el('h3', {}, '这项修改改变原设计'),
          el('p', {}, conflict.message || '这会改变原椅特征。'),
          el('button', { type: 'button', class: 'ghost', onclick: () => previewPart(part.id, conflict.fields, true) }, '作为改款预览'),
          el('button', { type: 'button', class: 'ghost', onclick: () => cancelPreview() }, '保持原样')),
      );
      foot.hidden = true;
      return;
    }
    const commitPart = () => previewPart(part.id, { length: length.input, width: width.input, thickness: thickness.input, material });
    for (const input of [length.input, width.input, thickness.input]) {
      input.addEventListener('keydown', event => { if (event.key === 'Enter') { event.preventDefault(); commitPart(); } else if (event.key === 'Escape') render(); });
      input.addEventListener('change', commitPart);
    }
    material.addEventListener('change', commitPart);
    const transformFields = [
      propertyField('X', part.position_mm?.[0], 'mm', { 'data-transform': 'px' }),
      propertyField('Y', part.position_mm?.[1], 'mm', { 'data-transform': 'py' }),
      propertyField('Z', part.position_mm?.[2], 'mm', { 'data-transform': 'pz' }),
      propertyField('RX', part.rotation_deg?.[0], '°', { 'data-transform': 'rx' }),
      propertyField('RY', part.rotation_deg?.[1], '°', { 'data-transform': 'ry' }),
      propertyField('RZ', part.rotation_deg?.[2], '°', { 'data-transform': 'rz' }),
    ];
    for (const item of transformFields) {
      item.input.addEventListener('keydown', event => { if (event.key === 'Enter') { event.preventDefault(); previewTransform(part.id); } else if (event.key === 'Escape') render(); });
      item.input.addEventListener('change', () => previewTransform(part.id));
    }
    const positionDetails = el('details', { class: 'inspector-disclosure' }, el('summary', {}, '位置 / 旋转'),
      el('div', { class: 'details-body' },
        ...transformFields.map(item => item.node)));
    const featureDetails = el('details', { class: 'inspector-disclosure' }, el('summary', {}, '孔槽 / 加工特征'), el('div', { class: 'details-body' }, holeSection(part)));
    const jointDetails = el('details', { class: 'inspector-disclosure' }, el('summary', {}, '连接 · ' + joints.length), el('div', { class: 'details-body' }, joints.length ? jointList : el('p', { class: 'error' }, '这个零件没有已定义连接。')));
    body.replaceChildren(
      inspectorObject(part.name, '板件 · ' + joints.length + ' 处连接'),
      inspectorSection('几何', length.node, width.node, thickness.node),
      inspectorSection('材料', el('label', { class: 'property-row' }, el('span', { class: 'property-label' }, '板材'), el('span', { class: 'property-value' }, material))),
      positionDetails, featureDetails, jointDetails
    );
    foot.hidden = true;
    return;
  }
  if (selectedKind === 'joint' && selectedId) {
    const joint = project.joints.find(item => item.id === selectedId);
    if (!joint) return renderRight();
    const group = jointGroupFor(joint.id) || { id: joint.id, name: joint.name || joint.id, joint_ids: [joint.id], part_ids: joint.part_ids || [], quantity: 1 };
    const groupJoints = (group.joint_ids || [joint.id]).map(id => project.joints.find(item => item.id === id)).filter(Boolean);
    const quantity = group.quantity || groupJoints.length || 1;
    title.textContent = '属性'; sub.textContent = '连接 · ' + quantity + ' 处';
    const related = jointRelatedGroups({ part_ids: group.part_ids?.length ? group.part_ids : joint.part_ids });
    const note = el('textarea', { rows: 4, value: joint.assembly_note || '' });
    const hardware = (joint.hardware || []).map((item, index) => propertyField(item.name + (item.spec ? ' · ' + item.spec : ''), item.quantity, '件', { type: 'number', min: '1', step: '1', 'data-joint-hw': String(index) }).node);
    const modes = el('div', { class: 'joint-view-modes', role: 'group', 'aria-label': '连接视图' },
      ...[['whole', '整体'], ['local', '局部'], ['exploded', '拆开']].map(([mode, label]) => el('button', {
        type: 'button', class: jointViewMode === mode ? 'on' : '', 'aria-pressed': jointViewMode === mode,
        onclick: () => setJointView(group, mode),
      }, label)));
    body.replaceChildren(
      inspectorObject(group.name || joint.name || joint.id, quantity + ' 处 · ' + jointKindLabel(joint.kind), 'joint'),
      inspectorSection('视口', modes),
      inspectorSection('连接', propertyText('方式', jointKindLabel(joint.kind)), propertyText('加工特征', String((joint.feature_ids || []).length), '处')),
      inspectorSection('关联板件', el('div', { class: 'relation-list' }, ...related.map(item => el('button', { type: 'button', class: 'relation-row', onclick: () => selectPartGroup(item.group) }, el('span', {}, item.name), el('small', {}, item.count > 1 ? item.count + ' 件' : '板件'))))),
      el('details', { class: 'inspector-disclosure' }, el('summary', {}, '装配与五金'), el('div', { class: 'details-body' },
        el('label', { class: 'inspector-note' }, el('span', {}, '装配说明'), note),
        ...hardware,
        el('button', { type: 'button', class: 'primary inspector-save', onclick: () => saveJointGroup(group.joint_ids || [joint.id], note.value) }, '保存连接'))),
      ...(joint.kind === 'screw' || joint.kind === 'dowel' ? [
        el('details', { class: 'inspector-disclosure' }, el('summary', {}, '修复工具'), el('div', { class: 'details-body' },
          el('button', { type: 'button', class: 'ghost', onclick: () => pairJoint(joint.id) }, '按现有孔配对'),
          el('p', { class: 'direct-hint' }, '只调整配对孔的位置。'))),
      ] : []),
    );
    foot.hidden = true;
    return;
  }
  title.textContent = '项目'; sub.textContent = 'v' + project.revision;
  const delivery = el('select', { class: 'property-select', 'aria-label': '交付方式', onchange: event => applyDelivery(event.target.value) }, ...[
    ['self', '自己做（有工具）'],
    ['kit', '下料套件（加工店下料/打孔，我装配）'],
    ['shop', '加工店制件，我装配'],
  ].map(([value, label]) => el('option', { value, selected: project.fabrication_mode === value }, label)));
  const materials = Object.values(project.materials || {});
  body.replaceChildren(
    inspectorObject(project.name, '当前设计版本 v' + project.revision, 'project'),
    inspectorSection('概览', propertyText('板件', String(project.parts.length), '件'), propertyText('连接', String(project.joints.length), '处'), propertyText('材料', String(materials.length), '种')),
    inspectorSection('交付', el('label', { class: 'property-row' }, el('span', { class: 'property-label' }, '方式'), el('span', { class: 'property-value' }, delivery))),
    inspectorSection('核对', el('button', { type: 'button', class: 'inspector-action', onclick: runCheck }, '检查当前设计'))
  );
  foot.hidden = true;
}

function localAxesText(part) {
  const [rx, ry, rz] = part.rotation_deg || [0, 0, 0];
  return Math.abs(rx) + Math.abs(ry) + Math.abs(rz) < 0.001
    ? '与世界坐标一致'
    : '局部坐标 · RX ' + fmt(rx) + '° / RY ' + fmt(ry) + '° / RZ ' + fmt(rz) + '°';
}

function inspectionCaveat(part, features = []) {
  const unresolved = features.filter(feature => feature.capability !== 'supported').length;
  const suffix = unresolved ? '另有 ' + unresolved + ' 个孔槽暂不能定位。' : '';
  if (part.shape === 'outline+plane_cuts') return '毛坯尺寸可确认；异形边与斜切面距离暂不显示。' + suffix;
  if (part.shape === 'outline') return '毛坯尺寸可确认；异形边距离暂不显示。' + suffix;
  if (part.shape === 'plane_cuts') return '毛坯尺寸可确认；斜切面距离暂不显示。' + suffix;
  return suffix || '局部尺寸与六个面基准已建立。';
}

function renderInspection() {
  const title = $('right-title'), sub = $('right-sub'), body = $('right-body'), foot = $('right-foot');
  title.textContent = '检查';
  foot.hidden = true;
  const inspection = currentInspection();
  if (!inspection) {
    sub.textContent = '数据未就绪';
    body.replaceChildren(
      inspectorObject('尺寸检查', '只读', 'project'),
      el('p', { class: 'direct-hint' }, '检查数据正在更新。当前不会退回到视口包围盒或推测尺寸。')
    );
    return;
  }
  if (selectedKind === 'parts' && selectedIds.size) {
    const chosen = inspection.parts.filter(part => selectedIds.has(part.id));
    const thicknesses = new Set(chosen.map(part => semanticDims(part, groupFor(part.id)).thickness));
    const materialIds = new Set(chosen.map(part => part.material_id));
    sub.textContent = chosen.length + ' 个板件';
    body.replaceChildren(
      inspectorObject('多对象检查', chosen.length + ' 件板件', 'multi'),
      inspectorSection('可确认',
        propertyText('对象数量', String(chosen.length), '件'),
        propertyText('共同厚度', thicknesses.size === 1 ? fmt([...thicknesses][0]) : '不一致', thicknesses.size === 1 ? 'mm' : ''),
        propertyText('共同材料', materialIds.size === 1 ? (project.materials?.[[...materialIds][0]]?.name || [...materialIds][0]) : '不一致')),
      inspectorSection('对象', el('div', { class: 'relation-list' }, ...chosen.map(part => el('button', {
        type: 'button', class: 'relation-row', onclick: () => selectPart(part.id),
      }, el('span', {}, part.name), el('small', {}, '查看局部尺寸'))))),
      el('p', { class: 'direct-hint' }, '只比较当前版本已确认的共同属性；不显示对象间推测距离。')
    );
    return;
  }
  if (selectedKind === 'part' && selectedId) {
    const part = inspectionPart(selectedId);
    if (!part) return;
    const dims = semanticDims(part, groupFor(part.id));
    const features = inspectionFeatures(part.id);
    const holes = features.filter(item => item.kind === 'hole');
    const slots = features.filter(item => item.kind === 'slot');
    const joints = (inspection.joints || []).filter(joint => joint.part_ids.includes(part.id));
    sub.textContent = '板件 · 只读';
    body.replaceChildren(
      inspectorObject(part.name, '板件 · v' + inspection.revision),
      inspectorSection('可靠尺寸',
        propertyText('长', fmt(dims.length), 'mm'),
        propertyText('宽', fmt(dims.width), 'mm'),
        propertyText('厚', fmt(dims.thickness), 'mm')),
      inspectorSection('局部基准',
        propertyText('方向', localAxesText(part)),
        propertyText('位置', (part.position_mm || []).map(fmt).join(' / '), 'mm')),
      inspectorSection('加工语义',
        propertyText('孔', String(holes.length), '处'),
        propertyText('槽', String(slots.length), '处'),
        propertyText('连接', String(joints.length), '处')),
      el('p', { class: 'direct-hint' }, inspectionCaveat(part, features)),
      ...(joints.length ? [inspectorSection('关联连接', el('div', { class: 'relation-list' }, ...joints.map(joint => el('button', {
        type: 'button', class: 'relation-row', onclick: () => selectJoint(joint.id),
      }, el('span', {}, joint.name || joint.id), el('small', {}, jointKindLabel(joint.kind))))))] : [])
    );
    return;
  }
  if (selectedKind === 'joint' && selectedId) {
    const joint = inspectionJoint(selectedId);
    if (!joint) return;
    const group = jointGroupFor(joint.id) || { name: joint.name || joint.id, joint_ids: [joint.id], part_ids: joint.part_ids || [], quantity: 1 };
    const groupJoints = (group.joint_ids || [joint.id]).map(inspectionJoint).filter(Boolean);
    const partIds = [...new Set(groupJoints.flatMap(item => item.part_ids || []))];
    const featureCount = groupJoints.reduce((sum, item) => sum + (item.feature_refs || []).length, 0);
    const hardwareCount = groupJoints.reduce((sum, item) => sum + Number(item.hardware_summary?.total_quantity || 0), 0);
    const resolvedHardware = groupJoints.reduce((sum, item) => sum + Number(item.hardware_summary?.resolved_instance_count || 0), 0);
    const ready = groupJoints.every(item => item.capability === 'supported');
    const confirmed = groupJoints.length > 0 && groupJoints.every(item => item.confirmed);
    sub.textContent = '连接 · 只读';
    body.replaceChildren(
      inspectorObject(group.name || joint.name || joint.id, jointKindLabel(joint.kind), 'joint'),
      inspectorSection('可靠关系',
        propertyText('参与板件', String(partIds.length), '件'),
        propertyText('加工特征', String(featureCount), '处'),
        propertyText('五金', String(hardwareCount), '件'),
        propertyText('状态', confirmed ? '已确认' : '待确认')),
      inspectorSection('关联板件', el('div', { class: 'relation-list' }, ...partIds.map(partId => {
        const part = inspectionPart(partId);
        return el('button', { type: 'button', class: 'relation-row', onclick: () => selectPart(partId) }, el('span', {}, part?.name || partId), el('small', {}, '查看尺寸'));
      }))),
      el('p', { class: 'direct-hint' }, !ready
        ? '部分连接引用尚未建立，不显示推测位置。'
        : resolvedHardware < hardwareCount
          ? '五金清单已知；部分实体位置尚未建立。'
          : '连接、孔槽与五金引用来自当前设计版本。')
    );
    return;
  }
  sub.textContent = '选择对象';
  body.replaceChildren(
    inspectorObject('尺寸检查', '只读 · v' + inspection.revision, 'project'),
    inspectorSection('怎么使用',
      propertyText('板件', '查看局部长 / 宽 / 厚'),
      propertyText('多选', '比较共同属性'),
      propertyText('连接', '查看板件 / 特征 / 五金关系')),
    el('p', { class: 'direct-hint' }, '选择一个板件或连接。当前版本不会把任意表面点击当作制造尺寸。')
  );
}

async function applyDelivery(mode) {
  const before = project.revision;
  try {
    project = await api('/projects/' + encodeURIComponent(project.id), payload('PUT', { expected_revision: project.revision, patch: { fabrication_mode: mode } }));
    undoStack.push({ before, after: project.revision }); redoStack = [];
    dirty = false; checkData = null;
    await refreshDerived();
    viewport?.load(project.parts, { fit: false, hardware: viewportHardware(), joints: project.joints });
    viewport?.setHardwareVisible(selectedKind === 'joint');
    render();
  } catch (error) {
    showRightError(error.message);
  }
}

async function undoRedo(redo = false) {
  const source = redo ? redoStack : undoStack;
  const target = redo ? undoStack : redoStack;
  const entry = source.pop();
  if (!entry) return;
  try {
    const restored = await api('/projects/' + encodeURIComponent(project.id) + '/restore/' + (redo ? entry.after : entry.before),
      payload('POST', { expected_revision: project.revision }));
    project = restored; proposal = null; conflict = null; previewParts = null; dirty = false; checkData = null;
    viewport?.load(project.parts, { fit: false, hardware: [], joints: project.joints });
    viewport?.setHardwareVisible(false);
    if (selectedKind === 'part' && selectedId) viewport?.setSelection(selectedId);
    else if (selectedKind === 'parts') viewport?.highlightParts([...selectedIds]);
    target.push(entry);
    render();
    await refreshDerived();
    viewport?.load(project.parts, { fit: false, hardware: viewportHardware(), joints: project.joints });
    if (selectedKind === 'joint') {
      const group = jointGroupFor(selectedId);
      if (group) setJointView(group, jointViewMode);
    } else {
      viewport?.setHardwareVisible(false);
      if (selectedId) viewport?.setSelection(selectedId);
    }
    render();
  } catch (error) {
    showRightError(error.message);
  }
}

async function pairJoint(jointId) {
  try {
    const result = await api('/projects/' + encodeURIComponent(project.id) + '/joints/' + encodeURIComponent(jointId) + '/pair-preview',
      payload('POST', { expected_revision: project.revision }));
    previewParts = result.patch.parts;
    proposal = { kind: 'pair', summary: result.summary || '配对孔已移动。' };
    conflict = null;
    viewport?.load(previewParts, { fit: false, hardware: [], joints: project.joints });
    render();
  } catch (error) {
    showRightError(error.message);
  }
}

async function saveJointGroup(jointIds, note) {
  const before = project.revision;
  const next = structuredClone(project);
  const targets = next.joints.filter(item => jointIds.includes(item.id));
  if (!targets.length) return;
  const quantities = [...document.querySelectorAll('[data-joint-hw]')].map(input => ({ index: Number(input.dataset.jointHw), quantity: Number(input.value) }));
  if (quantities.some(item => !Number.isInteger(item.quantity) || item.quantity < 1)) { showRightError('五金数量必须是正整数。'); return; }
  for (const joint of targets) {
    joint.assembly_note = note;
    for (const item of quantities) if (joint.hardware?.[item.index]) joint.hardware[item.index].quantity = item.quantity;
  }
  try {
    project = await api('/projects/' + encodeURIComponent(project.id), payload('PUT', { expected_revision: project.revision, patch: { joints: next.joints } }));
    undoStack.push({ before, after: project.revision }); redoStack = [];
    await refreshDerived();
    viewport?.load(project.parts, { fit: false, hardware: viewportHardware(), joints: project.joints });
    const group = jointGroupFor(selectedId);
    if (group) setJointView(group, jointViewMode);
    render();
  } catch (error) {
    showRightError(error.message);
  }
}

function holeSection(part) {
  const holes = (part.features || []).map((feature, index) => ({ feature, index })).filter(item => item.feature.kind === 'hole');
  const slots = (part.features || []).map((feature, index) => ({ feature, index })).filter(item => item.feature.kind === 'slot');
  const rows = [
    ...holes.map(({ feature, index }) => el('div', { class: 'feature' },
      el('div', { class: 'feature-head' },
        el('h3', {}, (feature.role === 'connection' ? '连接孔 · ' : '工艺孔 · ') + feature.id),
        el('button', { type: 'button', class: 'ghost', onclick: () => deleteHole(part.id, index) }, '删除')),
      el('p', {}, feature.face + ' · Ø' + fmt(feature.diameter_mm) + ' × ' + fmt(feature.depth_mm) + ' mm'),
      el('div', { class: 'row3' },
        field('U · mm', feature.u_mm, { 'data-hole': index, 'data-hole-field': 'u_mm' }).node,
        field('V · mm', feature.v_mm, { 'data-hole': index, 'data-hole-field': 'v_mm' }).node,
        field('Ø · mm', feature.diameter_mm, { 'data-hole': index, 'data-hole-field': 'diameter_mm' }).node),
      el('div', { class: 'row3' },
        field('深 · mm', feature.depth_mm, { 'data-hole': index, 'data-hole-field': 'depth_mm' }).node))),
    ...slots.map(({ feature, index }) => el('div', { class: 'feature' },
      el('div', { class: 'feature-head' },
        el('h3', {}, '槽 · ' + feature.id),
        el('button', { type: 'button', class: 'ghost', onclick: () => deleteSlot(part.id, index) }, '删除')),
      el('p', {}, feature.face + ' · ' + fmt(feature.width_mm) + ' × ' + fmt(feature.length_mm) + ' × ' + fmt(feature.depth_mm) + ' mm'),
      el('div', { class: 'row3' },
        field('U 角 · mm', feature.u_mm, { 'data-slot': index, 'data-slot-field': 'u_mm' }).node,
        field('V 角 · mm', feature.v_mm, { 'data-slot': index, 'data-slot-field': 'v_mm' }).node,
        field('宽 · mm', feature.width_mm, { 'data-slot': index, 'data-slot-field': 'width_mm' }).node),
      el('div', { class: 'row3' },
        field('长 · mm', feature.length_mm, { 'data-slot': index, 'data-slot-field': 'length_mm' }).node,
        field('深 · mm', feature.depth_mm, { 'data-slot': index, 'data-slot-field': 'depth_mm' }).node))),
  ];
  if (!rows.length) return el('div', { class: 'section' }, el('h3', {}, '孔位 / 槽位'), el('p', {}, '这个零件没有孔槽定义。'));
  return el('details', { class: 'section' },
    el('summary', {}, '孔位 / 槽位 · ' + (holes.length + slots.length) + ' 个'),
    ...rows,
    el('button', { type: 'button', class: 'ghost', onclick: () => previewFeatures(part.id) }, '预览孔槽参数'),
    el('button', { type: 'button', class: 'ghost', onclick: () => addHole(part.id) }, '新增孔'),
    el('button', { type: 'button', class: 'ghost', onclick: () => addSlot(part.id) }, '新增槽'),
    el('p', { class: 'error' }, '槽的 U/V 是最小角，不是中心；改动会让连接检查重跑，不自动修配对。'));
}

function commitFeatureDraft(partId, next, summary) {
  previewParts = structuredClone(project).parts;
  const target = previewParts.find(item => item.id === partId);
  target.features = next.features;
  proposal = { kind: 'features', summary };
  conflict = null;
  viewport?.load(previewParts, { fit: false, hardware: [], joints: project.joints });
  viewport?.setSelection(partId);
  render();
}

function addHole(partId) {
  const part = project.parts.find(item => item.id === partId);
  if (!part) return;
  const next = structuredClone(part);
  const thickness = part.size_mm[1];
  const id = 'user_hole_' + String(Date.now()).slice(-7);
  next.features = [...(next.features || []), {
    id, role: 'connection', kind: 'hole', face: 'top',
    u_mm: part.size_mm[0] / 2, v_mm: part.size_mm[2] / 2,
    diameter_mm: 6.5, width_mm: null, length_mm: null,
    depth_mm: Math.min(18, thickness), entry_mm: null, direction_local: null,
  }];
  commitFeatureDraft(partId, next, part.name + '：新增孔 ' + id + '（默认中心/Ø6.5，采用后再调参数）。');
}

function deleteHole(partId, index) {
  const part = project.parts.find(item => item.id === partId);
  if (!part) return;
  const feature = part.features?.[index];
  if (!feature) return;
  const next = structuredClone(part);
  next.features = next.features.filter((_, i) => i !== index);
  const used = project.joints?.some(joint => joint.feature_ids?.includes(feature.id));
  commitFeatureDraft(partId, next, part.name + '：删除孔 ' + feature.id + (used ? '（它被连接引用，采用后该连接会报缺特征）' : '') + '。');
}

function previewFeatures(partId) {
  const next = structuredClone(project);
  const part = next.parts.find(item => item.id === partId);
  if (!part) return;
  for (const input of document.querySelectorAll('[data-hole]')) {
    const feature = part.features?.[Number(input.dataset.hole)];
    const value = Number(input.value);
    if (!feature || !Number.isFinite(value) || value <= 0) { showRightError('孔位参数必须是正数。'); return; }
    feature[input.dataset.holeField] = value;
  }
  for (const input of document.querySelectorAll('[data-slot]')) {
    const feature = part.features?.[Number(input.dataset.slot)];
    const value = Number(input.value);
    if (!feature || !Number.isFinite(value) || value <= 0) { showRightError('槽位参数必须是正数。'); return; }
    feature[input.dataset.slotField] = value;
  }
  previewParts = next.parts;
  proposal = { kind: 'features', summary: part.name + '：孔槽参数已修改，采用后连接检查重跑。' };
  conflict = null;
  viewport?.load(previewParts, { fit: false, hardware: [], joints: project.joints });
  viewport?.setSelection(partId);
  render();
}

function addSlot(partId) {
  const part = project.parts.find(item => item.id === partId);
  if (!part) return;
  const next = structuredClone(part);
  const width = Math.min(10, part.size_mm[0]);
  const length = Math.min(50, part.size_mm[2]);
  next.features = [...(next.features || []), {
    id: 'user_slot_' + String(Date.now()).slice(-7), role: 'connection', kind: 'slot', face: 'top',
    u_mm: Math.max(0, part.size_mm[0] / 2 - width / 2), v_mm: Math.max(0, part.size_mm[2] / 2 - length / 2),
    diameter_mm: null, width_mm: width, length_mm: length, depth_mm: Math.min(8, part.size_mm[1]),
    entry_mm: null, direction_local: null,
  }];
  commitFeatureDraft(partId, next, part.name + '：新增槽 user_slot（默认中心 10×50×8，采用后再调参数）。');
}

function deleteSlot(partId, index) {
  const part = project.parts.find(item => item.id === partId);
  if (!part) return;
  const feature = part.features?.[index];
  if (!feature) return;
  const next = structuredClone(part);
  next.features = next.features.filter((_, i) => i !== index);
  const used = project.joints?.some(joint => joint.feature_ids?.includes(feature.id));
  commitFeatureDraft(partId, next, part.name + '：删除槽 ' + feature.id + (used ? '（它被连接引用，采用后该连接会报缺特征）' : '') + '。');
}

function transformInputs() {
  return Object.fromEntries([...document.querySelectorAll('[data-transform]')].map(input => [input.dataset.transform, Number(input.value)]));
}

function previewBatchMaterial(materialId) {
  const next = structuredClone(project);
  const count = next.parts.filter(part => selectedIds.has(part.id)).length;
  if (!count) return;
  for (const part of next.parts) if (selectedIds.has(part.id)) part.material_id = materialId;
  previewParts = next.parts;
  proposal = { kind: 'batch-material', summary: count + ' 件零件换材料为 ' + (project.materials?.[materialId]?.name || materialId) + '。' };
  conflict = null;
  viewport?.load(previewParts, { fit: false, hardware: [], joints: project.joints });
  render();
}

function previewDragTransform(part) {
  const next = structuredClone(project);
  const index = next.parts.findIndex(item => item.id === part.id);
  if (index < 0) return;
  next.parts[index] = part;
  previewParts = next.parts;
  proposal = { kind: 'transform', summary: part.name + '：拖动到 X ' + fmt(part.position_mm?.[0]) + ' / Y ' + fmt(part.position_mm?.[1]) + ' / Z ' + fmt(part.position_mm?.[2]) + ' mm；RX ' + fmt(part.rotation_deg?.[0]) + ' / RY ' + fmt(part.rotation_deg?.[1]) + ' / RZ ' + fmt(part.rotation_deg?.[2]) + '°。' };
  conflict = null;
  viewport?.load(previewParts, { fit: false, hardware: [], joints: project.joints });
  viewport?.setSelection(part.id);
  render();
}

function previewTransform(partId) {
  if(project?.mechanism){motionMode=true;return renderRight();}
  const part = project.parts.find(item => item.id === partId);
  if (!part) return;
  const values = transformInputs();
  for (const [key, value] of Object.entries(values)) {
    if (!Number.isFinite(value)) { showRightError('位置和旋转必须是数字。'); return; }
  }
  const next = structuredClone(project);
  const moved = next.parts.find(item => item.id === partId);
  moved.position_mm = [values.px, values.py, values.pz];
  moved.rotation_deg = [values.rx, values.ry, values.rz];
  previewParts = next.parts;
  proposal = { kind: 'transform', summary: moved.name + '：X ' + fmt(values.px) + ' / Y ' + fmt(values.py) + ' / Z ' + fmt(values.pz) + ' mm；RX ' + fmt(values.rx) + ' / RY ' + fmt(values.ry) + ' / RZ ' + fmt(values.rz) + '°。' };
  conflict = null;
  viewport?.load(previewParts, { fit: false, hardware: [], joints: project.joints });
  viewport?.setSelection(partId);
  render();
}

async function previewPart(partId, fields, allowRedesign = false) {
  if(project?.mechanism){motionMode=true;return renderRight();}
  const ticket = ++partPreviewTicket;
  const part = project.parts.find(item => item.id === partId);
  if (!part) return;
  const values = {};
  for (const key of ['length', 'width', 'thickness']) {
    const value = Number(fields[key].value);
    if (!Number.isFinite(value) || value <= 0) { showRightError('尺寸必须是正数。'); return; }
    values[key] = value;
  }
  values.material_id = fields.material.value;
  try {
    const review = await api('/projects/' + encodeURIComponent(project.id) + '/review');
    const group = (review.board_groups || []).find(item => item.part_ids.includes(partId));
    if (!group) { showRightError('这个零件不在当前板件组里，不能预览尺寸修改。'); return; }
    const preview = await api('/projects/' + encodeURIComponent(project.id) + '/review/boards/' + encodeURIComponent(group.id) + '/edit-preview',
      payload('POST', { expected_revision: project.revision, fingerprint: group.fingerprint,
        length_mm: values.length, width_mm: values.width, thickness_mm: values.thickness,
        material_id: values.material_id, allow_redesign: allowRedesign }));
    if (ticket !== partPreviewTicket) return;
    proposal = preview; conflict = null; previewParts = preview.patch?.parts || project.parts;
    viewport?.load(previewParts, { fit: false, hardware: [], joints: project.joints });
    viewport?.setSelection(partId);
    render();
  } catch (error) {
    if (ticket !== partPreviewTicket) return;
    const detail = error.detail || {};
    if (detail.code === 'preservation_decision' && !allowRedesign) {
      proposal = null; previewParts = null; conflict = { message: detail.message, fields: { ...fields }, values };
      viewport?.load(project.parts, { fit: false, hardware: [], joints: project.joints });
      viewport?.setSelection(partId); render(); return;
    }
    showRightError(error.message);
  }
}

async function acceptPreview() {
  if (!proposal) return;
  partPreviewTicket += 1;
  const before = project.revision;
  const targetId = proposal.target_id || null;
  const designPatch = proposal.redesign ? { design_intent: 'redesign' } : {};
  try {
    const accepted = proposal.kind === 'delete'
      ? await api('/projects/' + encodeURIComponent(project.id), payload('PUT', { expected_revision: project.revision, patch: { parts: previewParts, joints: previewJoints || project.joints, ...designPatch } }))
      : (proposal.kind === 'transform' || proposal.kind === 'holes' || proposal.kind === 'features' || proposal.kind === 'pair' || proposal.kind === 'batch-material' || proposal.kind === 'parts' || proposal.kind === 'warehouse-material')
      ? await api('/projects/' + encodeURIComponent(project.id), payload('PUT', { expected_revision: project.revision, patch: { parts: previewParts, ...(previewMaterials ? { materials: previewMaterials } : {}), ...designPatch } }))
      : await api('/projects/' + encodeURIComponent(project.id) + '/proposal/accept',
        payload('POST', { expected_revision: project.revision, proposal_id: proposal.id, accept_connections: false }));
    project = accepted;
    if (targetId && project.parts.some(part => part.id === targetId)) {
      selectedId = targetId; selectedKind = 'part'; selectedIds = new Set([targetId]);
    } else {
      selectedIds = new Set([selectedId].filter(Boolean));
    }
    proposal = null; conflict = null; previewParts = null; previewJoints = null; previewMaterials = null; dirty = false; checkData = null;
    undoStack.push({ before, after: accepted.revision }); redoStack = [];
    viewport?.load(project.parts, { fit: false, hardware: [], joints: project.joints, materials: project.materials });
    viewport?.setHardwareVisible(false);
    viewport?.setSelection(selectedId);
    render();
    await refreshDerived();
    viewport?.load(project.parts, { fit: false, hardware: viewportHardware(), joints: project.joints, materials: project.materials });
    if (selectedKind === 'joint') {
      const group = jointGroupFor(selectedId);
      if (group) setJointView(group, jointViewMode);
    } else {
      viewport?.setHardwareVisible(false);
      viewport?.setSelection(selectedId);
    }
    render();
  } catch (error) {
    showRightError(error.message);
  }
}

function cancelPreview() {
  partPreviewTicket += 1;
  proposal = null; conflict = null; previewParts = null; previewJoints = null; previewMaterials = null;
  if (viewport && project) viewport.load(project.parts, { fit: false, hardware: viewportHardware(), joints: project.joints, materials: project.materials });
  if (selectedKind === 'joint') {
    const group = jointGroupFor(selectedId);
    if (group) setJointView(group, jointViewMode);
  } else {
    viewport?.setHardwareVisible(false);
    if (selectedId) viewport?.setSelection(selectedId);
  }
  render();
}

async function showCutLayout() {
  if (!project) return;
  try {
    cutData = await api('/projects/' + encodeURIComponent(project.id) + '/package');
    docsData = null; selectedKind = null; selectedId = null; checkData = null;
    render();
  } catch (error) {
    showRightError(error.message);
  }
}

async function generatePackage() {
  if (!project) return;
  try {
    if (!reviewData?.complete) {
      reviewData = await api('/projects/' + encodeURIComponent(project.id) + '/review/accept-current',
        payload('POST', { expected_revision: project.revision }));
      project = await api('/projects/' + encodeURIComponent(project.id));
      await refreshDerived();
    }
    await api('/projects/' + encodeURIComponent(project.id) + '/exports', payload('POST', { expected_revision: project.revision }));
    [docsData, productionData] = await Promise.all([
      api('/projects/' + encodeURIComponent(project.id) + '/exports'),
      api('/projects/' + encodeURIComponent(project.id) + '/checks'),
    ]);
    currentExport = (docsData.exports || []).some(item => item.current);
    render();
  } catch (error) {
    if (Array.isArray(error.detail?.checks)) {
      checkData = await api('/projects/' + encodeURIComponent(project.id) + '/checks');
      docsData = null; render();
    } else {
      showRightError(error.message);
    }
  }
}

async function showDocuments() {
  if (!project) return;
  try {
    [docsData, productionData] = await Promise.all([
      api('/projects/' + encodeURIComponent(project.id) + '/exports'),
      api('/projects/' + encodeURIComponent(project.id) + '/checks'),
    ]);
    cutData = null; selectedKind = null; selectedId = null; checkData = null;
    render();
  } catch (error) {
    showRightError(error.message);
  }
}

async function runCheck() {
  if (!project) return;
  docsData = null; cutData = null;
  try {
    checkData = await api('/projects/' + encodeURIComponent(project.id) + '/checks');
    render();
  } catch (error) {
    showRightError(error.message);
  }
}

function renderInspectHud() {
  const hud = $('measure-hud');
  if (tool !== 'inspect') { hud.hidden = true; return; }
  hud.hidden = false;
  if (selectedKind === 'part' && selectedId) {
    const part = inspectionPart(selectedId);
    if (part) {
      const dims = semanticDims(part, groupFor(part.id));
      hud.replaceChildren(el('strong', {}, part.name), el('span', {}, fmt(dims.length) + ' × ' + fmt(dims.width) + ' × ' + fmt(dims.thickness) + ' mm · 局部尺寸'));
      return;
    }
    hud.replaceChildren('检查数据正在更新');
    return;
  }
  if (selectedKind === 'parts' && selectedIds.size) { hud.replaceChildren(el('strong', {}, selectedIds.size + ' 个板件'), el('span', {}, '显示共同属性 · 不推测对象间距离')); return; }
  if (selectedKind === 'joint' && selectedId) { hud.replaceChildren(el('strong', {}, '连接检查'), el('span', {}, '板件 · 特征 · 五金')); return; }
  hud.replaceChildren('选择板件或连接，查看可靠尺寸');
}

function updateTools() {
  document.querySelectorAll('[data-tool]').forEach(button => button.classList.toggle('on', button.dataset.tool === tool));
  $('status-text').textContent = tool === 'inspect' ? '检查尺寸' : tool === 'translate' ? '拖动移动' : tool === 'rotate' ? '拖动旋转' : tool === 'scale' ? '拉伸' : tool === 'advanced' ? '高级工具' : '编辑器';
  renderInspectHud();
}

function activeEditorIds(){return selectedIds.size?[...selectedIds]:selectedId?[selectedId]:[];}
function editorIsolate() {
  const ids = new Set(activeEditorIds());
  if (!ids.size) throw new Error('先选中至少一个部件。');
  for (const part of project.parts) viewport.setVisible(part.id, ids.has(part.id));
  renderAdvancedPanel();
}
function editorShowAll() {
  for (const part of project.parts) viewport.setVisible(part.id, true);
  renderAdvancedPanel();
}
function editorHideSelected() {
  const ids = activeEditorIds();
  if (!ids.length) throw new Error('先选中至少一个部件。');
  for (const id of ids) viewport.setVisible(id, false);
  renderAdvancedPanel();
}
function editorExplode(exploded) { viewport.setExploded(exploded); renderAdvancedPanel(); }
function uniquePartId(stem) {
  const used = new Set(project.parts.map(part => part.id));
  const base = String(stem || 'user_board').toLowerCase().replace(/[^a-z0-9_-]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 68) || 'user_board';
  let candidate = base, index = 2;
  while (used.has(candidate)) candidate = (base + '_' + index++).slice(0, 80);
  return candidate;
}
function nextPartPosition(size) {
  const right = project.parts.reduce((value, part) => Math.max(value, Number(part.position_mm?.[0] || 0) + Number(part.size_mm?.[0] || 0) / 2), 0);
  return [Math.round((right + size[0] / 2 + 50) * 100) / 100, size[1] / 2, 0];
}
function previewPartCollection(parts, target, summary) {
  previewParts = parts; previewJoints = null; conflict = null;
  proposal = { kind: 'parts', target_id: target.id, redesign: true, summary };
  viewport?.load(previewParts, { fit: true, hardware: [], joints: project.joints });
  viewport?.setSelection(target.id);
  render();
}
function editorAddPart() {
  const materialId = Object.keys(project.materials || {})[0];
  if (!materialId) throw new Error('先为项目添加一种板材，再新建板件。');
  const id = uniquePartId('user_board');
  const size = [300, 18, 200];
  const part = {
    id, name: '新板件', kind: 'board', material_id: materialId,
    size_mm: size, position_mm: nextPartPosition(size), rotation_deg: [0, 0, 0],
    outline_mm: null, plane_cuts: [], features: [],
  };
  const parts = structuredClone(project.parts); parts.push(part);
  previewPartCollection(parts, part, '新增板件 300 × 200 × 18 mm。采用后写入新版本，再设置尺寸和位置。');
}
function editorDuplicatePart() {
  if (selectedKind !== 'part' || !selectedId) throw new Error('先选中一个要复制的板件。');
  const source = project.parts.find(part => part.id === selectedId);
  if (!source) throw new Error('找不到要复制的板件。');
  const part = structuredClone(source);
  part.id = uniquePartId(source.id + '_copy');
  part.name = source.name + ' 副本';
  part.position_mm = nextPartPosition(part.size_mm);
  const usedFeatures = new Set(project.parts.flatMap(item => (item.features || []).map(feature => feature.id)));
  part.features = (part.features || []).map((feature, index) => {
    const copy = structuredClone(feature);
    const base = (part.id + '_' + copy.kind + '_' + (index + 1)).slice(0, 90);
    let id = base, suffix = 2;
    while (usedFeatures.has(id)) id = (base + '_' + suffix++).slice(0, 100);
    usedFeatures.add(id); copy.id = id; return copy;
  });
  const parts = structuredClone(project.parts); parts.push(part);
  previewPartCollection(parts, part, '复制“' + source.name + '”及其孔槽；连接不会自动复制。');
}
function editorMirror() {
  if (!selectedId) throw new Error('先选中要镜像的部件。');
  viewport.setTool('mirror');
  renderAdvancedPanel();
}
function renderAdvancedPanel() {
  const ids = activeEditorIds();
  const button = (label, handler, disabled = false) => el('button', { type: 'button', disabled, onclick: () => { try { handler(); } catch (error) { showRightError(error.message); } } }, label);
  $('right-title').textContent = '高级工具';
  $('right-sub').textContent = ids.length ? ids.length + ' 个部件' : '未选择';
  $('right-body').replaceChildren(
    el('div', { class: 'advanced-tools' },
      el('h3', {}, '显示与检查'),
      el('div', { class: 'advanced-row' },
        button('隔离选中', editorIsolate, !ids.length),
        button('显示全部', editorShowAll),
        button('隐藏选中', editorHideSelected, !ids.length)
      ),
      el('div', { class: 'advanced-row' },
        button('拆开看', () => editorExplode(true)),
        button('合上', () => editorExplode(false))
      ),
      el('h3', {}, '板件'),
      el('div', { class: 'advanced-row' },
        button('新建板件', editorAddPart),
        button('复制选中', editorDuplicatePart, selectedKind !== 'part' || !selectedId)
      ),
      el('h3', {}, '几何'),
      el('div', { class: 'advanced-row' },
        button('沿 X 镜像选中', editorMirror, selectedKind !== 'part' || !selectedId)
      )
    )
  );
  $('right-foot').hidden = true;
}
function deleteSelectedParts() {
  if(project?.mechanism){motionMode=true;renderRight();return;}
  if (!project) return;
  const ids = activeEditorIds();
  if (!ids.length) { showRightError('先选中要删除的部件。'); return; }
  const next = structuredClone(project);
  next.parts = next.parts.filter(part => !ids.includes(part.id));
  next.joints = (next.joints || []).filter(joint => !(joint.part_ids || []).some(id => ids.includes(id)));
  previewParts = next.parts;
  previewJoints = next.joints;
  proposal = { kind: 'delete', redesign: true, summary: '删除 ' + ids.length + ' 件板件及关联连接。' };
  conflict = null; selectedId = null; selectedIds = new Set(); selectedKind = null;
  viewport?.load(previewParts, { fit: false, hardware: [], joints: previewJoints });
  render();
}
function setTool(next) {
  if(project?.mechanism && !['select','inspect'].includes(next)) {
    stopMotion();motionMode=true;renderRight();
    return showRightError('请通过“编辑机构”修改联动构造；自由移动会破坏转轴与导槽关系。');
  }
  if(next==='inspect' && project?.mechanism){stopMotion();motionMode=false;applyMotion(0);}
  tool = next;
  if (next === 'advanced') {
    viewport?.setTool('select');
    $('measure-hud').hidden = true;
    renderAdvancedPanel();
    updateTools();
    return;
  }
  const viewportTool = ['translate', 'rotate', 'scale'].includes(next) ? next : 'select';
  viewport?.setTool(viewportTool);
  if (next === 'inspect') {
    $('measure-hud').hidden = false;
    renderInspectHud();
  } else if (next === 'translate' || next === 'rotate') {
    $('measure-hud').hidden = false;
    $('measure-hud').replaceChildren(next === 'translate' ? '拖动轴移动零件 · 松开后预览' : '拖动圆环旋转零件 · 松开后预览');
  } else {
    $('measure-hud').hidden = true;
  }
  updateTools();
  if (next === 'select' || next === 'inspect') renderRight();
}

window.addEventListener('keydown', event => {
  if ((event.key === 'Delete' || event.key === 'Backspace') && !['INPUT','TEXTAREA','SELECT'].includes(document.activeElement?.tagName) && activeEditorIds().length) { event.preventDefault(); deleteSelectedParts(); return; }
  if (event.key === 'Escape' && tool === 'inspect') {
    setTool('select');
  }
});
window.addEventListener('resize', syncViewportOcclusion);

$('undo-button').addEventListener('click', () => undoRedo(false));
$('redo-button').addEventListener('click', () => undoRedo(true));
document.querySelectorAll('[data-tool]').forEach(button => button.addEventListener('click', () => setTool(button.dataset.tool)));
document.querySelectorAll('[data-action="delete"]').forEach(button => button.addEventListener('click', deleteSelectedParts));
document.querySelectorAll('[data-view]').forEach(button => button.addEventListener('click', () => {
  document.querySelectorAll('[data-view]').forEach(item => item.classList.toggle('on', item === button));
  viewport?.setView(button.dataset.view);
}));
document.querySelectorAll('[data-action="check"]').forEach(button => button.addEventListener('click', runCheck));
$('package-button').addEventListener('click', showDocuments);
$('cut-button').addEventListener('click', showCutLayout);
$('new-project').addEventListener('click', () => { location.href = '/?new=1'; });
const settingsPanel = createSettingsPanel({ api, getProject: () => project, onImportProject: imported => openProject(imported.id) });
$('settings-button').addEventListener('click', () => settingsPanel.toggle());
$('inspector-toggle').addEventListener('click', () => {
  const panel = document.querySelector('.right');
  const collapsed = panel.classList.toggle('collapsed');
  const toggle = $('inspector-toggle');
  toggle.setAttribute('aria-expanded', String(!collapsed));
  toggle.setAttribute('aria-label', collapsed ? '展开属性面板' : '收起属性面板');
  toggle.title = collapsed ? '展开属性面板' : '收起属性面板';
  syncViewportOcclusion();
});
$('project-picker').addEventListener('change', event => { if (event.target.value) openProject(event.target.value).catch(error => showEmpty(error.message)); });
$('open-sample').addEventListener('click', openSample);
$('objects-tab').addEventListener('click', () => { leftTab = 'objects'; render(); });
$('warehouse-tab').addEventListener('click', showWarehouse);

const requested = new URLSearchParams(location.search).get('project');
if (requested) openProject(requested).catch(error => showEmpty(error.message));
else if(['studio-chair','ps2026-folding'].includes(new URLSearchParams(location.search).get('sample'))){
  api('/demos/'+new URLSearchParams(location.search).get('sample'),{method:'POST'}).then(created=>{
    history.replaceState({},'','/editor?'+new URLSearchParams({project:created.id}));
    return openProject(created.id);
  }).catch(error=>showEmpty(error.message));
}
else showEmpty();
