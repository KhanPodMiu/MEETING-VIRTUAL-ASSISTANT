// The New / Edit workspace window. The backend checks the values; this only collects them.
// Every text is set with textContent: workspace names are user text.
import { api } from '../core/api.js';
import { button, el } from '../core/dom.js';
import { icon, WORKSPACE_COLORS, WORKSPACE_ICONS, workspaceColor, workspaceIcon } from './icons.js';

const MAX_NAME = 60;
const CONFIRM_MS = 4000;

function choices(legend, group, names, selected, draw) {
  const row = el('div', 'pick__row');
  for (const value of names) {
    const input = el('input', 'visually-hidden');
    input.type = 'radio';
    input.name = group;
    input.value = value;
    input.checked = value === selected;
    input.setAttribute('aria-label', value);
    row.append(el('label', 'pick__option', input, el('span', `pick__face ${group === 'color' ? `ws-color--${value}` : ''}`, draw(value))));
  }
  return el('fieldset', 'pick', el('legend', 'field__label', legend), row);
}

export function openWorkspaceDialog(workspace, { onSaved, onDeleted }) {
  const editing = Boolean(workspace);
  const dialog = el('dialog', 'dialog');
  dialog.setAttribute('aria-labelledby', 'ws-dialog-title');

  const title = el('h2', 'dialog__title', editing ? 'Edit workspace' : 'New workspace');
  title.id = 'ws-dialog-title';
  const nameLabel = el('label', 'field__label', 'Name');
  nameLabel.htmlFor = 'ws-name';
  const name = el('input', 'input');
  Object.assign(name, { id: 'ws-name', maxLength: MAX_NAME, autocomplete: 'off', placeholder: 'e.g. Standup', value: workspace?.name ?? '' });
  // Enter that only commits a Vietnamese IME word (Telex/VNI) must not submit the form.
  name.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && event.isComposing) event.preventDefault();
  });

  const problem = el('p', 'dialog__error', '');
  problem.setAttribute('role', 'alert');
  problem.hidden = true;
  const submit = el('button', 'btn btn--primary', editing ? 'Save' : 'Create');
  submit.type = 'submit';
  const cancel = button('btn', 'Cancel', () => dialog.close());
  const actions = el('div', 'dialog__actions');

  const form = el(
    'form',
    'dialog__form',
    el('div', 'field', nameLabel, name),
    choices('Icon', 'icon', WORKSPACE_ICONS, workspaceIcon(workspace?.icon), (value) => icon(value, 20)),
    choices('Colour', 'color', WORKSPACE_COLORS, workspaceColor(workspace?.color), () => ''),
    problem,
    actions,
  );

  let busy = false;
  const setBusy = (value) => {
    busy = value;
    for (const control of actions.querySelectorAll('button')) control.disabled = value;
  };
  const fail = (text) => {
    problem.textContent = text;
    problem.hidden = false;
  };

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (busy) return;
    const body = { name: name.value.trim(), icon: form.elements.icon.value, color: form.elements.color.value };
    if (!body.name) {
      fail('Give the workspace a name.');
      name.focus();
      return;
    }
    setBusy(true);
    try {
      if (editing) await api.updateWorkspace(workspace.id, body);
      else await api.createWorkspace(body);
      dialog.close();
      await onSaved();
    } catch (e) {
      fail(e.message);
    } finally {
      setBusy(false);
    }
  });

  if (editing) {
    // Deleting keeps the minutes; it takes a second click because it cannot be undone.
    let armed = false;
    const remove = button('btn btn--danger', 'Delete workspace', async () => {
      if (!armed) {
        armed = true;
        remove.textContent = 'Click again to delete';
        setTimeout(() => {
          armed = false;
          remove.textContent = 'Delete workspace';
        }, CONFIRM_MS);
        return;
      }
      setBusy(true);
      try {
        await api.deleteWorkspace(workspace.id);
        dialog.close();
        await onDeleted(workspace.id);
      } catch (e) {
        fail(e.message);
      } finally {
        setBusy(false);
      }
    });
    actions.append(remove, el('span', 'dialog__spacer'));
    form.insertBefore(el('p', 'dialog__note', 'Deleting a workspace keeps the minutes in it.'), actions);
  } else {
    actions.append(el('span', 'dialog__spacer'));
  }
  actions.append(cancel, submit);

  dialog.append(title, form);
  dialog.addEventListener('close', () => dialog.remove());
  dialog.addEventListener('click', (event) => {
    if (event.target === dialog) dialog.close(); // a click on the dimmed area
  });
  document.body.append(dialog);
  dialog.showModal();
  name.focus();
}
