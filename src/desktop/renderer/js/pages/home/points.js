// The points the host plans to raise, one chip each. Locked once the meeting exists.
import { $ } from '../../core/dom.js';

const points = [];
let adding = false;
let locked = false;

export const plannedPoints = () => [...points];

export function renderPoints(isLocked = locked) {
  locked = isLocked;
  const chips = points.map((text, i) => {
    const chip = document.createElement('span');
    chip.className = 'chip';
    chip.append(text);
    if (!locked) {
      const x = document.createElement('button');
      x.type = 'button';
      x.className = 'chip__remove';
      x.textContent = '×';
      x.setAttribute('aria-label', `Remove point ${text}`);
      x.addEventListener('click', () => {
        points.splice(i, 1);
        renderPoints();
      });
      chip.append(x);
    }
    return chip;
  });

  if (!locked && adding) {
    const input = document.createElement('input');
    input.className = 'chip__input';
    input.setAttribute('aria-label', 'New point');
    // Enter that only commits a Vietnamese IME word (Telex/VNI) must not add the chip.
    input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.isComposing) commit(input);
      if (e.key === 'Escape') {
        adding = false;
        renderPoints();
      }
    });
    input.addEventListener('blur', () => commit(input));
    chips.push(input);
    queueMicrotask(() => input.focus());
  } else if (!locked) {
    const add = document.createElement('button');
    add.type = 'button';
    add.className = 'chip chip--add';
    add.textContent = '+ Add a point';
    add.addEventListener('click', () => {
      adding = true;
      renderPoints();
    });
    chips.push(add);
  }
  $('points').replaceChildren(...chips);
}

function commit(input) {
  if (!adding) return; // blur fires once more after Enter
  adding = false;
  const text = input.value.trim();
  if (text && !points.includes(text)) points.push(text);
  renderPoints();
}
