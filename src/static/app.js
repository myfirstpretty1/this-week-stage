/* 이번 주 무대 — 커튼 인터랙션(막 열기) · 공유 · 캘린더 외 보조 동작.
   링크는 모두 실제 <a href="/show/...">로 먼저 동작하고(JS 없이도 상세 페이지),
   JS가 있으면 같은 페이지 위에서 커튼이 열리며 상세가 펼쳐진다. */
(function () {
  'use strict';

  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ---------------------------------------------------------------- direct show page intro */
  var pageVeil = document.querySelector('.page-veil');
  if (pageVeil && !reduceMotion) {
    pageVeil.classList.add('js-on');
    requestAnimationFrame(function () {
      requestAnimationFrame(function () { pageVeil.classList.add('is-revealed'); });
    });
    window.setTimeout(function () {
      pageVeil.classList.remove('js-on');
    }, 1250);
  }

  /* ---------------------------------------------------------------- curtain overlay */
  var curtain = document.getElementById('curtain');
  if (!curtain) return;
  var content = document.getElementById('curtain-content');
  var closeBtn = curtain.querySelector('.curtain-close');
  var lastFocus = null;
  var cache = {};
  var isOpen = false;
  var timers = [];

  function clearTimers() {
    timers.forEach(function (t) { window.clearTimeout(t); });
    timers = [];
  }
  function later(fn, ms) { timers.push(window.setTimeout(fn, ms)); }

  function fetchShow(url) {
    if (cache[url]) return Promise.resolve(cache[url]);
    return fetch(url, { headers: { 'X-Requested-With': 'curtain' } })
      .then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.text();
      })
      .then(function (html) {
        var doc = new DOMParser().parseFromString(html, 'text/html');
        var sheet = doc.querySelector('#stage-sheet');
        if (!sheet) throw new Error('no stage sheet');
        cache[url] = sheet.innerHTML;
        return cache[url];
      });
  }

  function openShow(url, push) {
    if (!url) return;
    if (reduceMotion) { window.location.href = url; return; }
    lastFocus = document.activeElement;
    clearTimers();
    if (push !== false) {
      try { history.pushState({ curtain: true }, '', url); } catch (e) { /* ignore */ }
    }
    content.innerHTML = '<div class="wrap" style="padding-top:60px;font-family:var(--mono);font-size:12px;color:var(--ink-2)">프로그램을 펼치는 중…</div>';
    curtain.classList.add('is-armed');
    curtain.setAttribute('aria-hidden', 'false');
    document.body.classList.add('curtain-lock');
    requestAnimationFrame(function () {
      requestAnimationFrame(function () {
        curtain.classList.add('is-open');
      });
    });
    fetchShow(url).then(function (html) {
      content.innerHTML = html;
      var h = content.querySelector('h1, h2');
      curtain.classList.remove('is-revealed');
      // veil closed during load → open
      later(function () { curtain.classList.add('is-revealed'); }, 60);
      if (closeBtn) closeBtn.focus({ preventScroll: true });
      if (h) h.setAttribute('tabindex', '-1');
      isOpen = true;
    }).catch(function () {
      window.location.href = url;
    });
  }

  function closeShow(immediate) {
    if (!isOpen && !curtain.classList.contains('is-armed')) return;
    isOpen = false;
    clearTimers();
    if (immediate || reduceMotion) {
      curtain.classList.remove('is-open', 'is-revealed', 'is-armed');
      curtain.setAttribute('aria-hidden', 'true');
      document.body.classList.remove('curtain-lock');
      content.innerHTML = '';
      if (lastFocus && lastFocus.focus) lastFocus.focus();
      return;
    }
    curtain.classList.remove('is-revealed');
    later(function () { curtain.classList.remove('is-open'); }, 320);
    later(function () {
      curtain.classList.remove('is-armed');
      curtain.setAttribute('aria-hidden', 'true');
      document.body.classList.remove('curtain-lock');
      content.innerHTML = '';
      if (lastFocus && lastFocus.focus) lastFocus.focus();
    }, 900);
  }

  document.addEventListener('click', function (e) {
    // external GenRank links inside tickets must stay normal links
    if (e.target.closest && e.target.closest('a.gen-link, a[target="_blank"]')) return;

    var ticket = e.target.closest ? e.target.closest('.js-ticket') : null;
    if (ticket) {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button === 1) return;
      var url = ticket.getAttribute('data-href');
      if (!url) return;
      e.preventDefault();
      openShow(url, true);
      return;
    }
    if (e.target.closest && e.target.closest('#curtain-close')) {
      e.preventDefault();
      if (history.state && history.state.curtain) {
        history.back();
      } else {
        closeShow(false);
      }
      return;
    }
    var share = e.target.closest ? e.target.closest('.js-share') : null;
    if (share) {
      e.preventDefault();
      var urlToShare = share.getAttribute('data-url') || window.location.href;
      var title = share.getAttribute('data-title') || document.title;
      var status = share.parentElement ? share.parentElement.querySelector('.share-status') : null;
      function say(msg) { if (status) status.textContent = msg; }
      if (navigator.share) {
        navigator.share({ title: title, url: urlToShare }).then(function () { say('공유 창을 열었습니다.'); }).catch(function () {});
      } else if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(urlToShare).then(function () { say('공연 링크를 복사했습니다.'); }).catch(function () { say('주소창의 주소를 복사해 주세요.'); });
      } else {
        say('주소창의 주소를 복사해 주세요.');
      }
    }
  });

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && curtain.classList.contains('is-armed')) {
      if (history.state && history.state.curtain) { history.back(); } else { closeShow(false); }
    }
    if (e.key === 'Tab' && curtain.classList.contains('is-armed')) {
      var focusables = curtain.querySelectorAll('a[href], button, [tabindex]:not([tabindex="-1"])');
      if (!focusables.length) return;
      var first = focusables[0];
      var last = focusables[focusables.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });

  window.addEventListener('popstate', function () {
    if (curtain.classList.contains('is-armed')) {
      closeShow(false);
    }
  });

  // back button inside an overlay page (if any)
  if (closeBtn) { closeBtn.setAttribute('type', 'button'); }
})();
