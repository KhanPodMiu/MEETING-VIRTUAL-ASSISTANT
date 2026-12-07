// What the live page knows, shared by its panels. Only the backend changes these values; the
// panels read them and draw.
import { meetingIdFromUrl } from '../../core/dom.js';

export const live = {
  meetingId: meetingIdFromUrl(),
  status: null, // the meeting status, as last seen
  language: null,
  segments: [], // committed sentences, oldest first
  extractions: new Map(), // by id, in the order the backend created them; the backend merges, the UI never dedupes
  conflicts: new Map(), // by id; the user picks a value, never the UI
  agenda: [],
  hasTranscript: false, // the backend saved the transcript (the recording is over)
};

export const segmentsById = () => new Map(live.segments.map((segment) => [segment.id, segment]));
