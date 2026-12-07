// The assistant window: questions about the meeting while it records or is paused.
// Answers live in page memory only, never localStorage: they quote the transcript.
import { api } from '../../core/api.js';
import { $ } from '../../core/dom.js';
import { formatTime } from '../../core/format.js';
import { live, segmentsById } from './state.js';
import { showSegment } from './transcript.js';

const ASK_STATUSES = ['live', 'paused'];
// Starter questions in the meeting language, since the assistant answers in the question's language.
const STARTERS = {
  vi: ['Vừa rồi bàn gì?', 'Đã quyết định những gì?', 'Còn bao lâu nữa?'],
  en: ['What did we just discuss?', 'What has been decided?', 'How much time is left?'],
};
const INTENT_LABELS = {
  time_progress: 'Time & progress',
  meeting_information: 'From the meeting',
  // Text label, not only colour: a suggestion must never read like a team decision.
  idea_suggestion: 'AI suggestion · not a team decision',
};

const asks = []; // oldest first: { question, result, error } (both null while waiting)
let pending = false;
let unread = 0; // answers (or failures) that came back while the window was closed

const canAsk = () => ASK_STATUSES.includes(live.status);

export function renderAskControls() {
  const open = canAsk();
  $('ask-input').disabled = !open;
  $('ask-submit').disabled = !open || pending;
  $('ask-submit').textContent = pending ? 'Asking…' : 'Ask';
  // Shown only before the first question, while asking is possible.
  const starters = asks.length || !open ? [] : STARTERS[live.language] ?? STARTERS.en;
  $('ask-starters').hidden = !starters.length;
  $('ask-starters').replaceChildren(
    ...starters.map((question) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'ask__starter';
      button.textContent = question;
      button.disabled = pending;
      button.addEventListener('click', () => sendQuestion(question));
      return button;
    }),
  );
}

function copyButton(text) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'ask__action';
  button.textContent = 'Copy';
  button.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(text);
      button.textContent = 'Copied';
    } catch {
      button.textContent = 'Copy failed'; // clipboard access can be refused
    }
    setTimeout(() => {
      button.textContent = 'Copy';
    }, 2000);
  });
  return button;
}

function jumpTo(id) {
  // On a narrow window the assistant covers the transcript, so it steps aside.
  showSegment(id, () => {
    if (matchMedia('(max-width: 767px)').matches) setOpen(false);
  });
}

function sourceChip(id, byId) {
  const segment = byId.get(id);
  const chip = document.createElement('button');
  chip.type = 'button';
  chip.className = 'seg-tag ask__source';
  chip.textContent = segment ? `${formatTime(segment.start_seconds)} · ${segment.text}` : id;
  chip.title = segment ? `“${segment.text}” — show in the transcript` : 'Not in the transcript on this page';
  chip.disabled = !segment;
  chip.addEventListener('click', () => jumpTo(id));
  return chip;
}

function answerCard(entry, byId) {
  const { question, result, error } = entry;
  const card = document.createElement('li');
  card.className = 'capture' + (result?.is_ai_suggestion ? ' capture--ai' : '');
  const asked = document.createElement('p');
  asked.className = 'ask__question';
  asked.textContent = question;
  card.append(asked);

  if (error) {
    // The failure stays on its own question, with a way to send it again.
    const flag = document.createElement('p');
    flag.className = 'capture__meta capture__flag';
    flag.textContent = error;
    const retry = document.createElement('button');
    retry.type = 'button';
    retry.className = 'ask__action';
    retry.textContent = 'Try again';
    retry.disabled = pending || !canAsk();
    retry.addEventListener('click', () => sendQuestion(question, entry));
    card.append(flag, retry);
    return card;
  }
  if (!result) {
    const waiting = document.createElement('p');
    waiting.className = 'capture__meta';
    waiting.textContent = 'Thinking…';
    card.append(waiting);
    return card;
  }

  const type = document.createElement('p');
  type.className = 'capture__type';
  type.textContent = INTENT_LABELS[result.intent] ?? result.intent;
  const answer = document.createElement('p');
  answer.className = 'capture__content';
  answer.textContent = result.answer;
  card.append(type, answer);

  if (result.sources.length) {
    const box = document.createElement('div');
    box.className = 'seg-tags';
    box.append(...result.sources.map((id) => sourceChip(id, byId)));
    card.append(box);
  } else if (result.intent === 'meeting_information') {
    // An answer about the meeting with no cited line is flagged, never shown as fact.
    const flag = document.createElement('p');
    flag.className = 'capture__meta capture__flag';
    flag.textContent = 'No evidence in the transcript';
    card.append(flag);
  }
  card.append(copyButton(result.answer));
  return card;
}

function renderAnswers() {
  const byId = segmentsById();
  $('ask-empty').hidden = asks.length > 0;
  $('ask-list').replaceChildren(...asks.map((entry) => answerCard(entry, byId)));
  const thread = $('ask-list').parentElement;
  thread.scrollTop = thread.scrollHeight;
}

function renderUnread() {
  $('ask-unread').hidden = !unread;
  $('ask-unread').textContent = ` · ${unread} new`;
}

function setOpen(open) {
  $('ask-panel').hidden = !open;
  $('ask-toggle').setAttribute('aria-expanded', String(open));
  if (open) {
    unread = 0;
    renderUnread();
    const thread = $('ask-list').parentElement;
    thread.scrollTop = thread.scrollHeight;
    ($('ask-input').disabled ? $('ask-close') : $('ask-input')).focus();
  } else {
    $('ask-toggle').focus();
  }
}

// `entry` is given when a failed question is sent again, so it keeps its place in the list.
async function sendQuestion(question, entry = null) {
  if (!question || pending || !canAsk()) return;
  if (entry) entry.error = null;
  else asks.push((entry = { question, result: null, error: null }));
  pending = true;
  renderAnswers();
  renderAskControls();
  try {
    entry.result = await api.ask(live.meetingId, question);
  } catch (e) {
    entry.error = e.code === 'INVALID_MEETING_STATE'
      ? 'Questions can be asked only while the meeting is recording or paused.'
      : `Could not answer: ${e.message}`;
  } finally {
    pending = false;
    if ($('ask-panel').hidden) {
      unread += 1;
      renderUnread();
    }
    renderAnswers();
    renderAskControls();
  }
}

export function initAsk() {
  // Enter that only commits a Vietnamese IME word (Telex/VNI) must not send the question.
  $('ask-input').addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && event.isComposing) event.preventDefault();
  });
  $('ask-form').addEventListener('submit', (event) => {
    event.preventDefault();
    const question = $('ask-input').value.trim();
    if (!question || pending || !canAsk()) return;
    $('ask-input').value = '';
    sendQuestion(question);
  });
  $('ask-toggle').addEventListener('click', () => setOpen($('ask-panel').hidden));
  $('ask-close').addEventListener('click', () => setOpen(false));
  $('ask-panel').addEventListener('keydown', (event) => {
    if (event.key === 'Escape') setOpen(false);
  });
  // Cmd+J / Ctrl+J opens and closes the assistant from anywhere on the page.
  document.addEventListener('keydown', (event) => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'j') {
      event.preventDefault();
      setOpen($('ask-panel').hidden);
    }
  });
}
