(() => {
  'use strict';
  const by = id => document.getElementById(id);
  const range = by('rx-range'), panel = by('rx-event');
  const fmt = n => String(n).padStart(2,'0');
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let replay, redraw, active = Number(range.value), playing = false, timer;
  const firstSteps = ['Start', 'List files', 'List files', 'Read install.py', 'Edit rejected', 'Edit install.py', 'Create test_install.py', 'Edit test_install.py', 'Run test_install.py'];
  const verbs = { search:'List files', view:'Read a file', edit:'Edit source', create:'Create a file', edit_test:'Edit a test', run_repro:'Run a script', run_tests:'Run tests', other:'Run a shell command', submit:'Submit' };
  const x = i => 570 * (i - 1) / (replay.steps.length - 2);
  const y = rate => 52 - 53 * rate;
  const title = i => {
    const state = replay.steps[i].state.split('|');
    return firstSteps[i] || (state[2] === 'X1' && state[1] === 'edit' ? 'Edit rejected' : verbs[state[1]] || 'Agent action');
  };
  function render(i, user = false) {
    if (!replay) return;
    const was = active;
    const steps = replay.steps, row = steps[i];
    const warning = i === replay.first_red_step;
    active = i; range.value = i;
    const count = steps.length - 1;
    const label = title(i);
    by('rx-moment').textContent = 'Step ' + fmt(i) + (warning ? ' · First warning' : '');
    by('rx-action').textContent = label;
    by('rx-count').textContent = row.n ? row.k + ' / ' + row.n : 'No matches';
    document.querySelector('.rx-score span').hidden = !row.n;
    by('rx-context').textContent = warning
      ? 'The edit introduced a syntax error. The agent kept going for ' + replay.steps_after_red + ' more steps.'
      : i === replay.wrong_turn_step ? 'From here, ' + Math.round(replay.wrong_turn.winners_rate * 100) + '% of runs that made a successful edit went on to solve the task.'
      : i > replay.first_red_step ? (i === count ? 'The run ended without solving the task.' : 'This is what the agent did after the first warning.')
      : 'Success counts compare other runs on the same task.';
    panel.dataset.phase = warning ? 'warning' : 'normal';
    if (active !== was) {
      panel.dataset.hit = 'false';
      if (warning && !reducedMotion) requestAnimationFrame(() => { if (active === i) panel.dataset.hit = 'true'; });
    }
    by('rx-cursor').setAttribute('d', 'M' + x(i) + ' 1V58');
    by('rx-point').setAttribute('cx', x(i));
    by('rx-point').setAttribute('cy', y(row.rate ?? 0));
    by('rx-point').style.visibility = row.rate == null ? 'hidden' : 'visible';
    by('rx-point').classList.toggle('warning', warning);
    by('rx-cursor').classList.toggle('warning', warning);
    by('rx-counter').firstChild.nodeValue = fmt(i);
    range.setAttribute('aria-valuetext', 'Step ' + i + ' of ' + count + ': ' + label);
    if (user || warning && was !== i) by('rx-announcer').textContent = range.getAttribute('aria-valuetext') + (row.n ? '. ' + row.k + ' of ' + row.n + ' other runs solved the task.' : '');
    redraw?.();
  }
  function pause() {
    clearTimeout(timer); playing = false;
    by('rx-play').setAttribute('aria-label','Play replay');
    by('rx-play-label').textContent = 'Play';
    by('rx-play-icon').textContent = '▶';
  }
  function tick() {
    if (!playing) return;
    if (active >= replay.steps.length - 1) { pause(); return; }
    render(active + 1);
    timer = setTimeout(tick, active === replay.first_red_step ? 2450 : 850);
  }
  by('rx-play').addEventListener('click', () => {
    if (!replay) return;
    if (playing) { pause(); return; }
    if (active === replay.first_red_step || active >= replay.steps.length - 1) render(1, true);
    playing = true;
    by('rx-play').setAttribute('aria-label','Pause replay');
    by('rx-play-label').textContent = 'Pause';
    by('rx-play-icon').textContent = 'Ⅱ';
    timer = setTimeout(tick, 850);
  });
  range.addEventListener('input', () => { pause(); render(Number(range.value), true); });
  by('rx-jump').addEventListener('click', () => { if (replay) { pause(); render(replay.first_red_step, true); } });
  document.addEventListener('visibilitychange', () => { if (document.hidden && playing) pause(); });
  window.addEventListener('check-agent-replay-data', ({ detail }) => {
    replay = detail.replay; redraw = detail.redraw;
    range.max = replay.steps.length - 1;
    let d = '', connect = false;
    for (let i = 1; i < replay.steps.length; i++) {
      const rate = replay.steps[i].rate;
      if (rate == null) { connect = false; continue; }
      d += (connect ? 'L' : 'M') + x(i).toFixed(2) + ' ' + y(rate).toFixed(2) + ' ';
      connect = true;
    }
    by('rx-line').setAttribute('d',d);
    render(replay.first_red_step);
  }, { once:true });

  // Highlight the selected replay's actual shared state keys in the existing atlas projection.
  // Skip any state the cross-task atlas doesn't contain; don't invent a connecting edge.
  window.checkAgentReplayOverlay = (ctx, projected, indices) => {
    if (!replay || !projected.length) return;
    const history = replay.path.slice(Math.max(0, active - 5), active + 1);
    const warning = active === replay.first_red_step;
    const rgba = warning ? '196,132,255' : '160,175,255';
    ctx.save(); ctx.lineCap = 'round';
    for (let j = 1; j < history.length; j++) {
      const a = projected[indices.get(history[j - 1])], b = projected[indices.get(history[j])];
      if (!a || !b || a === b) continue;
      const last = j === history.length - 1;
      ctx.lineWidth = last ? 5 : 3; ctx.strokeStyle = 'rgba(' + rgba + ',' + (last ? '.93' : '.38') + ')';
      ctx.beginPath(); ctx.moveTo(a[0],a[1]); ctx.lineTo(b[0],b[1]); ctx.stroke();
    }
    const p = projected[indices.get(replay.path[active])];
    if (p) {
      ctx.shadowColor = 'rgb(' + rgba + ')'; ctx.shadowBlur = 20;
      ctx.fillStyle = 'rgb(' + rgba + ')';
      ctx.beginPath(); ctx.arc(p[0],p[1],warning ? 11 : 9,0,2*Math.PI); ctx.fill();
      ctx.shadowBlur = 0; ctx.fillStyle = '#f5f6fe';
      ctx.beginPath(); ctx.arc(p[0],p[1],4,0,2*Math.PI); ctx.fill();
    }
    ctx.restore();
  };
})();
