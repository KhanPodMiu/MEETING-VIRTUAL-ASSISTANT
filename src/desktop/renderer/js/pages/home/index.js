// Home: describe a new meeting, add documents, generate and confirm its agenda, then start it.
// Everything stays in memory until "Generate agenda" creates the meeting on the backend.
import { api, ApiError } from '../../core/api.js';
import { $ } from '../../core/dom.js';
import { setCrumb, setMeeting } from '../../components/shell.js';
import { agendaPayload, initAgendaEditor, isMinutesValid, renderDropped, renderRows, renderSummary } from './agenda-editor.js';
import { forgetUploads, initFiles, renderFiles, uploadFiles } from './files.js';
import { plannedPoints, renderPoints } from './points.js';

const page = {
  meeting: null,
  agenda: null, // { items, dropped, duration, confirmed, edited } or null
  loading: false,
  confirming: false,
};
let errorMessage = '';
let language = 'vi';
let previousMeetings = [];

const byOrder = (a, b) => (a.order ?? 0) - (b.order ?? 0);

function render() {
  const { meeting, agenda, loading } = page;
  $('error').hidden = !errorMessage;
  $('error').textContent = errorMessage;

  // Once the meeting exists on the backend its details are fixed (there is no API to edit them).
  for (const id of ['topic', 'duration']) $(id).disabled = !!meeting;
  $('previous').disabled = !!meeting || previousMeetings.length === 0;
  for (const btn of $('language').children) {
    btn.disabled = !!meeting;
    btn.setAttribute('aria-pressed', String(btn.dataset.value === language));
  }
  $('details-locked').hidden = !meeting;
  $('meeting-meta').textContent = meeting ? [meeting.id, meeting.status].join(' · ') : '';
  setCrumb(meeting?.topic || 'New meeting');
  if (meeting) setMeeting(meeting.id);

  // Step 1 is done once there is an agenda, step 2 once it is confirmed; the current step is bold.
  const stage = agenda?.confirmed ? 2 : agenda ? 1 : 0;
  [...$('stepper').children].forEach((li, i) => {
    li.classList.toggle('step--done', i < stage);
    li.classList.toggle('step--current', i === stage);
  });

  renderFiles(loading);
  renderPoints(!!meeting);

  $('generate').disabled = loading || !!agenda;
  $('generate').textContent = loading && !agenda ? 'Generating…' : 'Generate agenda';
  $('agenda-empty').hidden = !!agenda || loading;
  $('agenda-loading').hidden = !!agenda || !loading;
  $('agenda-content').hidden = !agenda;
  $('planned').hidden = !agenda;
  if (!agenda) return;

  const canStart = agenda.confirmed && meeting;
  $('go-during').setAttribute('aria-disabled', String(!canStart));
  if (canStart) $('go-during').href = `/during.html?meeting=${encodeURIComponent(meeting.id)}`;
  else $('go-during').removeAttribute('href');
  renderRows();
  renderDropped();
  renderSummary();
}

function showError(e) {
  if (!(e instanceof ApiError)) {
    errorMessage = `Something went wrong: ${e.message}`;
  } else if (e.code === 'MEETING_NOT_FOUND') {
    // The backend forgot the meeting (its data folder was reset): start over with a new one.
    page.meeting = null;
    page.agenda = null;
    forgetUploads();
    errorMessage = 'The backend no longer has this meeting. Press “Generate agenda” to try again.';
  } else if (e.code === 'BACKEND_UNREACHABLE') {
    errorMessage = 'Cannot reach the backend. Restart DocuMeet if this keeps happening.';
  } else if (e.code === 'REQUEST_TIMEOUT') {
    errorMessage = 'The backend took too long to respond.';
  } else {
    errorMessage = e.message || `Something went wrong (${e.code}).`;
  }
}

// The form's values, or null (with the reason shown) when they are not valid yet.
function readDetails() {
  const topic = $('topic').value.trim();
  const raw = $('duration').value.trim();
  const duration = /^\d+$/.test(raw) ? Number(raw) : NaN;
  if (!topic) return fail('Enter a topic to generate an agenda.');
  if (!isMinutesValid(duration)) return fail('Duration must be a whole number from 1 to 480 minutes.');
  return {
    topic,
    language,
    duration_minutes: duration,
    planned_points: plannedPoints(),
    previous_meeting_id: $('previous').value || null,
  };
}

function fail(message) {
  errorMessage = message;
  render();
  return null;
}

async function generate() {
  if (page.loading) return;
  const details = page.meeting ? {} : readDetails();
  if (!details) return;

  page.loading = true;
  errorMessage = '';
  render();
  try {
    if (!page.meeting) page.meeting = await api.createMeeting(details);
    // The backend reads the documents and finds the topics; the app sends the files as they are.
    await uploadFiles(page.meeting.id);
    const res = await api.generateAgenda(page.meeting.id);
    page.agenda = {
      items: [...(res.items ?? [])].sort(byOrder),
      dropped: res.dropped ?? [],
      duration: res.duration_minutes ?? page.meeting.duration_minutes ?? null,
      confirmed: false,
      edited: false,
    };
  } catch (e) {
    showError(e);
  } finally {
    page.loading = false;
    render();
  }
}

function regenerate() {
  if (page.agenda.edited && !window.confirm('Your edits will be lost. Regenerate the agenda?')) return;
  page.agenda = null;
  generate();
}

// PUT agenda is the user's confirmation; the backend decides the meeting's new status.
async function confirmAgenda() {
  const { agenda } = page;
  page.confirming = true;
  errorMessage = '';
  renderSummary();
  try {
    const res = await api.saveAgenda(page.meeting.id, agendaPayload());
    // Keep the fields the backend does not send back (e.g. source); ids and order come from it.
    agenda.items = [...res.items].sort(byOrder).map((saved, i) => ({ ...agenda.items[i], ...saved }));
    agenda.confirmed = true;
    agenda.edited = false;
    page.meeting = await api.getMeeting(page.meeting.id);
  } catch (e) {
    showError(e);
  } finally {
    page.confirming = false;
    render();
  }
}

function option(value, text) {
  const node = document.createElement('option');
  node.value = value;
  node.textContent = text;
  return node;
}

async function loadPreviousMeetings() {
  const select = $('previous');
  try {
    previousMeetings = (await api.listMeetings('archived')).items ?? [];
    if (!previousMeetings.length) {
      select.replaceChildren(option('', 'No archived meetings yet'));
    } else {
      const dateFormat = { month: 'short', day: 'numeric', year: 'numeric' };
      select.replaceChildren(
        option('', 'None (start fresh)'),
        ...previousMeetings.map((m) =>
          option(m.id, `${m.topic} · ${new Date(m.created_at).toLocaleDateString('en-US', dateFormat)}`),
        ),
      );
    }
  } catch {
    previousMeetings = [];
    select.replaceChildren(option('', 'Unable to load previous meetings'));
  } finally {
    render();
  }
}

$('language').addEventListener('click', (e) => {
  const btn = e.target.closest('button');
  if (!btn || page.meeting) return;
  language = btn.dataset.value;
  render();
});
$('generate').addEventListener('click', generate);
$('regenerate').addEventListener('click', regenerate);
$('confirm').addEventListener('click', confirmAgenda);
$('restart').addEventListener('click', () => location.reload()); // everything is in memory, so a reload starts over

initAgendaEditor(page, render);
initFiles((problems) => {
  errorMessage = problems;
  render();
});
render();
loadPreviousMeetings();
