const VERSION = 1;
const PREFIX = 'junior-workspace-';

export const WORKFLOW_PHASES = ['reconstruct', 'fit', 'methods', 'package'];

export function phaseForPage(page = '') {
  if (page.startsWith('F')) return 'fit';
  if (page.startsWith('M')) return 'methods';
  if (page.startsWith('P')) return 'package';
  return 'reconstruct';
}

function defaults() {
  return {
    version: VERSION,
    phase: 'reconstruct',
    ai: { page: 'R1' },
    editor: { leftTab: 'objects', selectedId: null, selectedIds: [], selectedKind: null, tool: 'select', jointViewMode: 'whole' },
  };
}

export function readWorkspaceState(projectId) {
  const fallback = defaults();
  if (!projectId) return fallback;
  try {
    const parsed = JSON.parse(localStorage.getItem(PREFIX + projectId) || '{}');
    if (!parsed || parsed.version !== VERSION) return fallback;
    return {
      ...fallback,
      ...parsed,
      ai: { ...fallback.ai, ...(parsed.ai || {}) },
      editor: { ...fallback.editor, ...(parsed.editor || {}) },
    };
  } catch {
    return fallback;
  }
}

function write(projectId, value) {
  if (!projectId) return value;
  try { localStorage.setItem(PREFIX + projectId, JSON.stringify(value)); } catch {}
  return value;
}

export function rememberAIWorkspace(projectId, page, details = {}) {
  const current = readWorkspaceState(projectId);
  const effectivePage = page === 'settings' ? (details.settingsReturn || current.ai.page) : page;
  const next = {
    ...current,
    phase: phaseForPage(effectivePage),
    ai: { ...current.ai, ...details, page: effectivePage },
  };
  return write(projectId, next);
}

export function rememberEditorWorkspace(projectId, details = {}) {
  const current = readWorkspaceState(projectId);
  return write(projectId, { ...current, editor: { ...current.editor, ...details } });
}

export function aiModeHref(projectId) {
  if (!projectId) return '/';
  const current = readWorkspaceState(projectId);
  const page = current.ai.page || ({ reconstruct: 'R4', fit: 'F8', methods: 'M9', package: 'P1' }[current.phase] || 'R4');
  return '/#' + new URLSearchParams({ step: page, project: projectId });
}

export function editorModeHref(projectId) {
  if (!projectId) return '/editor';
  const current = readWorkspaceState(projectId);
  return '/editor?' + new URLSearchParams({ project: projectId, phase: current.phase });
}
