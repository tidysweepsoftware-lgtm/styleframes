// The two pages of StyleFrames. Python (styleframes.py, class Api) does the work; this file asks for its state and
// draws it. Every part of a page is drawn again only when its own data changed, so typing and scrolling stay put.
const root = document.getElementById('root');
let api, S, page, scripts = [], open = null, pics = [], errorText = '', timer = 0, ask = 0;

// ---- small helpers ----
function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k in el && k !== 'list') el[k] = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  el.append(...kids.flat(9).filter((x) => x != null && x !== false));
  return el;
}
const ICONS = {
  text: 'M5 4h14M5 9h14M5 14h14M5 19h8', frame: 'M4 5h16v14H4zM4 15l4.5-4 4 3.5L16 11l4 4', folder: 'M3 7V5h6l2 2h10v12H3z', open: 'M14 4h6v6M20 4l-9 9M18 14v6H4V6h6',
  info: 'M12 11v6M12 7.5v.2M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z', plus: 'M12 5v14M5 12h14', x: 'M6 6l12 12M18 6L6 18', copy: 'M9 9h11v11H9zM15 5H4v11', down: 'M12 4v11M7 11l5 5 5-5M5 20h14', stop: 'M7 7h10v10H7z', again: 'M20 11a8 8 0 1 0-2.3 6M20 5v6h-6',
};
function icon(name) {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true');
  const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  for (const [k, v] of Object.entries({ d: ICONS[name], fill: 'none', stroke: 'currentColor', 'stroke-width': 1.8, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' })) p.setAttribute(k, v);
  s.append(p); return s;
}
const btn = (label, ic, onclick, cls = '', more = {}) => h('button', { className: `btn ${cls}`, type: 'button', onclick, ...more }, ic && icon(ic), label);
const iconBtn = (label, ic, onclick) => h('button', { className: 'iconb', type: 'button', title: label, 'aria-label': label, onclick }, icon(ic));
// A part of the page: part('name', data, draw) draws it only when the data is new.
const parts = {};
function part(name, data, draw) {
  const el = document.getElementById(name);
  if (!el) return;
  const key = JSON.stringify(data);
  if (el.firstChild && parts[name] === key) return;
  parts[name] = key;
  const top = el.scrollTop;
  el.replaceChildren(...[draw()].flat(9).filter(Boolean));
  el.scrollTop = top;
}
let toastTimer;
function toast(text) {
  document.querySelector('.toast')?.remove();
  document.body.append(h('div', { className: 'toast', role: 'status' }, text));
  clearTimeout(toastTimer); toastTimer = setTimeout(() => document.querySelector('.toast')?.remove(), 2600);
}

// ---- asking Python ----
async function call(name, ...args) {
  try { take(await api[name](...args)); } catch (e) { errorText = String(e?.message || e); draw(); }
}
function take(r) {
  if (!r) return;
  if (r.error) { errorText = r.error; draw(); return; }
  if (!r.s) return;
  const before = S; S = r; errorText = '';
  if (!before || before.changed !== S.changed || before.s.scripts_out !== S.s.scripts_out) loadScripts();
  if (before && before.run !== S.run) pics = [];
  if (pics.length < S.pics) loadPics();
  draw();
  // Watch closely while something runs; nothing is asked when the app is idle.
  clearTimeout(timer);
  if (S.jobs.scripts || S.jobs.frames) timer = setTimeout(watch, 450);
}
async function watch() {
  const n = ++ask;
  try { const r = await api.state(); if (n === ask) { const e = errorText; take(r); if (e) { errorText = e; draw(); } } } catch { timer = setTimeout(watch, 1500); }
}
async function loadScripts() {
  const folder = S.s.scripts_out;
  const list = await api.scripts();
  if (folder !== S.s.scripts_out) return;
  const fresh = scripts.length ? list.find((x) => !scripts.some((y) => y.path === x.path)) : null;
  scripts = list;
  const show = fresh || list.find((x) => x.path === open?.path) || list[0];
  if (!show) { open = null; draw(); } else if (!open || open.path !== show.path || open.at !== show.at) choose(show.path); else draw();
}
async function choose(path) {
  const s = await api.script(path);
  if (s) { open = s; delete parts.reader; } else { scripts = scripts.filter((x) => x.path !== path); toast('That file is no longer there'); }
  draw();
}
let loadingPics = false;
async function loadPics() {
  if (loadingPics) return;
  loadingPics = true;
  try {
    while (pics.length < S.pics) {
      const run = S.run, r = await api.pics(run, pics.length);
      if (r.run !== run || run !== S.run || !r.pics.length) break;
      pics.push(...r.pics); draw();
    }
  } finally { loadingPics = false; }
}
async function sendLinks(id, name) {
  const box = document.getElementById(id), text = box.value;
  const r = await api[name](text).catch((e) => ({ error: String(e) }));
  if (!r.error) box.value = '';
  take(r);
}
const enterSends = (fn) => (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); fn(); } };
function go(name) { page = name; parts.view = null; draw(); call('set', { page: name }); }
function copyText(text) {
  const t = h('textarea', { value: text, style: 'position:fixed;left:-999px' });
  document.body.append(t); t.select(); const ok = document.execCommand('copy'); t.remove(); return ok;
}

// ---- the window ----
const PAGES = [['scripts', 'Scripts', 'text'], ['frames', 'Screenshots', 'frame']];
function shell() {
  root.replaceChildren(h('div', { className: 'app' },
    h('div', { className: 'topbar' },
      h('div', { className: 'capsule epcap brandcap' }, h('img', { className: 'mark', src: 'icon.png', alt: '' }), h('div', { className: 'tt' }, h('b', null, 'StyleFrames'), h('span', null, 'For StoryForge'))),
      h('nav', { className: 'capsule stepnav', id: 'nav' }),
      h('div', { className: 'capsule tools' }, iconBtn('About StyleFrames', 'info', about))),
    h('div', { id: 'error' }), h('div', { className: 'view', id: 'view' }), h('div', { className: 'jobs', id: 'jobs' }),
    h('div', { className: 'foot' }, `StyleFrames ${S.version}`, h('span', { className: 'sp' }), 'by TidySweep Software')));
}
function draw() {
  if (!S) return;
  if (!root.firstChild) shell();
  part('nav', page, () => PAGES.map(([id, label, ic]) => h('button', { className: `stepb ${page === id ? 'on' : ''}`, type: 'button', 'aria-current': page === id ? 'page' : null, onclick: () => go(id) }, icon(ic), label)));
  part('error', [errorText, S.ffmpeg], () => {
    const text = errorText || (S.ffmpeg ? '' : 'FFmpeg was not found. Put ffmpeg.exe next to StyleFrames.exe, then start StyleFrames again.');
    return text ? h('div', { className: 'errbar row', role: 'alert' }, h('span', { className: 'sp' }, text), errorText && iconBtn('Close', 'x', () => { errorText = ''; draw(); })) : h('i', { hidden: true });
  });
  part('view', page, () => (page === 'scripts' ? scriptsPage() : framesPage()));
  if (page === 'scripts') drawScripts(); else drawFrames();
  part('jobs', S.jobs, () => ['scripts', 'frames'].filter((k) => S.jobs[k]).map((k) => {
    const j = S.jobs[k], p = j.pct == null ? null : Math.round(j.pct);
    return h('div', { className: 'capsule job' },
      h('button', { className: 'jobgo', type: 'button', title: 'Open the page of this job', onclick: () => go(k) },
        h('span', { className: `ring ${p == null ? 'wait' : ''}`, style: `--p:${p ?? 25}` }, p != null && h('b', null, String(p))),
        h('span', { className: 'jt' }, h('b', null, j.title), h('span', null, j.stopping ? 'Stopping' : j.sub || 'Starting'))),
      btn('Stop', 'stop', () => call('stop', k), 'danger', { disabled: j.stopping }));
  }));
}
function about() {
  const close = () => bg.remove();
  const bg = h('div', { className: 'modal-bg', onclick: (e) => e.target === bg && close(), onkeydown: (e) => e.key === 'Escape' && close() },
    h('div', { className: 'modal', role: 'dialog', 'aria-label': 'About StyleFrames' }, h('h2', null, `StyleFrames ${S.version}`), h('div', { className: 'mute' }, 'by TidySweep Software'),
      h('p', null, 'Saves what is said in a video as text, for story ideas, and one clear picture of every different scene, for training a drawing style.'),
      h('p', null, 'Only use videos you have the right to use. A script belongs to the person who made the video: take ideas from it, not its words.'),
      h('p', null, 'StyleFrames is free and open source, under the Apache License 2.0.'),
      h('p', { className: 'mute small' }, 'Support: tidysweepsoftware@gmail.com. Uses FFmpeg (ffmpeg.org) under the GNU GPL v3; build and source: gyan.dev/ffmpeg. Copyright © 2026 TidySweep Software.'),
      h('div', { className: 'row' }, h('span', { className: 'sp' }), btn('Source code', 'open', () => api.open_web('source')), btn('Website', 'open', () => api.open_web()), btn('Close', null, close, 'pri', { id: 'closeabout' }))));
  document.body.append(bg); document.getElementById('closeabout').focus();
}
const folderRow = (key, label) => h('div', { className: 'folder' }, h('div', { className: 'where' }, h('span', null, label), h('b', { title: S.s[key] }, S.s[key])),
  btn('Select folder', 'folder', () => call('select_folder', key)), btn('Open', 'open', () => call('open_folder', key)));
const said = (k) => (S.said[k] && !S.jobs[k] ? h('div', { className: `said ${S.said[k].bad ? 'bad' : ''}`, role: 'status' }, S.said[k].text) : null);

// ---- page 1: scripts ----
function scriptsPage() {
  const send = () => sendLinks('slinks', 'get_scripts');
  return h('div', { className: 'cols' },
    h('div', { className: 'card' },
      h('div', { className: 'sec' },
        S.canDownload && h('div', { className: 'ask' },
          h('textarea', { className: 'in', id: 'slinks', spellcheck: false, 'aria-label': 'Video links', placeholder: 'Paste the links of one or more videos', onkeydown: enterSends(send) }),
          h('div', { className: 'side' }, btn('Get scripts', 'down', send, 'pri'), btn('Video file', 'plus', () => call('scripts_from_files'), '', { title: 'Write down the speech of a video on this PC', disabled: !S.canListen }))),
        !S.canDownload && btn('Add video files', 'plus', () => call('scripts_from_files'), 'pri', { disabled: !S.canListen }),
        !S.canListen && h('div', { className: 'hint' }, "Videos without captions and video files need the narrator voices from StoryForge's Setup."),
        h('div', { id: 'sfolder' }), h('div', { id: 'ssaid' })),
      h('div', { className: 'sec head' }, h('div', { className: 'sect', id: 'shead' })),
      h('div', { className: 'scroll', id: 'slist' })),
    h('div', { className: 'card reader', id: 'reader' }));
}
const facts = (s) => [s.channel, s.length, s.words && `${s.words} words`, s.views && `${s.views} views`].filter(Boolean).join(' · ');
function drawScripts() {
  part('sfolder', S.s.scripts_out, () => folderRow('scripts_out', 'Scripts are saved in'));
  part('ssaid', [S.said.scripts, !!S.jobs.scripts], () => said('scripts') || h('i', { hidden: true }));
  part('shead', scripts.length, () => [h('b', null, 'Your scripts'), h('span', { className: 'count' }, String(scripts.length))]);
  part('slist', [S.queue, scripts, open?.path], () => {
    const rows = S.queue.map((q) => h('div', { className: `item line ${q.state === 'failed' ? 'failed' : ''}` }, q.state === 'working' && h('span', { className: 'spin' }),
      h('div', { className: 't' }, h('b', { title: q.link }, q.title), h('div', { className: 'm' }, q.note)),
      q.state === 'failed' && !q.file && btn('Try again', 'again', () => call('get_scripts', q.link)),
      q.state !== 'working' && iconBtn('Remove from the list', 'x', () => call('forget', q.id))));
    const list = scripts.map((s) => h('button', { className: `item ${open?.path === s.path ? 'on' : ''}`, type: 'button', 'aria-pressed': String(open?.path === s.path), onclick: () => choose(s.path) },
      h('b', null, s.title), h('div', { className: 'm' }, facts(s)), h('div', { className: 's' }, s.start)));
    return rows.length || list.length ? [rows, list] : h('div', { className: 'empty' }, h('b', null, 'No scripts in this folder yet'),
      h('p', null, 'Paste a link to a story video that did well. Its script is saved here as a text file, ready to read or to paste into StoryForge.'));
  });
  part('reader', [open?.path, open?.at], () => {
    if (!open) return h('div', { className: 'empty' }, h('b', null, 'Nothing to read yet'), h('p', null, 'The script you choose opens here.'));
    const s = open, link = /^https?:/.test(s.link);
    return [h('div', { className: 'sec' }, h('h2', null, s.title), h('div', { className: 'm' }, [facts(s), s.date, s.from && `from ${s.from}`].filter(Boolean).join(' · '))),
      h('div', { className: 'scroll', tabIndex: 0 }, s.text.split(/\n\n+/).map((p) => h('p', null, p))),
      h('div', { className: 'sec' }, h('div', { className: 'acts' },
        btn('Copy for StoryForge', 'copy', () => toast(copyText(s.text) ? 'Copied. In StoryForge, paste it under "Build a new story from a video"' : 'Could not copy. Open the file instead'), 'pri'),
        S.canDownload && link && btn('Screenshots', 'frame', () => { go('frames'); document.getElementById('vlinks').value = s.link; document.getElementById('vlinks').focus(); }, '', { title: 'Take this video to the Screenshots page' }),
        btn('Open', 'open', () => api.open_script(s.path), '', { title: 'Open the text file' })))];
  });
}

// ---- page 2: screenshots ----
function framesPage() {
  const send = () => sendLinks('vlinks', 'download');
  return h('div', { className: 'cols shots' },
    h('div', { className: 'card' },
      h('div', { className: 'sec' },
        S.canDownload && h('div', { className: 'ask one' }, h('textarea', { className: 'in', id: 'vlinks', rows: 1, spellcheck: false, 'aria-label': 'Video links', placeholder: 'Paste video links to download, or add videos from this PC', onkeydown: enterSends(send) }),
          h('div', { className: 'side' }, h('span', { id: 'dlbtn' }))),
        S.canDownload && h('div', { id: 'dfolder' }), h('div', { id: 'fsaid' })),
      h('div', { className: 'sec head' }, h('div', { className: 'sect', id: 'vhead' })),
      h('div', { className: 'scroll' }, h('div', { id: 'vlist' }), h('div', { id: 'pics' }))),
    h('div', { className: 'card' },
      h('div', { className: 'sec', style: 'padding-top:6px' }, h('div', { id: 'ofolder', className: 'tall' })),
      h('div', { className: 'scroll', id: 'fset' }),
      h('div', { className: 'sec go', id: 'gobtn' })));
}
function drawFrames() {
  const busy = !!S.jobs.frames;
  part('dlbtn', busy, () => btn('Download', 'down', () => sendLinks('vlinks', 'download'), '', { disabled: busy }));
  part('dfolder', S.s.dl_out, () => folderRow('dl_out', 'Downloaded videos go to'));
  part('fsaid', [S.said.frames, busy], () => said('frames') || h('i', { hidden: true }));
  part('vhead', [S.videos.length, busy], () => [h('b', null, 'Videos'), h('span', { className: 'count' }, String(S.videos.length)), h('span', { className: 'sp' }),
    S.videos.length > 1 && btn('Clear', null, () => call('clear_videos'), 'linkish', { disabled: busy }), btn('Add a folder', 'folder', () => call('add_video_folder')), btn('Add videos', 'plus', () => call('add_videos'))]);
  part('vlist', [S.videos, busy], () => (S.videos.length ? S.videos.map((v) => h('div', { className: `item line ${v.state === 'failed' ? 'failed' : ''}` }, v.state === 'working' && h('span', { className: 'spin' }),
    h('div', { className: 't' }, h('b', { title: v.path }, v.name), h('div', { className: 'm' }, [v.length, v.status].filter(Boolean).join(' · '))),
    !busy && iconBtn('Remove from the list', 'x', () => call('remove_video', v.path))))
    : h('div', { className: 'empty' }, h('b', null, 'No videos yet'), h('p', null, 'Add videos from this PC or download them from a link. StyleFrames saves one clear picture of every different scene.'))));
  // New pictures are added at the end; the ones already shown are not drawn again.
  const box = document.getElementById('pics');
  if (box.dataset.run !== String(S.run) || (box.firstChild && box.lastChild.childElementCount > pics.length)) { box.replaceChildren(); box.dataset.run = S.run; }
  if (pics.length) {
    if (!box.firstChild) box.append(h('div', { className: 'sect', style: 'margin:10px 0 8px' }, h('b', null, 'Pictures'), h('span', { className: 'count' })), h('div', { className: 'pics' }));
    const grid = box.lastChild;
    for (const p of pics.slice(grid.childElementCount)) grid.append(h('button', { className: 'pic', type: 'button', title: 'Open the picture', onclick: () => api.open_pic(p.path) }, h('img', { src: p.img, alt: `Scene at ${p.at}`, loading: 'lazy' }), h('span', null, p.at)));
    box.querySelector('.count').textContent = pics.length;
  }
  part('ofolder', S.s.out, () => folderRow('out', 'Pictures are saved in'));
  // The settings are drawn once: typing in a number must not be interrupted by the next state.
  part('fset', 'once', settings);
  part('gobtn', [busy, S.videos.length > 0, S.ffmpeg], () => btn('Make screenshots', 'frame', () => call('start'), 'pri big', { disabled: busy || !S.videos.length || !S.ffmpeg }));
}
function settings() {
  const field = (label, control, tip, wide) => h('label', { className: `fld ${wide ? 'wide' : ''}`, title: tip }, h('span', null, label), control);
  const num = (key, label, lo, hi, tip) => field(label, h('input', { className: 'in', type: 'number', min: lo, max: hi, value: S.s[key], onchange: async (e) => { const el = e.target; await call('set', { [key]: el.value }); el.value = S.s[key]; } }), tip);
  const seg = (key, label, values, tip) => {
    const row = h('div', { className: 'seg', role: 'group', 'aria-label': label });
    const paint = () => row.replaceChildren(...values.map((v) => h('button', { type: 'button', className: S.s[key] === v ? 'on' : '', 'aria-pressed': String(S.s[key] === v), onclick: async () => { await call('set', { [key]: v }); paint(); } }, v)));
    paint();
    return h('div', { className: 'fld wide', title: tip }, h('span', null, label), row);
  };
  const tick = (key, label) => h('label', { className: 'tick' }, h('input', { type: 'checkbox', checked: S.s[key], onchange: (e) => call('set', { [key]: e.target.checked }) }), label);
  return [h('div', { className: 'fields' },
    seg('mode', 'Scan', ['Fast', 'Thorough'], 'Fast takes a few minutes for an hour of video. Thorough looks at one frame every second: slower, and it finds short scenes too.'),
    seg('change', 'Scene change', ['Low', 'Normal', 'High'], 'How different a frame must look to count as a new scene. Low: more pictures, some alike. High: fewer, very different pictures.'),
    seg('size', 'Longest side', ['Original', '1024', '1280', '1536', '2048'], '1024 is a good size for training a style.'),
    seg('fmt', 'Format', ['JPG', 'PNG'], 'JPG: small files, top quality. PNG: nothing lost, much bigger files.'),
    num('max', 'Most pictures per video', 1, 5000, 'If a video has more different scenes, an even spread of them is kept.'),
    num('gap', 'Seconds between', 0, 600, 'At least this many seconds between two saved pictures.'),
    num('skip_start', 'Skip first seconds', 0, 3600, 'Intros and logos at the start are skipped.'),
    num('skip_end', 'Skip last seconds', 0, 3600, 'End screens are skipped.'),
    num('subs', 'Cut subtitles, %', 0, 45, 'Cuts this much off the bottom of every picture. 0 keeps the whole picture.'),
    h('div', { className: 'ticks' }, tick('bars', 'Cut black bars'), tick('per_video', 'Folder per video')))];
}

async function begin() {
  api = window.pywebview.api;
  const r = await api.state();
  page = r.s.page; take(r);
}
if (window.pywebview?.api?.state) begin(); else window.addEventListener('pywebviewready', begin);
