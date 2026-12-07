// The transcript panel: one row per committed sentence, with tags for what it was cited for.
import { $ } from '../../core/dom.js';
import { formatTime } from '../../core/format.js';
import { TYPE_LABELS, extractionDetails } from '../../components/review-list.js';
import { live } from './state.js';

function segmentTag(item) {
  const tag = document.createElement('span');
  tag.className = `seg-tag seg-tag--${item.type}` + (item.needs_confirmation ? ' seg-tag--confirm' : '');
  tag.textContent = [TYPE_LABELS[item.type], item.content, ...extractionDetails(item, live.conflicts.values())].join(' · ');
  return tag;
}

export function renderTranscript() {
  const items = [...live.extractions.values()];
  $('transcript-lines').replaceChildren(
    ...live.segments.map((segment) => {
      const row = document.createElement('div');
      row.className = 'segment' + (segment.is_low_confidence ? ' segment--low' : '');
      if (segment.id) row.dataset.segmentId = segment.id;
      const time = document.createElement('span');
      time.className = 'segment__time';
      time.textContent = formatTime(segment.start_seconds);
      const body = document.createElement('div');
      const p = document.createElement('p');
      p.className = 'segment__text';
      p.textContent = segment.text;
      body.append(p);
      if (segment.is_low_confidence) {
        const note = document.createElement('p');
        note.className = 'segment__note';
        note.textContent = 'Low confidence. Check the audio.';
        body.append(note);
      }
      // A tag under each sentence an item cites as evidence.
      const tags = items.filter((item) => segment.id && item.evidence.segment_ids.includes(segment.id));
      if (tags.length) {
        const box = document.createElement('div');
        box.className = 'seg-tags';
        box.append(...tags.map(segmentTag));
        body.append(box);
      }
      row.append(time, body);
      return row;
    }),
  );
}

export const setPartial = (text) => {
  $('transcript-partial').textContent = text;
};

// Scrolls to a sentence and highlights it for a moment; `beforeScroll` runs only when it is on the page.
export function showSegment(id, beforeScroll) {
  const row = [...$('transcript-lines').children].find((el) => el.dataset.segmentId === id);
  if (!row) return;
  beforeScroll?.();
  row.scrollIntoView({ block: 'center', behavior: 'smooth' });
  row.classList.add('segment--focus');
  setTimeout(() => row.classList.remove('segment--focus'), 2000);
}

// Keep the newest line in view, like a chat: follow the bottom unless the user scrolled up
// to read something older; scrolling back to the bottom resumes following.
export function followNewestLine() {
  const box = $('transcript-scroll');
  let follow = true;
  box.addEventListener('scroll', () => {
    follow = box.scrollHeight - box.scrollTop - box.clientHeight < 40;
  });
  new MutationObserver(() => {
    if (follow) box.scrollTop = box.scrollHeight;
  }).observe(box, { childList: true, subtree: true, characterData: true });
}
