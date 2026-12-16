// Runs inside every object before its own scripts and connects `window.viz` to the stage.
// HTML without `window.viz` counts as a single step.
(() => {
  if (window === top) return;
  const say = object => parent.postMessage({ object }, '*');
  const last = () => window.viz.steps.length - 1;
  const steps = () => window.viz && Array.isArray(window.viz.steps) && typeof window.viz.next === 'function';

  function step(direction) {
    const v = window.viz, forward = direction > 0;
    if (!steps() || (forward ? v.t >= last() : v.t <= 0 && !v.playing)) return say(forward ? 'end' : 'start');
    say('stepped');
    forward ? v.next() : v.prev();
  }

  addEventListener('message', e => {
    if (e.source !== parent) return;
    const command = e.data && e.data.stage;
    if (command === 'next') step(1);
    if (command === 'prev') step(-1);
    if (command === 'last' && steps()) window.viz.seek(last());
    if (command === 'focus') window.focus();
  });

  const KEYS = { PageDown: 1, ArrowRight: 1, ArrowDown: 1, ' ': 1, Enter: 1, PageUp: -1, ArrowLeft: -1, ArrowUp: -1, Backspace: -1 };
  addEventListener('keydown', e => {
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    if (e.key === 'Escape') { e.stopImmediatePropagation(); return say('exit'); }
    const direction = KEYS[e.key], own = e.target.closest && e.target.closest('input:not([type=range]), textarea, select, [contenteditable]');
    if (!direction || own || (e.key === ' ' || e.key === 'Enter') && e.target.closest('button, a')) return;
    if (steps() || e.key.startsWith('Page')) { e.preventDefault(); e.stopImmediatePropagation(); step(direction); }
    // Unknown HTML may use the key itself, so the slide changes only if it did not
    else setTimeout(() => { if (!e.defaultPrevented) step(direction); });
  }, true);
  addEventListener('pointerdown', () => say('focus'), true);
  addEventListener('load', () => document.fonts.ready.then(() => say('loaded')));
})();
