// Public Pages only. Keep the data boundary here, separate from the viewer.
(() => {
  'use strict';
  const pages = [
    '/motionlab/',
    '/motionlab/compare-glb-animations.html',
    '/motionlab/annotate-3d-poses.html',
    '/motionlab/review-animation-revisions.html',
    '/motionlab/api.html'
  ];
  const initial = location.pathname === '/motionlab/index.html' ? pages[0] : location.pathname;
  if (location.origin !== 'https://pbuda.github.io' || !pages.includes(initial) ||
      navigator.webdriver || navigator.doNotTrack === '1' || navigator.globalPrivacyControl) return;

  function count(path, event = true) {
    const url = new URL('https://pbuda.goatcounter.com/count');
    url.searchParams.set('p', path);
    if (event) url.searchParams.set('e', '1');
    // Never pass query strings, hashes, titles, review data or raw referrers.
    if (!event && !current && document.referrer) {
      try {
        const host = new URL(document.referrer).hostname;
        if (['github.com','www.google.com','www.google.pl','www.bing.com','duckduckgo.com'].includes(host))
          url.searchParams.set('r', 'https://' + host + '/');
      } catch { /* no referrer */ }
    }
    // GoatCounter allows CORS. Browsers reject no-cors with redirect: error.
    fetch(url, {mode:'cors', credentials:'omit', referrerPolicy:'no-referrer',
      cache:'no-store', redirect:'error', keepalive:true}).catch(()=>{});
  }

  let current;
  const methods = new Set();
  function visit(path) {
    if (current === path) return;
    count(path, false);
    current = path;
  }
  visit(initial);
  document.getElementById('robot').addEventListener('motionlab:ready', e => {
    for (const id of Object.keys(e.detail.capabilities().methods)) methods.add(id);
    count('viewer-ready');
  }, {once:true});
  document.addEventListener('click', e => {
    const link = e.target.closest('a');
    if (link?.href === 'https://github.com/pbuda/motionlab') count('open-github');
    if (link?.href === 'https://github.com/pbuda/motionlab#use-from-another-project') count('open-install');
  });
  window.motionLabUsage = Object.freeze({
    lesson(index, complete = false) {
      if (!Number.isInteger(index) || index < 0 || index >= pages.length - 1) return;
      if (!complete) visit(pages[index]);
      count('lesson-' + (index + 1) + (complete ? '-complete' : '-start'));
    },
    request(method, ok) {
      count('api-' + (methods.has(method) ? method : 'unknown') + (ok ? '-ok' : '-error'));
    }
  });
})();
