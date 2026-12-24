(() => {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const app = $('app');
  const video = $('video');
  const stage = $('stage');
  const spinner = $('spinner');
  const stageTitle = $('stageTitle');
  const stageHint = $('stageHint');
  const stageProgress = $('stageProgress');
  const stageProgressBar = $('stageProgressBar');
  const retryBtn = $('retryBtn');
  const builtinBtn = $('builtinBtn');
  const modeBadge = $('modeBadge');
  const modeBadgeText = $('modeBadgeText');
  const titleEl = $('title');
  const goLiveBtn = $('goLiveBtn');
  const recordingsBtn = $('recordingsBtn');
  const drawer = $('drawer');
  const scrim = $('scrim');
  const closeBtn = $('closeBtn');
  const refreshBtn = $('refreshBtn');
  const recList = $('recList');
  const drawerSub = $('drawerSub');
  const playBtn = $('playBtn');
  const bigPlay = $('bigPlay');
  const muteBtn = $('muteBtn');
  const volume = $('volume');
  const timeline = $('timeline');
  const seek = $('seek');
  const playedEl = $('played');
  const bufferedEl = $('buffered');
  const seekThumb = $('seekThumb');
  const motionHeat = $('motionHeat');
  const moments = $('moments');
  const momentCount = $('momentCount');
  const prevMoment = $('prevMoment');
  const nextMoment = $('nextMoment');
  const clock = $('clock');
  const livePill = $('livePill');
  const viewersEl = $('viewers');
  const speedBtn = $('speedBtn');
  const pipBtn = $('pipBtn');
  const fullscreenBtn = $('fullscreenBtn');
  const fsBtn2 = $('fsBtn2');

  const ICONS = {
    play: playBtn.querySelector('.i-play'),
    pause: playBtn.querySelector('.i-pause'),
    vol: muteBtn.querySelector('.i-vol'),
    muted: muteBtn.querySelector('.i-muted'),
  };

  const state = {
    mode: 'live',
    config: null,
    pc: null,
    whepSession: null,
    generation: 0,
    retryTimer: null,
    recordings: [],
    recordingsLoadedAt: 0,
    recordingsDir: '',
    activeRecording: null,
    activeItem: null,
    drawerOpen: false,
    idleTimer: null,
    scrubbing: false,
    livePlaying: false,
    speedIndex: 1,
    statusTimer: null,
    activeMotion: null,
    motionToken: 0,
    motionPollTimer: null,
  };

  const SPEEDS = [0.5, 1, 1.25, 1.5, 2];
  const IDLE_MS = 2600;
  const PIP_SUPPORTED = Boolean(document.pictureInPictureEnabled)
    && typeof video.requestPictureInPicture === 'function';
  const durationQueue = [];
  let durationsActive = 0;

  // ------------------------------------------------------------- formatting --
  const pad = (n) => String(n).padStart(2, '0');

  function fmtTime(seconds) {
    if (!Number.isFinite(seconds) || seconds < 0) return '0:00';
    const s = Math.floor(seconds % 60);
    const m = Math.floor((seconds / 60) % 60);
    const h = Math.floor(seconds / 3600);
    return h ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`;
  }

  function fmtSize(bytes) {
    if (!Number.isFinite(bytes)) return '';
    const mb = bytes / (1024 * 1024);
    if (mb >= 1024) return `${(mb / 1024).toFixed(1)} GB`;
    if (mb >= 100) return `${Math.round(mb)} MB`;
    return `${mb.toFixed(1)} MB`;
  }

  function dateFromName(name) {
    const m = /^(\d{4})-(\d{2})-(\d{2})_(\d{2})-(\d{2})-(\d{2})/.exec(name);
    if (!m) return null;
    return new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +m[6]);
  }

  function fmtDate(ms, name) {
    const d = dateFromName(name) || new Date(ms);
    return new Intl.DateTimeFormat(undefined, {
      weekday: 'short', day: 'numeric', month: 'short',
      hour: '2-digit', minute: '2-digit',
    }).format(d);
  }

  // ------------------------------------------------------------------ idle ---
  function scheduleIdle() {
    clearTimeout(state.idleTimer);
    if (state.drawerOpen) return;
    if (state.mode === 'live' && !state.livePlaying) return;
    if (state.mode === 'recording' && video.paused) return;
    state.idleTimer = setTimeout(() => {
      if (state.drawerOpen) return;
      if (state.mode === 'live' && !state.livePlaying) return;
      if (state.mode === 'recording' && video.paused) return;
      app.classList.add('is-idle');
    }, IDLE_MS);
  }

  function wake() {
    app.classList.remove('is-idle');
    scheduleIdle();
  }

  // ----------------------------------------------------------------- stage ---
  function showStage(title, hint, isError = false) {
    stage.hidden = false;
    app.classList.add('has-stage');
    stage.classList.toggle('is-error', isError);
    stageTitle.textContent = title;
    stageHint.textContent = hint;
    setStageProgress(null);
    updatePlayUI();
    builtinBtn.hidden = !isError || state.mode !== 'live';
    if (isError && state.config) builtinBtn.href = state.config.live.player;
  }

  function setStageProgress(percent) {
    if (percent == null) {
      stageProgress.hidden = true;
      stageProgressBar.style.width = '0%';
      return;
    }
    stageProgress.hidden = false;
    stageProgressBar.style.width = `${Math.max(2, Math.min(100, percent))}%`;
  }

  function hideStage() {
    stage.hidden = true;
    app.classList.remove('has-stage');
    updatePlayUI();
  }

  const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  // ------------------------------------------------------------------ mode ---
  function setMode(mode) {
    state.mode = mode;
    app.dataset.mode = mode;
    const live = mode === 'live';

    timeline.hidden = live;
    clock.hidden = live;
    playBtn.hidden = live;
    speedBtn.hidden = live;
    livePill.hidden = !live;
    goLiveBtn.hidden = live;
    pipBtn.hidden = !live || !PIP_SUPPORTED;
    if (!live && document.pictureInPictureElement) {
      document.exitPictureInPicture().catch(() => {});
    }
    modeBadgeText.textContent = live ? 'LIVE' : 'REC';
    if (live) {
      titleEl.textContent = 'webcam';
      bigPlay.hidden = true;
      state.activeRecording = null;
      state.activeItem = null;
      resetPlayerMotion();
      [...recList.querySelectorAll('.rec')].forEach((el) => el.removeAttribute('aria-current'));
    }
  }

  // --------------------------------------------------------------- live/whep --
  async function loadConfig() {
    const res = await fetch('/api/config', { cache: 'no-store' });
    if (!res.ok) throw new Error(`config: HTTP ${res.status}`);
    state.config = await res.json();
    builtinBtn.href = state.config.live.player;
  }

  function closePeer() {
    if (state.whepSession) {
      fetch(state.whepSession, { method: 'DELETE', keepalive: true }).catch(() => {});
      state.whepSession = null;
    }
    if (state.pc) {
      try { state.pc.close(); } catch {}
      state.pc = null;
    }
    video.srcObject = null;
  }

  function waitForIce(pc) {
    if (pc.iceGatheringState === 'complete') return Promise.resolve();
    return new Promise((resolve) => {
      const done = () => {
        pc.removeEventListener('icegatheringstatechange', onChange);
        clearTimeout(timer);
        resolve();
      };
      const onChange = () => { if (pc.iceGatheringState === 'complete') done(); };
      const timer = setTimeout(done, 2000);
      pc.addEventListener('icegatheringstatechange', onChange);
    });
  }

  async function connectLive(generation) {
    showStage('Connecting to live stream', 'Negotiating a direct WebRTC connection.');
    state.livePlaying = false;

    const pc = new RTCPeerConnection({ iceServers: [] });
    state.pc = pc;

    pc.addTransceiver('video', { direction: 'recvonly' });
    pc.addTransceiver('audio', { direction: 'recvonly' });

    pc.ontrack = (event) => {
      if (generation !== state.generation) return;
      if (event.streams[0]) {
        video.srcObject = event.streams[0];
      } else {
        const stream = video.srcObject instanceof MediaStream ? video.srcObject : new MediaStream();
        if (!stream.getTracks().includes(event.track)) stream.addTrack(event.track);
        video.srcObject = stream;
      }
      attemptPlay();
    };

    pc.onconnectionstatechange = () => {
      if (generation !== state.generation) return;
      if (pc.connectionState === 'failed' || pc.connectionState === 'disconnected') {
        scheduleLiveRetry('The live connection dropped.', 'Reconnecting automatically…');
      }
    };

    const offer = await pc.createOffer();
    await pc.setLocalDescription(offer);
    await waitForIce(pc);
    if (generation !== state.generation) return;

    const res = await fetch(state.config.live.whep, {
      method: 'POST',
      headers: { 'Content-Type': 'application/sdp' },
      body: pc.localDescription.sdp,
    });
    if (!res.ok) throw new Error(`WHEP: HTTP ${res.status}`);
    const location = res.headers.get('Location');
    if (location) {
      try { state.whepSession = new URL(location, state.config.live.whep).href; } catch {}
    }
    const answer = await res.text();
    if (generation !== state.generation) return;
    await pc.setRemoteDescription({ type: 'answer', sdp: answer });
  }

  function scheduleLiveRetry(title, hint) {
    if (state.mode !== 'live') return;
    clearTimeout(state.retryTimer);
    closePeer();
    state.livePlaying = false;
    showStage(title, hint, true);
    wake();
    state.retryTimer = setTimeout(() => {
      if (state.mode === 'live') startLive();
    }, 3500);
  }

  async function startLive() {
    const generation = ++state.generation;
    clearTimeout(state.retryTimer);
    closePeer();

    if (state.mode !== 'live') setMode('live');
    video.pause();
    video.removeAttribute('src');
    video.load();
    state.activeRecording = null;
    titleEl.textContent = 'webcam';
    clearTimeout(state.idleTimer);
    wake();

    try {
      if (!state.config) await loadConfig();
      if (generation !== state.generation) return;
      await connectLive(generation);
    } catch (err) {
      if (generation !== state.generation) return;
      const offline = /HTTP (404|4\d\d|5\d\d)/.test(String(err));
      scheduleLiveRetry(
        offline ? 'Live stream is offline' : 'Could not reach the live stream',
        offline
          ? 'Start webcam-stream on the host, then this page will reconnect automatically.'
          : 'Check that MediaMTX is running and that port 8889 is reachable.'
      );
    }
  }

  function stopLive() {
    state.generation += 1;
    clearTimeout(state.retryTimer);
    closePeer();
    state.livePlaying = false;
  }

  // ------------------------------------------------------------- recordings --
  function motionText(item) {
    if (item.motion) {
      return item.motion.count
        ? `${item.motion.count} moment${item.motion.count === 1 ? '' : 's'}`
        : 'no movement';
    }
    if (item.motionState === 'analyzing') return 'analysing motion…';
    if (item.motionState === 'error') return 'motion unavailable';
    return null;
  }

  function recMeta(item) {
    const bits = [];
    if (item.active) bits.push('recording now');
    else if (item.duration) bits.push(fmtTime(item.duration));
    bits.push(fmtSize(item.size));
    const motion = motionText(item);
    if (motion) bits.push(motion);
    if (item.needsProxy && item.video) bits.push(item.video.toUpperCase());
    return bits.join('  ·  ');
  }

  function binIsEvent(index, count, duration, events) {
    if (!events || !events.length || !duration) return false;
    const start = (index / count) * duration;
    const end = ((index + 1) / count) * duration;
    return events.some((event) => event.start < end && event.end >= start);
  }

  function paintBins(container, bins, events, duration, height) {
    container.replaceChildren();
    const frag = document.createDocumentFragment();
    for (let i = 0; i < bins.length; i++) {
      const level = Math.max(0, Math.min(1, Number(bins[i]) || 0));
      const bar = document.createElement('span');
      bar.style.height = `${Math.max(1, level * height).toFixed(1)}px`;
      if (binIsEvent(i, bins.length, duration, events)) bar.className = 'is-event';
      frag.append(bar);
    }
    container.append(frag);
  }

  function updateItemMotion(item) {
    if (!item._metaEl || !item._metaEl.isConnected) return;
    item._metaEl.textContent = recMeta(item);
    if (item.motion && item.motion.bins && item.motion.bins.length) {
      item._stripEl.hidden = false;
      paintBins(item._stripEl, item.motion.bins, item.motion.events, item.motion.duration, 10);
    } else {
      item._stripEl.hidden = true;
    }
  }

  function ensureMotion(item) {
    if (item.motion || item.motionPolling) return;
    item.motionPolling = true;

    const poll = async () => {
      let finished = false;
      try {
        const res = await fetch(`/api/motion?name=${encodeURIComponent(item.name)}`, { cache: 'no-store' });
        const data = res.ok ? await res.json() : null;
        if (!data) {
          item.motionState = 'error';
          updateItemMotion(item);
          finished = true;
          return;
        }
        if (data.status === 'ready') {
          item.motion = data;
          item.motionState = 'ready';
          updateItemMotion(item);
          finished = true;
          return;
        }
        if (data.status === 'recording') {
          item.motionState = 'recording';
          updateItemMotion(item);
          finished = true;
          return;
        }
        if (data.status === 'error') {
          item.motionState = 'error';
          updateItemMotion(item);
          finished = true;
          return;
        }
        item.motionState = 'analyzing';
        updateItemMotion(item);
        if (state.drawerOpen) {
          setTimeout(poll, 1800);
          return;
        }
        finished = true;
      } catch {
        item.motionState = 'error';
        updateItemMotion(item);
        finished = true;
      } finally {
        if (finished) item.motionPolling = false;
      }
    };
    poll();
  }

  // --------------------------------------------------------- player motion --
  function resetPlayerMotion() {
    state.motionToken += 1;
    clearTimeout(state.motionPollTimer);
    state.activeMotion = null;
    motionHeat.hidden = true;
    motionHeat.replaceChildren();
    moments.hidden = true;
    momentCount.textContent = 'Moments';
    prevMoment.disabled = true;
    nextMoment.disabled = true;
  }

  function setMomentsStatus(text) {
    moments.hidden = false;
    momentCount.textContent = text;
    prevMoment.disabled = true;
    nextMoment.disabled = true;
  }

  function applyPlayerMotion(data) {
    state.activeMotion = data;
    if (!data || !data.events || !data.count) {
      setMomentsStatus(data && data.bins && data.bins.length ? 'no movement' : 'no motion data');
      if (data && data.bins && data.bins.length) {
        motionHeat.hidden = false;
        paintBins(motionHeat, data.bins, data.events || [], data.duration, 8);
      }
      return;
    }
    moments.hidden = false;
    momentCount.textContent = `${data.count} moment${data.count === 1 ? '' : 's'}`;
    prevMoment.disabled = false;
    nextMoment.disabled = false;
    motionHeat.hidden = false;
    paintBins(motionHeat, data.bins, data.events, data.duration, 8);
  }

  function loadPlayerMotion(item) {
    const token = state.motionToken;
    if (item.motion) {
      applyPlayerMotion(item.motion);
      return;
    }
    setMomentsStatus('analysing motion…');
    motionHeat.hidden = true;

    const poll = async () => {
      if (token !== state.motionToken || state.activeItem !== item) return;
      try {
        const res = await fetch(`/api/motion?name=${encodeURIComponent(item.name)}`, { cache: 'no-store' });
        const data = res.ok ? await res.json() : null;
        if (token !== state.motionToken) return;
        if (!data) {
          setMomentsStatus('motion unavailable');
          return;
        }
        if (data.status === 'ready') {
          item.motion = data;
          item.motionState = 'ready';
          updateItemMotion(item);
          applyPlayerMotion(data);
          return;
        }
        if (data.status === 'recording') {
          moments.hidden = true;
          return;
        }
        if (data.status === 'error') {
          setMomentsStatus('motion unavailable');
          return;
        }
        const pct = Number(data.progress) || 0;
        setMomentsStatus(pct ? `analysing ${Math.round(pct)}%` : 'analysing motion…');
        state.motionPollTimer = setTimeout(poll, 1800);
      } catch {
        if (token === state.motionToken) setMomentsStatus('motion unavailable');
      }
    };
    poll();
  }

  function jumpMoment(direction) {
    const data = state.activeMotion;
    if (!data || !data.events || !data.events.length || state.mode !== 'recording') return;
    if (!Number.isFinite(video.duration)) return;
    const now = video.currentTime;
    let target = null;
    if (direction > 0) {
      target = data.events.find((event) => event.start > now + 0.6) || data.events[0];
    } else {
      for (let i = data.events.length - 1; i >= 0; i--) {
        if (data.events[i].start < now - 1.2) { target = data.events[i]; break; }
      }
      target = target || data.events[data.events.length - 1];
    }
    video.currentTime = Math.max(0, target.start - 0.2);
    updateProgress();
    attemptPlay();
    wake();
  }

  function updateMomentLabel() {
    const data = state.activeMotion;
    if (!data || !data.events || !data.events.length) return;
    const now = video.currentTime;
    let index = -1;
    for (let i = 0; i < data.events.length; i++) {
      if (now >= data.events[i].start - 0.4) index = i;
    }
    momentCount.textContent = index >= 0
      ? `${index + 1} / ${data.count}`
      : `${data.count} moment${data.count === 1 ? '' : 's'}`;
  }

  function pumpDurations() {
    while (durationsActive < 3 && durationQueue.length) {
      const job = durationQueue.shift();
      if (job.item.duration && job.item.needsProxy !== undefined) continue;
      durationsActive += 1;
      fetch(`/api/duration?name=${encodeURIComponent(job.item.name)}`, { cache: 'no-store' })
        .then((res) => (res.ok ? res.json() : null))
        .then((data) => {
          job.item.duration = data && data.duration ? data.duration : null;
          job.item.video = data && data.video ? data.video : null;
          job.item.needsProxy = Boolean(data && data.needsProxy);
          job.metaEl.textContent = recMeta(job.item);
        })
        .catch(() => {})
        .finally(() => {
          durationsActive -= 1;
          pumpDurations();
        });
    }
  }

  function queueDuration(item, metaEl) {
    if (item.duration && item.needsProxy !== undefined) return;
    durationQueue.push({ item, metaEl });
    pumpDurations();
  }

  let motionObserver = null;

  function observeMotion(btn, item) {
    if (!('IntersectionObserver' in window)) {
      ensureMotion(item);
      return;
    }
    if (!motionObserver) {
      motionObserver = new IntersectionObserver((entries) => {
        for (const entry of entries) {
          if (!entry.isIntersecting) continue;
          const target = state.recordings.find((rec) => rec.name === entry.target.dataset.name);
          if (target) ensureMotion(target);
          motionObserver.unobserve(entry.target);
        }
      }, { root: recList, rootMargin: '120px 0px' });
    }
    motionObserver.observe(btn);
  }

  function renderRecordings() {
    if (motionObserver) motionObserver.disconnect();
    recList.replaceChildren();
    const items = state.recordings;
    drawerSub.textContent = items.length
      ? `${items.length} recording${items.length === 1 ? '' : 's'}`
      : 'No recordings yet';

    if (!items.length) {
      const empty = document.createElement('div');
      empty.className = 'drawer__empty';
      empty.append('Recordings will appear here once webcam-stream has written a segment.');
      if (state.recordingsDir) {
        const code = document.createElement('code');
        code.textContent = state.recordingsDir;
        empty.append(document.createElement('br'), code);
      }
      recList.append(empty);
      return;
    }

    const frag = document.createDocumentFragment();
    for (const item of items) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'rec';
      btn.dataset.name = item.name;
      if (item.name === state.activeRecording) btn.setAttribute('aria-current', 'true');

      const thumb = document.createElement('img');
      thumb.className = 'rec__thumb';
      thumb.loading = 'lazy';
      thumb.decoding = 'async';
      thumb.alt = '';
      thumb.src = item.thumb;
      thumb.addEventListener('error', () => {
        thumb.removeAttribute('src');
        thumb.classList.add('rec__thumb--empty');
      }, { once: true });

      const body = document.createElement('span');
      body.className = 'rec__body';

      const name = document.createElement('span');
      name.className = 'rec__title';
      name.textContent = fmtDate(item.mtime, item.name);

      const meta = document.createElement('span');
      meta.className = 'rec__meta';
      meta.textContent = recMeta(item);

      const strip = document.createElement('span');
      strip.className = 'rec__strip';
      strip.hidden = true;

      item._metaEl = meta;
      item._stripEl = strip;

      body.append(name, meta, strip);
      btn.append(thumb, body);
      btn.addEventListener('click', () => playRecording(item));
      queueDuration(item, meta);
      if (item.motion) updateItemMotion(item);
      observeMotion(btn, item);
      frag.append(btn);
    }
    recList.append(frag);
  }

  async function loadRecordings(force = false) {
    if (!force && Date.now() - state.recordingsLoadedAt < 15000 && state.recordings.length) return;
    drawerSub.textContent = 'Loading…';
    try {
      const res = await fetch('/api/recordings', { cache: 'no-store' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      state.recordings = data.items || [];
      state.recordingsDir = data.dir || '';
      state.recordingsLoadedAt = Date.now();
      renderRecordings();
    } catch (err) {
      state.recordings = [];
      drawerSub.textContent = 'Could not load recordings';
      recList.replaceChildren();
      const empty = document.createElement('div');
      empty.className = 'drawer__empty';
      empty.textContent = 'The recordings API is unavailable.';
      recList.append(empty);
    }
  }

  async function prepareRecording(name) {
    const res = await fetch(`/api/play?name=${encodeURIComponent(name)}`, { cache: 'no-store' });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  async function playRecording(item) {
    stopLive();
    const token = state.generation;
    setMode('recording');
    state.activeRecording = item.name;
    state.activeItem = item;
    state.livePlaying = false;

    resetPlayerMotion();
    loadPlayerMotion(item);

    closeDrawer();
    video.pause();
    video.srcObject = null;
    video.removeAttribute('src');
    video.load();
    resetProgressUI();
    video.playbackRate = SPEEDS[state.speedIndex];
    titleEl.textContent = fmtDate(item.mtime, item.name);
    [...recList.querySelectorAll('.rec')].forEach((el) => {
      el.toggleAttribute('aria-current', el.dataset.name === item.name);
    });
    wake();
    showStage('Opening recording', 'Checking the file for browser playback.');

    try {
      let info = await prepareRecording(item.name);
      while (token === state.generation && info.status === 'converting') {
        const pct = Number(info.progress) || 0;
        showStage('Preparing recording', `Converting HEVC to H.264 for browser playback · ${Math.round(pct)}%`);
        setStageProgress(pct);
        await delay(900);
        if (token !== state.generation) return;
        info = await prepareRecording(item.name);
      }
      if (token !== state.generation) return;

      if (info.status === 'ready') {
        hideStage();
        video.src = info.url;
        video.load();
        video.playbackRate = SPEEDS[state.speedIndex];
        attemptPlay();
        wake();
        return;
      }
      if (info.status === 'recording') {
        showStage('Recording in progress', info.message || 'This segment is still being written.', true);
        return;
      }
      showStage('Cannot play recording', info.message || 'The file could not be prepared for playback.', true);
    } catch (err) {
      if (token !== state.generation) return;
      showStage('Cannot play recording', err && err.message ? err.message : 'The recordings API is unavailable.', true);
    }
  }

  function attemptPlay() {
    const result = video.play();
    if (result && typeof result.catch === 'function') {
      result.catch(() => {
        // Autoplay with audio may be blocked; start muted and let the user unmute.
        video.muted = true;
        updateVolumeUI();
        video.play().catch(() => {});
      });
    }
  }

  // ----------------------------------------------------------------- drawer --
  function openDrawer() {
    if (state.drawerOpen) return;
    state.drawerOpen = true;
    clearTimeout(state.idleTimer);
    app.classList.remove('is-idle');
    scrim.hidden = false;
    requestAnimationFrame(() => {
      drawer.classList.add('is-open');
      scrim.classList.add('is-open');
    });
    drawer.setAttribute('aria-hidden', 'false');
    recordingsBtn.setAttribute('aria-expanded', 'true');
    loadRecordings();
    state.recordings.filter((item) => item.motionState === 'analyzing').forEach(ensureMotion);
    wake();
    closeBtn.focus({ preventScroll: true });
  }

  function closeDrawer(returnFocus = false) {
    if (!state.drawerOpen) return;
    state.drawerOpen = false;
    drawer.classList.remove('is-open');
    scrim.classList.remove('is-open');
    drawer.setAttribute('aria-hidden', 'true');
    recordingsBtn.setAttribute('aria-expanded', 'false');
    setTimeout(() => { scrim.hidden = true; }, 240);
    if (returnFocus) recordingsBtn.focus({ preventScroll: true });
    wake();
  }

  // --------------------------------------------------------------- controls --
  function updatePlayUI() {
    const paused = video.paused || video.ended;
    ICONS.play.hidden = !paused;
    ICONS.pause.hidden = paused;
    playBtn.setAttribute('aria-label', paused ? 'Play' : 'Pause');
    bigPlay.hidden = !stage.hidden || !paused || state.mode !== 'recording';
  }

  function updateVolumeUI() {
    const muted = video.muted || video.volume === 0;
    ICONS.vol.hidden = muted;
    ICONS.muted.hidden = !muted;
    muteBtn.setAttribute('aria-label', muted ? 'Unmute' : 'Mute');
    volume.value = muted ? 0 : video.volume;
  }

  function updateClock() {
    if (state.mode !== 'recording') return;
    clock.textContent = `${fmtTime(video.currentTime)} / ${fmtTime(video.duration)}`;
  }

  function resetProgressUI() {
    playedEl.style.width = '0%';
    bufferedEl.style.width = '0%';
    seekThumb.style.left = '0%';
    seek.value = '0';
    clock.textContent = '0:00 / 0:00';
    updatePlayUI();
  }

  function updateProgress() {
    if (state.mode !== 'recording' || state.scrubbing) return;
    const duration = Number.isFinite(video.duration) ? video.duration : 0;
    const ratio = duration ? video.currentTime / duration : 0;
    const pct = Math.max(0, Math.min(1, ratio)) * 100;
    playedEl.style.width = `${pct}%`;
    seekThumb.style.left = `${pct}%`;
    seek.value = String(Math.round(pct * 10));
    updateClock();
    updateMomentLabel();

    try {
      let end = 0;
      for (let i = 0; i < video.buffered.length; i++) {
        if (video.buffered.start(i) <= video.currentTime) end = video.buffered.end(i);
      }
      bufferedEl.style.width = `${duration ? Math.min(100, (end / duration) * 100) : 0}%`;
    } catch {}
  }

  function togglePlay() {
    if (state.mode === 'live') {
      if (!state.livePlaying) startLive();
      return;
    }
    if (video.paused || video.ended) attemptPlay();
    else video.pause();
  }

  function toggleMute() {
    video.muted = !video.muted;
    if (!video.muted && video.volume === 0) video.volume = 0.8;
    updateVolumeUI();
    wake();
  }

  async function togglePip() {
    if (!PIP_SUPPORTED) return;
    try {
      if (document.pictureInPictureElement) {
        await document.exitPictureInPicture();
      } else {
        await video.requestPictureInPicture();
      }
    } catch {
      // Usually a missing user gesture or unsupported stream; leave the UI unchanged.
    }
    updatePipUI();
  }

  function updatePipUI() {
    const active = document.pictureInPictureElement === video;
    pipBtn.classList.toggle('is-active', active);
    pipBtn.setAttribute('aria-pressed', String(active));
    pipBtn.setAttribute('aria-label', active ? 'Exit picture in picture' : 'Picture in picture');
  }

  function toggleFullscreen() {
    if (document.fullscreenElement) {
      document.exitFullscreen().catch(() => {});
      return;
    }
    const req = app.requestFullscreen || app.webkitRequestFullscreen;
    if (req) {
      req.call(app).catch(() => {
        if (video.webkitEnterFullscreen) video.webkitEnterFullscreen();
      });
    } else if (video.webkitEnterFullscreen) {
      video.webkitEnterFullscreen();
    }
  }

  function cycleSpeed() {
    if (state.mode !== 'recording') return;
    state.speedIndex = (state.speedIndex + 1) % SPEEDS.length;
    const speed = SPEEDS[state.speedIndex];
    video.playbackRate = speed;
    speedBtn.textContent = `${speed}×`;
    wake();
  }

  function seekBy(seconds) {
    if (state.mode !== 'recording' || !Number.isFinite(video.duration)) return;
    video.currentTime = Math.max(0, Math.min(video.duration - 0.1, video.currentTime + seconds));
    updateProgress();
    wake();
  }

  // ---------------------------------------------------------------- polling --
  async function pollStatus() {
    if (state.mode !== 'live') return;
    try {
      const res = await fetch('/api/status', { cache: 'no-store' });
      if (!res.ok) return;
      const data = await res.json();
      viewersEl.textContent = data.ready && data.readers ? `${data.readers} watching` : '';
    } catch {}
  }

  // ------------------------------------------------------------------ wiring --
  function wire() {
    ['mousemove', 'mousedown', 'touchstart', 'wheel'].forEach((name) => {
      document.addEventListener(name, wake, { passive: true });
    });
    document.addEventListener('keydown', (event) => {
      wake();
      const tag = (event.target.tagName || '').toLowerCase();
      const typing = ['input', 'textarea', 'select'].includes(tag) || event.target.isContentEditable;
      if (typing) return;

      switch (event.key) {
        case ' ':
        case 'k':
          if (tag === 'button' || tag === 'a') return;
          event.preventDefault();
          togglePlay();
          break;
        case 'f':
          event.preventDefault();
          toggleFullscreen();
          break;
        case 'm':
          event.preventDefault();
          toggleMute();
          break;
        case 'i':
          if (state.mode === 'live' && PIP_SUPPORTED) {
            event.preventDefault();
            togglePip();
          }
          break;
        case 'r':
          event.preventDefault();
          state.drawerOpen ? closeDrawer(true) : openDrawer();
          break;
        case 'l':
          if (state.mode !== 'live') startLive();
          break;
        case 'ArrowLeft':
          if (state.mode === 'recording') { event.preventDefault(); seekBy(-10); }
          break;
        case 'ArrowRight':
          if (state.mode === 'recording') { event.preventDefault(); seekBy(10); }
          break;
        case 'n':
          if (state.mode === 'recording') { event.preventDefault(); jumpMoment(1); }
          break;
        case 'p':
          if (state.mode === 'recording') { event.preventDefault(); jumpMoment(-1); }
          break;
        case 'Escape':
          if (state.drawerOpen) closeDrawer(true);
          break;
        default:
          break;
      }
    });

    playBtn.addEventListener('click', togglePlay);
    bigPlay.addEventListener('click', togglePlay);
    video.addEventListener('click', () => {
      if (state.mode === 'recording') togglePlay();
    });
    video.addEventListener('dblclick', (e) => {
      e.preventDefault();
      toggleFullscreen();
    });
    muteBtn.addEventListener('click', toggleMute);
    volume.addEventListener('input', () => {
      video.volume = Number(volume.value);
      video.muted = video.volume === 0;
      updateVolumeUI();
    });
    speedBtn.addEventListener('click', cycleSpeed);

    seek.addEventListener('input', () => {
      state.scrubbing = true;
      const pct = Number(seek.value) / 10;
      playedEl.style.width = `${pct}%`;
      seekThumb.style.left = `${pct}%`;
      if (Number.isFinite(video.duration)) {
        clock.textContent = `${fmtTime((pct / 100) * video.duration)} / ${fmtTime(video.duration)}`;
      }
    });
    seek.addEventListener('change', () => {
      if (Number.isFinite(video.duration)) {
        video.currentTime = (Number(seek.value) / 1000) * video.duration;
      }
      state.scrubbing = false;
      updateProgress();
    });

    motionHeat.addEventListener('click', (event) => {
      if (state.mode !== 'recording' || !Number.isFinite(video.duration)) return;
      const rect = motionHeat.getBoundingClientRect();
      if (!rect.width) return;
      const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
      video.currentTime = ratio * video.duration;
      updateProgress();
      attemptPlay();
      wake();
    });

    prevMoment.addEventListener('click', () => jumpMoment(-1));
    nextMoment.addEventListener('click', () => jumpMoment(1));

    video.addEventListener('loadedmetadata', () => {
      video.playbackRate = SPEEDS[state.speedIndex];
      updateProgress();
      updatePlayUI();
    });
    video.addEventListener('emptied', resetProgressUI);
    video.addEventListener('timeupdate', updateProgress);
    video.addEventListener('progress', updateProgress);
    video.addEventListener('play', () => {
      updatePlayUI();
      wake();
    });
    video.addEventListener('pause', () => {
      updatePlayUI();
      clearTimeout(state.idleTimer);
      app.classList.remove('is-idle');
    });
    video.addEventListener('ended', () => {
      updatePlayUI();
      wake();
    });
    video.addEventListener('error', () => {
      if (state.mode !== 'recording' || !state.activeItem) return;
      const messages = {
        1: 'Playback was aborted.',
        2: 'The recording could not be loaded from the server.',
        3: 'The browser could not decode this recording.',
        4: 'This recording format is not supported by the browser.',
      };
      const code = video.error ? video.error.code : 0;
      showStage('Cannot play recording', messages[code] || 'The browser rejected this file.', true);
    });
    video.addEventListener('playing', () => {
      if (state.mode === 'live') {
        state.livePlaying = true;
        hideStage();
        updateVolumeUI();
        setTimeout(() => { if (!stage.hidden) hideStage(); }, 400);
      }
      updatePlayUI();
      wake();
    });
    video.addEventListener('volumechange', updateVolumeUI);

    recordingsBtn.addEventListener('click', () => {
      state.drawerOpen ? closeDrawer(true) : openDrawer();
    });
    closeBtn.addEventListener('click', () => closeDrawer(true));
    scrim.addEventListener('click', () => closeDrawer(true));
    refreshBtn.addEventListener('click', () => {
      state.recordingsLoadedAt = 0;
      loadRecordings(true);
    });
    goLiveBtn.addEventListener('click', startLive);
    retryBtn.addEventListener('click', () => {
      if (state.mode === 'recording' && state.activeItem) playRecording(state.activeItem);
      else startLive();
    });
    fullscreenBtn.addEventListener('click', toggleFullscreen);
    fsBtn2.addEventListener('click', toggleFullscreen);
    pipBtn.addEventListener('click', togglePip);
    video.addEventListener('enterpictureinpicture', updatePipUI);
    video.addEventListener('leavepictureinpicture', updatePipUI);
    document.addEventListener('fullscreenchange', wake);

    document.addEventListener('visibilitychange', () => {
      if (document.hidden) return;
      if (state.mode === 'live' && (!state.pc || state.pc.connectionState === 'failed')) startLive();
    });
    window.addEventListener('online', () => {
      if (state.mode === 'live') startLive();
    });
    window.addEventListener('pagehide', () => {
      if (state.whepSession) {
        fetch(state.whepSession, { method: 'DELETE', keepalive: true }).catch(() => {});
        state.whepSession = null;
      }
    });
  }

  // -------------------------------------------------------------------- boot --
  async function boot() {
    wire();
    setMode('live');
    updateVolumeUI();
    updatePlayUI();
    wake();

    try {
      const saved = Number(localStorage.getItem('webcam.volume'));
      if (Number.isFinite(saved) && saved >= 0 && saved <= 1) {
        video.volume = saved;
        updateVolumeUI();
      }
    } catch {}
    video.addEventListener('volumechange', () => {
      try { localStorage.setItem('webcam.volume', String(video.volume)); } catch {}
    });

    state.statusTimer = setInterval(pollStatus, 5000);
    pollStatus();

    // Warm the recordings panel list so it opens instantly.
    loadRecordings().catch(() => {});
    startLive();
  }

  boot();
})();
