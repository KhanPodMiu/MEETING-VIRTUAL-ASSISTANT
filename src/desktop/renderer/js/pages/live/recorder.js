// Recording: opens the live socket, sends pause/resume/stop, and turns the backend's events
// into page state. The backend owns the microphone and the meeting status; this only shows them.
import { $, hideError, showError } from '../../core/dom.js';
import { connectLive } from '../../core/live-socket.js';
import { setRecording } from '../../components/shell.js';
import { applyAgendaChange } from './agenda.js';
import { renderAskControls } from './ask.js';
import { live } from './state.js';
import { renderTranscript, setPartial } from './transcript.js';

const QUIET_DBFS = -50;
const QUIET_WARN_MS = 3000;

let socket = null;
let ready = false; // the backend is listening
let paused = false;
let stopping = false;
let pausePending = false;
let saved = false; // the transcript is saved: this page cannot record again
let quietSince = null;
let view = { render() {}, renderReview() {}, onSaved() {} };

export const isConnecting = () => !!socket;

const say = (text) => {
  $('recorder-status').textContent = text;
};

export function renderRecorder() {
  const connected = socket?.open;
  $('live-badge').hidden = !ready || stopping;
  setRecording(ready && !stopping);
  $('live-badge').textContent = paused ? 'LIVE · PAUSED' : 'LIVE · RECORDING';
  $('live-badge').classList.toggle('live-badge--paused', paused);
  $('pause').disabled = !connected || !ready || stopping || pausePending;
  $('pause').textContent = pausePending ? 'Working…' : paused ? 'Resume' : 'Pause';
  $('pause').setAttribute('aria-pressed', String(paused));
  $('stop-recording').disabled = !connected || !ready || stopping;
  $('start-recording').hidden = !!socket;
  $('start-recording').disabled = !live.meetingId || !!socket || saved;
  renderAskControls();
}

function showLevel({ level, dbfs }) {
  $('audio-level').value = level;
  if (dbfs < QUIET_DBFS) {
    quietSince ??= Date.now();
    $('audio-level-text').textContent =
      Date.now() - quietSince >= QUIET_WARN_MS
        ? 'Very weak signal. Try speaking and check the microphone.'
        : 'Waiting for speech…';
  } else {
    quietSince = null;
    $('audio-level-text').textContent = `Signal level: ${dbfs} dBFS`;
  }
}

function resetLevel(text) {
  quietSince = null;
  $('audio-level').value = 0;
  $('audio-level-text').textContent = text;
}

function setExtraction(item) {
  live.extractions.set(item.id, item);
  view.renderReview();
}

// One handler per server event type; `data` is the envelope's payload.
const EVENTS = {
  ready({ message }) {
    live.status = 'live';
    ready = true;
    resetLevel('Waiting for speech…');
    say(message);
  },
  level(data) {
    if (ready && !paused && !stopping) showLevel(data);
  },
  partial({ text }) {
    setPartial(text);
  },
  segment(segment) {
    live.segments.push(segment);
    renderTranscript();
    setPartial('');
  },
  paused({ message }) {
    live.status = 'paused';
    paused = true;
    pausePending = false;
    resetLevel('Microphone paused');
    if (!stopping) say(message);
  },
  resumed({ message }) {
    live.status = 'live';
    paused = false;
    pausePending = false;
    resetLevel('Waiting for speech…');
    if (!stopping) say(message);
  },
  stopping({ message }) {
    stopping = true;
    resetLevel('Microphone stopped');
    say(message);
  },
  'extraction.created': setExtraction,
  'extraction.updated': setExtraction,
  'conflict.created'(conflict) {
    live.conflicts.set(conflict.id, conflict);
    view.renderReview();
  },
  'agenda.item_state': applyAgendaChange,
  done({ segments }) {
    // The transcript is saved and the meeting moved on to processing.
    ready = false;
    saved = true;
    live.status = 'processing';
    live.hasTranscript = true;
    live.segments = segments; // exactly what the backend saved
    renderTranscript();
    setPartial('');
    say('Transcript saved. You can move on to the minutes.');
    view.render();
    view.onSaved(); // the last sentences may not have been checked live
  },
  error({ message }) {
    ready = false;
    resetLevel('Connection error');
    say(message);
    // The status line is easy to miss when the session ends a second after it started.
    showError(`Recording stopped: ${message}`);
  },
};

function start() {
  if (!live.meetingId || socket || saved) return;
  ready = paused = stopping = pausePending = false;
  hideError();
  resetLevel('...');
  live.segments = [];
  renderTranscript();
  setPartial('');
  $('start-recording').disabled = true;
  say('Connecting…');

  let ended = false; // done or error arrived: the close that follows is expected
  let wentLive = false;
  socket = connectLive(live.meetingId, {
    onOpen() {
      say('Connected to the backend — opening the ElevenLabs session…');
      renderRecorder();
    },
    onEvent(type, data) {
      if (type === 'ready') wentLive = true;
      if (type === 'done' || type === 'error') ended = true;
      EVENTS[type]?.(data);
      if (type !== 'level') renderRecorder();
    },
    onError(message) {
      ended = true;
      ready = false;
      resetLevel('Connection error');
      say(message);
      renderRecorder();
    },
    onClose() {
      socket = null;
      ready = paused = stopping = pausePending = false;
      // An unfinished run puts the meeting back to "ready" on the backend.
      if (wentLive && !saved) live.status = 'ready';
      view.render();
      resetLevel('Microphone stopped');
      if (!ended) say('The connection closed before the transcript was saved.');
    },
  });
  view.render();
}

// `handlers`: render (whole page), renderReview (Captured tab + transcript tags), onSaved.
export function initRecorder(handlers) {
  view = handlers;
  $('start-recording').addEventListener('click', start);
  $('pause').addEventListener('click', () => {
    if (!socket?.open || !ready || stopping || pausePending) return;
    pausePending = true;
    socket.send(paused ? 'resume' : 'pause');
    renderRecorder();
  });
  $('stop-recording').addEventListener('click', () => {
    if (!socket?.open || !ready || stopping) return;
    stopping = true;
    socket.send('stop');
    say('Stopping and processing the last part…');
    renderRecorder();
  });
}
