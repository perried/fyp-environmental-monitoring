'use strict';
// All records, including sample fixtures, now use the same database-backed UI.
const sources = ['live.js?v=20261120-no-devices'];
function loadScript(index) {
  if (index === sources.length) return;
  const script = document.createElement('script');
  script.src = sources[index];
  script.onload = () => loadScript(index + 1);
  script.onerror = () => { document.querySelector('h1').textContent = 'Dashboard could not load. Please refresh.'; };
  document.head.appendChild(script);
}
loadScript(0);
