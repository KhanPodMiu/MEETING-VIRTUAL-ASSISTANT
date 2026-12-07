// The live meeting socket (WS /ws/meetings/{id}/live). Every server message is an envelope
// { type, meeting_id, seq, at, data }; the app sends { type: "pause" | "resume" | "stop" }.
import { BACKEND_URL } from './api.js';

export function connectLive(meetingId, { onOpen, onEvent, onError, onClose }) {
  const url = `${BACKEND_URL.replace(/^http/, 'ws')}/ws/meetings/${encodeURIComponent(meetingId)}/live`;
  const socket = new WebSocket(url);
  socket.addEventListener('open', () => onOpen?.());
  socket.addEventListener('message', (event) => {
    let envelope;
    try {
      envelope = JSON.parse(event.data);
    } catch {
      onError?.('Could not read a message from the backend.');
      return;
    }
    onEvent?.(envelope.type, envelope.data ?? {});
  });
  socket.addEventListener('error', () => onError?.('Could not connect to the live meeting socket.'));
  socket.addEventListener('close', () => onClose?.());
  return {
    get open() {
      return socket.readyState === WebSocket.OPEN;
    },
    send: (type) => socket.send(JSON.stringify({ type })),
  };
}
