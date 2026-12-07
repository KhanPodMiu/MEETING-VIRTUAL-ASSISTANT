// The documents picked for a new meeting: checked here for type and size, then sent by uploadFiles.
import { api, ApiError } from '../../core/api.js';
import { $ } from '../../core/dom.js';
import { formatSize } from '../../core/format.js';

const MAX_FILE_BYTES = 10 * 1024 * 1024;
const ACCEPTED = /\.(md|txt|pdf|docx|doc)$/i;
const UPLOAD_ERROR_LABEL = {
  FILE_TOO_LARGE: 'File too large',
  UNSUPPORTED_FILE_TYPE: 'Unsupported format',
};
const REMOVE_ICON =
  '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg>';

let files = [];
const uploaded = new Set();
const uploading = new Set(); // being sent to the backend
const failed = new Map(); // file -> the backend's error code (ApiError.code)
let busy = false;
let onProblems = () => {};

function fileStatus(file) {
  if (uploaded.has(file)) return { kind: 'done', label: 'Sent ✓' };
  if (uploading.has(file)) return { kind: 'uploading', label: 'Sending…' };
  if (failed.has(file)) {
    const code = failed.get(file);
    return { kind: 'error', label: `Error · ${UPLOAD_ERROR_LABEL[code] ?? 'upload failed'}` };
  }
  return { kind: 'pending', label: 'Waiting' };
}

export function renderFiles(isBusy = busy) {
  busy = isBusy;
  $('dropzone').classList.toggle('dropzone--disabled', busy);
  $('file-count').textContent = files.length ? ` · ${files.length} file${files.length > 1 ? 's' : ''}` : '';

  $('file-list').replaceChildren(
    ...files.map((file) => {
      const li = document.createElement('li');
      li.className = 'file-card';
      const ext = file.name.split('.').pop().toLowerCase();
      const { kind, label } = fileStatus(file);
      if (kind === 'error') li.classList.add('file-card--error');

      // Long names are cut by CSS (ellipsis), not in JS, so Vietnamese diacritics stay whole.
      const body = document.createElement('div');
      body.className = 'file-card__body';
      const name = document.createElement('span');
      name.className = 'file-card__name';
      name.textContent = file.name;
      name.title = file.name;
      const meta = document.createElement('span');
      meta.className = 'file-card__meta';
      meta.textContent = [ext.toUpperCase(), formatSize(file.size), label].join(' · ');
      body.append(name, meta);
      li.append(body);

      // The backend has no API to delete a document, so a sent file stays.
      if (!uploaded.has(file)) {
        const remove = document.createElement('button');
        remove.type = 'button';
        remove.className = 'icon-btn';
        remove.innerHTML = REMOVE_ICON; // a constant, never user text
        remove.disabled = uploading.has(file);
        remove.setAttribute('aria-label', `Remove ${file.name}`);
        remove.addEventListener('click', () => {
          files = files.filter((f) => f !== file);
          failed.delete(file);
          renderFiles();
        });
        li.append(remove);
      }
      return li;
    }),
  );
}

function addFiles(picked) {
  const problems = [];
  for (const file of picked) {
    if (!ACCEPTED.test(file.name)) problems.push(`${file.name}: only .md .txt .pdf .docx are accepted`);
    else if (file.size > MAX_FILE_BYTES) problems.push(`${file.name}: larger than 10 MB`);
    else if (files.some((f) => f.name === file.name)) problems.push(`${file.name}: already added`);
    else files.push(file);
  }
  onProblems(problems.join('. '));
  renderFiles();
}

// Sends every file not sent yet; the first failure is thrown after it is marked on its card.
export async function uploadFiles(meetingId) {
  for (const file of files) {
    if (uploaded.has(file)) continue;
    failed.delete(file);
    uploading.add(file);
    renderFiles();
    try {
      await api.uploadDocument(meetingId, file);
      uploaded.add(file);
    } catch (e) {
      failed.set(file, e instanceof ApiError ? e.code : 'UNKNOWN');
      throw e;
    } finally {
      uploading.delete(file);
    }
  }
}

// The backend lost the meeting: every file has to be sent again with the next one.
export const forgetUploads = () => uploaded.clear();

// `problems(text)` gets the reasons picked files were refused ('' when none were).
export function initFiles(problems) {
  onProblems = problems;
  $('files').addEventListener('change', (e) => {
    addFiles([...e.target.files]);
    e.target.value = ''; // the same file can be picked again
  });
  // A click anywhere on the drop zone (or its "choose files" link) opens the file picker.
  const dropzone = $('dropzone');
  dropzone.addEventListener('click', () => {
    if (!busy) $('files').click();
  });
  // Count the depth: dragenter/dragleave also fire over child elements, which would make the border flicker.
  let dragDepth = 0;
  dropzone.addEventListener('dragenter', (e) => {
    e.preventDefault();
    dragDepth += 1;
    dropzone.classList.add('dropzone--over');
  });
  dropzone.addEventListener('dragover', (e) => e.preventDefault());
  dropzone.addEventListener('dragleave', () => {
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0) dropzone.classList.remove('dropzone--over');
  });
  dropzone.addEventListener('drop', (e) => {
    e.preventDefault();
    dragDepth = 0;
    dropzone.classList.remove('dropzone--over');
    if (!busy) addFiles([...e.dataTransfer.files]);
  });
  // A file dropped next to the zone would make the window open it and lose the page.
  for (const type of ['dragover', 'drop']) window.addEventListener(type, (e) => e.preventDefault());
}
