// Display formats. "—" stands for a value the backend did not send; nothing is guessed.

// Seconds from the meeting start (pauses excluded) as m:ss.
export function formatTime(seconds) {
  if (typeof seconds !== 'number') return '—';
  const whole = Math.floor(seconds);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, '0')}`;
}

// "2026-10-30" -> "30/10"; split instead of Date so no time zone can shift the day.
export function formatDeadline(deadline) {
  const [, month, day] = deadline.split('-');
  return `${day}/${month}`;
}

const sizeFormat = new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 });
export function formatSize(bytes) {
  if (bytes < 1024) return '< 1 KB';
  if (bytes < 1024 * 1024) return `${sizeFormat.format(Math.ceil(bytes / 1024))} KB`;
  return `${sizeFormat.format(bytes / (1024 * 1024))} MB`;
}
