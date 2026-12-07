// Transcript / Agenda / Captured tabs. Every panel is rendered all the time; this only shows one.
import { $ } from '../../core/dom.js';

const TABS = ['transcript', 'agenda', 'captured'];

function selectTab(name, focus = false) {
  for (const tab of TABS) {
    const selected = tab === name;
    $(`tab-${tab}`).setAttribute('aria-selected', String(selected));
    $(`tab-${tab}`).tabIndex = selected ? 0 : -1;
    $(`panel-${tab}`).hidden = !selected;
  }
  if (focus) $(`tab-${name}`).focus();
}

export function initTabs() {
  for (const [index, tab] of TABS.entries()) {
    $(`tab-${tab}`).addEventListener('click', () => selectTab(tab));
    $(`tab-${tab}`).addEventListener('keydown', (event) => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
      if (step) selectTab(TABS[(index + step + TABS.length) % TABS.length], true);
    });
  }
}
