// The Captured tab: "Needs your choice" (conflicts and flagged items) and "Captured so far".
import { $ } from '../../core/dom.js';
import { formatTime } from '../../core/format.js';
import { TYPE_LABELS, extractionDetails, renderReviewList } from '../../components/review-list.js';
import { live, segmentsById } from './state.js';

const CHOOSABLE_STATUSES = ['live', 'paused', 'processing', 'review'];

export function renderChoices(onChoose) {
  const count = renderReviewList($('choice-list'), {
    items: [...live.extractions.values()],
    conflicts: [...live.conflicts.values()],
    segmentsById: segmentsById(),
    onChoose,
    canChoose: CHOOSABLE_STATUSES.includes(live.status),
  });
  $('choice-count').textContent = count ? `${count} open` : '';
  $('choice-empty').hidden = count > 0;
}

export function renderCaptured() {
  const byId = segmentsById();
  const items = [...live.extractions.values()];
  $('captured-count').textContent = `${items.length} ${items.length === 1 ? 'item' : 'items'}`;
  $('captured-empty').hidden = items.length > 0;
  $('captured-list').replaceChildren(
    ...items.map((item) => {
      const card = document.createElement('li');
      card.className = 'capture' + (item.needs_confirmation ? ' capture--confirm' : '');

      const type = document.createElement('p');
      type.className = 'capture__type';
      type.textContent = [TYPE_LABELS[item.type] ?? item.type, item.needs_confirmation && 'Needs confirmation']
        .filter(Boolean).join(' · ');

      const content = document.createElement('p');
      content.className = 'capture__content';
      content.textContent = item.content;
      card.append(type, content);

      const details = extractionDetails(item, live.conflicts.values());
      if (details.length) {
        const meta = document.createElement('p');
        meta.className = 'capture__meta';
        meta.textContent = details.join(' · ');
        card.append(meta);
      }

      // Evidence is always shown; an item without it is flagged, never hidden.
      const evidence = document.createElement('p');
      const ids = item.evidence.segment_ids;
      if (ids.length) {
        evidence.className = 'capture__meta';
        const times = ids.map((id) => formatTime(byId.get(id)?.start_seconds));
        evidence.textContent = `Evidence: ${times.join(', ')}` + (item.is_low_confidence ? ' (low confidence)' : '');
        evidence.title = `“${item.evidence.quote}”`;
      } else {
        evidence.className = 'capture__meta capture__flag';
        evidence.textContent = 'No evidence in the transcript';
      }
      card.append(evidence);
      return card;
    }),
  );
}
