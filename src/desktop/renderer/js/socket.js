import { BACKEND_URL } from './api.js';

export function connectTranscriptTest(meetingId, handlers) {
  const url = `${BACKEND_URL.replace(/^http/, 'ws')}/ws/meetings/${encodeURIComponent(meetingId)}/live`;

  const socket = new WebSocket(url);

  socket.addEventListener("open", () => {
    handlers.onOpen?.();
  });

  socket.addEventListener("message", (event) => {
    try {
      const message = JSON.parse(event.data);
      handlers.onMessage?.(message);
    } catch {
      handlers.onError?.("Could not read the transcript data.");
    }
  });

  socket.addEventListener("error", () => {
    handlers.onError?.("Could not connect to the WebSocket.");
  });

  socket.addEventListener("close", () => {
    handlers.onClose?.();
  });

  return socket;
}