// DOM helpers shared by every page. Text always goes in as text nodes, never as markup.

export const $ = (id) => document.getElementById(id);

// el('p', 'card__meta', 'text', childNode, ...); null/undefined/false children are skipped.
export function el(tag, className, ...children) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  node.append(...children.filter((child) => child != null && child !== false));
  return node;
}

export function button(className, label, onClick) {
  const node = el('button', className, label);
  node.type = 'button';
  if (onClick) node.addEventListener('click', onClick);
  return node;
}

// The ?meeting= id of the current page, or null.
export const meetingIdFromUrl = () => new URLSearchParams(location.search).get('meeting');

export function showError(message) {
  $('error').textContent = message;
  $('error').hidden = false;
}

export const hideError = () => {
  $('error').hidden = true;
};
