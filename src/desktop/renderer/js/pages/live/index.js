// The live meeting page: record, watch the transcript, agenda and captured items, ask questions.
// Each panel has its own module; this file loads the data and connects them.
import { api } from '../../core/api.js';
import { $, showError } from '../../core/dom.js';
import { setCrumb } from '../../components/shell.js';
import { renderAgenda } from './agenda.js';
import { initAsk, renderAskControls } from './ask.js';
import { renderCaptured, renderChoices } from './captured.js';
import { initRecorder, isConnecting, renderRecorder } from './recorder.js';
import { live } from './state.js';
import { initTabs } from './tabs.js';
import { followNewestLine, renderTranscript } from './transcript.js';

const LANGUAGE = { vi: 'Vietnamese', en: 'English' };

function render() {
  $('transcript-empty').hidden = live.hasTranscript || live.segments.length > 0 || isConnecting();
  $('agenda-empty').hidden = live.agenda.length > 0;
  $('go-after-box').hidden = !live.hasTranscript;
  $('go-after').href = `/after_meeting.html?meeting=${encodeURIComponent(live.meetingId)}`;
  if (!live.meetingId) showError('Missing meeting ID. Go back to the agenda step.');
  renderRecorder();
}

function renderReview() {
  renderChoices(chooseValue);
  renderCaptured();
  renderTranscript();
}

async function loadExtractions() {
  try {
    const [found, disputes] = await Promise.all([
      api.getExtractions(live.meetingId),
      api.getConflicts(live.meetingId),
    ]);
    // After a page refresh the socket has sent nothing yet: the times come from the stored transcript.
    if (!live.segments.length) {
      live.segments = (await api.getTranscript(live.meetingId)).segments;
      render();
    }
    live.conflicts = new Map(disputes.items.map((conflict) => [conflict.id, conflict]));
    live.extractions = new Map(found.items.map((item) => [item.id, item]));
    renderReview();
  } catch (e) {
    // Before the meeting starts there is nothing to load yet.
    if (e.code !== 'INVALID_MEETING_STATE') showError(`Could not load the captured items: ${e.message}`);
  }
}

async function chooseValue(conflict, value) {
  try {
    live.conflicts.set(conflict.id, await api.resolveConflict(live.meetingId, conflict.id, value));
  } catch (e) {
    showError(`Could not save the choice: ${e.message}`);
    // Someone else may have chosen already: show what the backend has now.
    if (e.code === 'CONFLICT_ALREADY_RESOLVED') {
      live.conflicts = new Map((await api.getConflicts(live.meetingId)).items.map((c) => [c.id, c]));
      renderReview();
    } else {
      renderChoices(chooseValue);
    }
    return;
  }
  // The extraction took the chosen value on the backend; read it back.
  await loadExtractions();
}

async function loadAgenda() {
  try {
    live.agenda = (await api.getAgenda(live.meetingId)).items;
    renderAgenda();
  } catch (e) {
    showError(`Could not load the agenda: ${e.message}`);
  }
}

// The header's title and details come from the backend.
async function loadMeeting() {
  try {
    const m = await api.getMeeting(live.meetingId);
    $('meeting-title').textContent = m.topic;
    setCrumb(m.topic);
    const day = new Date(m.created_at).toLocaleDateString('en-US', { dateStyle: 'full' });
    $('meeting-meta').textContent = [day, LANGUAGE[m.language] ?? m.language, `${m.duration_minutes} min`, m.id].join(' · ');
    live.status = m.status;
    live.language = m.language;
    renderAskControls();
    // After a refresh, bring back what was already captured.
    if (!['draft', 'ready'].includes(m.status)) loadExtractions();
  } catch (e) {
    showError(`${e.code ?? 'ERROR'}: ${e.message}`);
  }
}

initTabs();
initAsk();
initRecorder({ render, renderReview, onSaved: loadExtractions });
followNewestLine();
render();
if (live.meetingId) {
  loadMeeting();
  loadAgenda();
}
