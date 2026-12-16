// One slide with its interactive objects. Rust calls `stage`, the page answers through `ipc`.
// Objects run in iframes and talk to the page with messages, see bridge.js
const cover = document.getElementById('cover'), mark = document.getElementById('mark');
let frames = [], active = 0, waiting = 0, current = null;
let early = []; // steps that were asked for before the page has loaded
const tell = (event, data) => window.ipc.postMessage(JSON.stringify({ event, id: current?.id, ...data }));
const send = (frame, command) => frame.contentWindow.postMessage({ stage: command }, '*');

// The layout of the HTML does not depend on the screen, only the finished picture is stretched
function put(frame, { rect, layout }) {
  if (!rect) return;
  const [x, y, w, h] = rect, [width, height] = layout;
  Object.assign(frame.style, { width: width + 'px', height: height + 'px', transform: `translate(${x}px, ${y}px) scale(${w / width}, ${h / height})` });
}
function focusActive() { if (frames[active]) { frames[active].focus(); send(frames[active], 'focus'); } }

// A pixel under the frame tells the program what is in the picture, see mark.rs. Messages may come before the picture
function setMark(state) {
  const value = current.id % 128 * 4 + state;
  mark.style.background = `rgb(${[value >> 6, value >> 3, value].map(v => 16 + 32 * (v & 7))})`;
}
function ready() {
  if (!waiting || --waiting) return; // a page that loads itself again says it once more
  tell('loaded');
  early.splice(0).forEach(stage.step);
}

const stage = window.stage = {
  // slide: { id, last, lang, size: [w, h], background: { x, y }, objects: [{ rect: [x, y, w, h], layout: [w, h] }] }
  load(slide) {
    current = slide; waiting = slide.objects.length; early = [];
    document.documentElement.style.background = ''; cover.hidden = true;
    mark.hidden = !slide.size; mark.style.top = `${slide.size?.[1]}px`; setMark(0);
    if (slide.background) {
      const { x, y } = slide.background, picture = new Image(), { id } = slide;
      waiting++;
      picture.src = `/background/${id}`;
      picture.decode().catch(() => {}).then(() => {
        if (current.id !== id) return;
        document.documentElement.style.background = `url(${picture.src}) ${-x}px ${-y}px no-repeat`;
        ready();
      });
    }
    frames.forEach(f => f.remove());
    document.body.className = '';
    // `embed`: the HTML is on a slide and shows no controls of its own page, `lang`: language of the document
    const query = '?embed' + (slide.lang ? '&lang=' + encodeURIComponent(slide.lang) : '');
    frames = slide.objects.map((object, i) => {
      const f = document.createElement('iframe');
      f.sandbox = 'allow-scripts allow-same-origin'; f.src = `/object/${slide.id}/${i}${query}`;
      put(f, object);
      return document.body.insertBefore(f, cover);
    });
    active = slide.last ? frames.length - 1 : 0;
  },
  paint() {
    document.body.classList.add('painted'); setMark(1); focusActive();
  },
  // The page starts with a copy of the screen and turns into the live HTML gradually. `places` is where
  // LibreOffice has really drawn the previews, see align.rs
  cover(places) {
    const { id } = current;
    frames.forEach((f, i) => put(f, { ...current.objects[i], rect: places[i] }));
    cover.src = `/cover/${id}`;
    cover.decode().catch(() => {}).then(() => {
      if (current.id !== id) return;
      Object.assign(cover.style, { transition: 'none', opacity: 1 });
      cover.hidden = false;
      setMark(2);
    });
  },
  uncover() { Object.assign(cover.style, { transition: '', opacity: 0 }); },
  // The answer is `stepped`, `start` or `end`. Without it the extension thinks that the page hangs
  step(direction) {
    if (waiting) early.push(direction);
    else if (frames[active]) send(frames[active], direction > 0 ? 'next' : 'prev');
  },
};

addEventListener('message', e => {
  const i = frames.findIndex(f => f.contentWindow === e.source), type = e.data?.object;
  if (i < 0) return;
  if (type === 'loaded') {
    if (current.last) send(frames[i], 'last');
    ready();
  } else if (type === 'focus') active = i;
  else if (type === 'exit') tell('exit');
  else if (type === 'end' || type === 'start') {
    // The next object of the slide takes the keys, after the last one it is the turn of the slides
    const next = active + (type === 'end' ? 1 : -1);
    if (frames[next]) { active = next; focusActive(); tell('stepped'); } else tell(type);
  } else if (type === 'stepped') tell('stepped');
});
addEventListener('keydown', e => {
  const direction = { PageDown: 1, ArrowRight: 1, ArrowDown: 1, ' ': 1, Enter: 1, PageUp: -1, ArrowLeft: -1, ArrowUp: -1, Backspace: -1 }[e.key];
  if (direction) stage.step(direction);
  if (e.key === 'Escape') tell('exit');
});
addEventListener('contextmenu', e => e.preventDefault());
tell('ready');
