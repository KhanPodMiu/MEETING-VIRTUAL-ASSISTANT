// The agenda panel and the clock bar above the tabs. The backend decides every state change.
import { $ } from '../../core/dom.js';
import { live } from './state.js';

const STATE_LABELS = {
  not_discussed: 'Not discussed',
  in_progress: 'In progress',
  discussed: 'Discussed',
  concluded: 'Concluded',
};
const scoreFormat = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export function renderAgenda() {
  const items = [...live.agenda].sort((a, b) => a.order - b.order);

  $('agenda-list').replaceChildren(
    ...items.map((item, i) => {
      const row = document.createElement('li');
      row.className = 'agenda-card' + (item.state === 'in_progress' ? ' agenda-card--active' : '');

      const top = document.createElement('div');
      top.className = 'agenda-card__top';
      const title = document.createElement('span');
      title.textContent = `${i + 1}. ${item.title}`;
      // The state is always written out, never shown by colour alone.
      const state = document.createElement('span');
      state.className = `state-badge state-badge--${item.state}`;
      state.textContent = STATE_LABELS[item.state] ?? 'Unknown';
      if (item.last_evidence?.quote) state.title = `Evidence: “${item.last_evidence.quote}”`;
      top.append(title, state);

      const meta = document.createElement('p');
      meta.className = 'agenda-card__meta';
      meta.textContent = [
        item.estimated_minutes != null && `Estimated ${item.estimated_minutes} min`,
        item.priority_score != null && `Priority ${scoreFormat.format(item.priority_score)}`,
      ].filter(Boolean).join(' · ');

      row.append(top, meta);
      return row;
    }),
  );

  // Each part is as wide as its estimated minutes and coloured by its state; an item without minutes is left out, not guessed.
  $('clock-track').replaceChildren(
    ...items.filter((it) => it.estimated_minutes > 0).map((item) => {
      const seg = document.createElement('span');
      seg.className = `clock__seg clock__seg--${item.state}`;
      seg.style.flexGrow = item.estimated_minutes;
      seg.title = `${item.title} · ${item.estimated_minutes} min`;
      return seg;
    }),
  );

  const concluded = live.agenda.filter((it) => it.state === 'concluded').length;
  $('agenda-count').textContent = live.agenda.length ? `${concluded}/${live.agenda.length} concluded` : '';
  $('agenda-empty').hidden = live.agenda.length > 0;
}

// agenda.item_state event: { agenda_item_id, from, to, evidence }.
export function applyAgendaChange(change) {
  const item = live.agenda.find((it) => it.id === change.agenda_item_id);
  if (!item) return;
  item.state = change.to;
  item.last_evidence = change.evidence;
  renderAgenda();
}
