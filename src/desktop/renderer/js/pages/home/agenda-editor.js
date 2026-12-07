// The proposed agenda as an editable table. It edits page.agenda in place; nothing reaches the
// backend until the user confirms (see confirmAgenda in index.js).
import { $ } from '../../core/dom.js';

const REASON_LABEL = { exceeds_remaining_time: "doesn't fit in the remaining time" };

export const isMinutesValid = (m) => Number.isInteger(m) && m >= 1 && m <= 480;
const isItemValid = (it) => !!it.title?.trim() && isMinutesValid(it.estimated_minutes);
const flag = (input, bad) => (bad ? input.setAttribute('aria-invalid', 'true') : input.removeAttribute('aria-invalid'));

let page = null; // { meeting, agenda, loading, confirming }, owned by index.js
let onChange = () => {};

export function initAgendaEditor(state, changed) {
  page = state;
  onChange = changed;
}

function edited() {
  page.agenda.edited = true;
  page.agenda.confirmed = false;
}

// A typed change only marks the agenda edited: redrawing the row would lose the caret and break IME input.
function markEdited() {
  edited();
  renderSummary();
}

function move(index, step) {
  const items = page.agenda.items;
  const to = index + step;
  [items[index], items[to]] = [items[to], items[index]];
  edited();
  renderRows();
  renderSummary();
}

// Each item is a copy of <template id="tpl-row"> in index.html.
export function renderRows() {
  const { agenda } = page;
  const rows = agenda.items.map((item, i) => {
    const tr = $('tpl-row').content.firstElementChild.cloneNode(true);
    const q = (name) => tr.querySelector(`[data-field="${name}"]`);

    const title = q('title');
    title.value = item.title ?? '';
    flag(title, !item.title?.trim());
    title.addEventListener('input', () => {
      item.title = title.value;
      flag(title, !title.value.trim());
      markEdited();
    });

    const minutes = q('minutes');
    minutes.value = item.estimated_minutes ?? ''; // null = the backend does not know: left empty, not guessed
    flag(minutes, !isMinutesValid(item.estimated_minutes));
    minutes.addEventListener('input', () => {
      const raw = minutes.value.trim();
      item.estimated_minutes = /^\d+$/.test(raw) ? Number(raw) : NaN;
      flag(minutes, !isMinutesValid(item.estimated_minutes));
      markEdited();
    });

    q('num').textContent = `${i + 1}.`;
    // An AI proposal is labelled in words until the user confirms it.
    q('badge').hidden = !item.needs_confirmation || agenda.confirmed;

    q('up').disabled = i === 0;
    q('down').disabled = i === agenda.items.length - 1;
    q('up').addEventListener('click', () => move(i, -1));
    q('down').addEventListener('click', () => move(i, +1));
    return tr;
  });
  $('agenda-rows').replaceChildren(...rows);
}

export function renderDropped() {
  const { agenda } = page;
  $('dropped').replaceChildren(
    ...agenda.dropped.map((d) => {
      const banner = document.createElement('div');
      banner.className = 'banner banner--warn';
      const text = [d.title, d.estimated_minutes && `${d.estimated_minutes} min`, REASON_LABEL[d.reason] ?? d.reason];
      const body = document.createElement('span');
      body.className = 'banner__body';
      const lead = document.createElement('strong');
      lead.textContent = 'Left out: ';
      body.append(lead, text.filter(Boolean).join(' · '));

      // The user decides to bring it back: it becomes a manual row, saved only on confirm.
      const add = document.createElement('button');
      add.type = 'button';
      add.className = 'btn btn--sm';
      add.textContent = 'Add anyway';
      add.addEventListener('click', () => {
        agenda.items.push({ title: d.title, estimated_minutes: d.estimated_minutes ?? null, source: 'manual' });
        agenda.dropped = agenda.dropped.filter((x) => x !== d);
        edited();
        onChange();
      });
      banner.append(body, add);
      return banner;
    }),
  );
}

// The parts that follow the minutes and the confirmed state (redrawn on every keystroke).
export function renderSummary() {
  const { agenda, meeting, loading, confirming } = page;
  const planned = agenda.items.reduce((sum, it) => sum + (Number.isFinite(it.estimated_minutes) ? it.estimated_minutes : 0), 0);
  const over = Number.isFinite(agenda.duration) && planned > agenda.duration;
  $('planned-used').textContent = planned;
  $('planned-rest').textContent = ` of ${agenda.duration ?? '—'} min planned${over ? ` · ${planned - agenda.duration} min over` : ''}`;
  $('planned').classList.toggle('planned--over', over);
  $('planned-bar').classList.toggle('progress--over', over);
  $('planned-fill').style.width = `${agenda.duration > 0 ? Math.min(100, (planned / agenda.duration) * 100) : 0}%`;

  $('agenda-note').textContent = agenda.confirmed
    ? 'The agenda is confirmed and saved.'
    : 'Nothing is saved until you confirm. Edit a title or time, or reorder with the ↑ ↓ buttons.';

  const valid = agenda.items.length > 0 && agenda.items.every(isItemValid);
  $('agenda-invalid').hidden = valid || agenda.items.length === 0;

  $('confirm').disabled = confirming || loading || !valid || agenda.confirmed;
  $('confirm').textContent = confirming ? 'Saving…' : 'Confirm agenda';

  // The backend generates an agenda only while the meeting is still a draft.
  $('regenerate').disabled = loading || confirming || meeting?.status !== 'draft';
  $('regenerate').textContent = loading ? 'Generating…' : 'Regenerate';
}

// The rows to send on confirm: in the order shown, with the backend's id when it has one.
export const agendaPayload = () =>
  page.agenda.items.map((it, i) => ({
    ...(it.id ? { id: it.id } : {}),
    title: it.title.trim(),
    estimated_minutes: it.estimated_minutes,
    order: i + 1,
  }));
