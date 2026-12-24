'use strict';
const main = document.querySelector('main');
const dialog = document.querySelector('dialog');
const content = document.querySelector('#lesson-content');
const all = worlds.flatMap(world => world.units.flatMap(([unit, items]) => items.map(item => ({world, unit, item}))));
const key = 'open-voice-progress';
function read(key, fallback) {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
}
let progress = read(key, {});
let persistent = true;
let active = null;
let reviewing = false;
let daily = read('open-voice-daily', {});
let goal = read('open-voice-daily-goal', 1);
const oneDay = 86400000;
const dayKey = date => [date.getFullYear(), date.getMonth() + 1, date.getDate()].join('-');
const todayKey = () => dayKey(new Date());
const dueTime = id => progress[id]?.due ?? (progress[id]?.date + oneDay);
const pastLessons = () => all.filter(({item}) => progress[item[0]]).sort((a,b) => dueTime(a.item[0]) - dueTime(b.item[0]));
function streak() {
  const date = new Date();
  if (!daily[dayKey(date)]) date.setDate(date.getDate() - 1);
  let days = 0;
  while (daily[dayKey(date)]) { days++; date.setDate(date.getDate() - 1); }
  return days;
}
function dailyPanel() {
  const done = daily[todayKey()] || 0;
  const due = pastLessons().filter(({item}) => dueTime(item[0]) <= Date.now()).length;
  return `<section class="habit"><div><h2>Daily goal</h2><p>Aim for one to three lessons a day. Reviews count too.</p><div class="goal-row"><span dir="ltr">${done}/${goal}</span><progress value="${Math.min(done, goal)}" max="${goal}" aria-label="${tr('Daily goal')}"></progress><select id="daily-goal" aria-label="Change daily goal">${[1,2,3].map(n=>`<option value="${n}" ${n===goal?'selected':''}>${n}</option>`).join('')}</select></div></div><div><strong>${streak()}</strong><p>Current streak</p></div><div><strong>${due}</strong><p><a href="#review">Review due</a></p></div></section>`;
}
const esc = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const aiActive = () => Boolean(window.OpenVoiceAI?.available);
function reviewRoom() {
  const now = Date.now();
  const completed = pastLessons();
  const list = entries => entries.map(({item:[id,title,skill,pal]}) => `<article class="card next">${portrait(pal)}<div><p class="label">${skill} · ${new Date(dueTime(id)).toLocaleDateString(masri?'ar-EG':'en')}</p><h3>${title}</h3></div><button class="button" data-review="${id}">Review lesson</button></article>`).join('');
  const synthCard = aiActive()
    ? `<section class="card ai-panel ai-synth"><div><p class="label" data-english dir="ltr" lang="en">AI ADAPTIVE REVIEW</p><h3>${masri ? 'تحدّي مراجعة مخصّص ليك' : 'Personalized transfer challenge'}</h3><p>${masri ? 'الذكاء الاصطناعي هيولّد تمرين جديد حسب أكتر أخطاء اتكررت معاك.' : 'Generate a fresh scenario targeting your recurring L1→L2 and structure patterns.'}</p></div><button class="button" type="button" id="synthesize-review">${masri ? 'اعمل تحدّي جديد' : 'Generate targeted challenge'}</button></section>`
    : '';
  return heading('Review room','Revisit lessons when they’re due, or practice any completed lesson now.') + synthCard +
    (completed.length ? `<section class="review-list"><h2>Due now</h2>${list(completed.filter(({item})=>dueTime(item[0])<=now)) || '<p>Nothing is due right now.</p>'}<h2>Coming up</h2>${list(completed.filter(({item})=>dueTime(item[0])>now))}</section>` : '<p>Finish a lesson to start your review queue.</p>');
}
let recorder;
let recordingUrl;
let recordingBlob;
const old = () => read('open-voice-journey-v2', []);
const count = items => items.filter(([id]) => progress[id]).length;
const route = () => location.hash.slice(1).split('/');
const portrait = (id, cls = '') => `<img class="${cls}" src="pals/${id}.webp" alt="${pals[id][0]}" width="418" height="418">`;
const button = (id, title) => `<button class="button" data-lesson="${id}">${title}</button>`;
const skills = [...new Set(all.map(({item}) => item[2]))];
const heading = (title, info) => `<div class="heading"><h1>${title}</h1><p>${info}</p></div>`;
const lessons = items => `<div class="cards">${items.map(([id,title,skill,pal]) => `<article class="card lesson-card">${portrait(pal)}<div><p class="label">${skill} · ${pals[pal][0]}</p><h3>${title}</h3>${button(id,progress[id]?'Practice again':'Open lesson')}${progress[id]?'<span class="done">✓ Completed</span>':''}</div></article>`).join('')}</div>`;
function map(stageId) {
  return stages.filter(([id]) => !stageId || id === stageId).map(([id,name, level, worldIds]) => {
    const items = all.filter(({world}) => worldIds.includes(world.id)).map(({item}) => item);
    return `<section class="stage"><div class="stage-title"><div><p class="label"><bdi>${level}</bdi></p><h2><a href="#journey/${id}">${name}</a></h2><p class="label">${count(items)} of ${items.length} lessons complete</p></div></div>${stageMap(worldIds)}</section>`;
  }).join('');
}
function stageMap(worldIds) {
  return `<div class="map"><div class="branches">${worldIds.map(worldId => worlds.find(world => world.id === worldId)).map(world => {
    const items = world.units.flatMap(([,list]) => list);
    const done = count(items);
    return `<article class="island ${world.color}"><span class="island-icon" aria-hidden="true">${world.icon}</span><p class="label">${world.level}</p><h2><a href="#journey/${world.id}">${world.name}</a></h2><p>${world.summary}</p><progress value="${done}" max="${items.length}" aria-label="${tr(world.name)}"></progress><p class="label">${done} of ${items.length} lessons complete</p><div class="trail">${world.units.map(([unit, list], index) => `<a href="#journey/${world.id}/${index}"><span aria-hidden="true">${count(list) === list.length ? '✓' : count(list) ? '◐' : '○'}</span><span>${unit}</span><small dir="ltr">${count(list)}/${list.length}</small></a>`).join('')}</div></article>`;
  }).join('')}</div></div>`;
}
function render() {
  renderScreen();
  localize(main);
}
function renderScreen() {
  const [page = 'today', worldId, unitIndex] = route();
  const section = ['today','journey','practice','pals','review','progress'].includes(page) ? page : 'today';
  const world = worlds.find(item => item.id === worldId);
  const stage = stages.find(([id,,,ids]) => id === worldId || ids.includes(worldId));
  const ordered = stages.flatMap(([, , , ids]) => ids.flatMap(id => all.filter(({world}) => world.id === id)));
  const current = ordered.find(({item}) => !progress[item[0]]) ?? ordered[0];
  const [id,title,skill,pal] = current.item;
  const completed = count(all.map(({item}) => item));
  document.querySelectorAll('nav a').forEach(link => {
    if (link.hash === '#' + section) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  });
  if (section === 'review') { main.innerHTML = reviewRoom(); return; }
  if (section === 'journey') {
    if (!world) { main.innerHTML = (stage ? '<div class="crumb"><a href="#journey">Journey</a></div>' : '') + heading(stage?.[1] || 'Your journey','Pick a world or jump straight into a unit. Every practice you finish lights up the map.') + map(stage?.[0]); return; }
    const unit = world.units[unitIndex];
    main.innerHTML = `<div class="crumb"><a href="#journey">Journey</a> / <a href="#journey/${stage[0]}">${stage[1]}</a> / ${unit ? `<a href="#journey/${world.id}">${world.name}</a> / ${unit[0]}` : world.name}</div>` +
      (unit ? heading(unit[0], world.name + ' · ' + world.level) + lessons(unit[1]) :
        heading(world.name,world.summary) + `<div class="cards">${world.units.map(([name,list],i) => `<article class="card unit ${world.color}"><p class="label">${count(list)} / ${list.length} complete</p><h2>${name}</h2><p>${list.map(item=>item[2]).join(' · ')}</p><a class="button" href="#journey/${world.id}/${i}">Explore unit</a></article>`).join('')}</div>`);
    return;
  }
  if (section === 'practice') {
    const selected = skills.includes(worldId) ? worldId : '';
    main.innerHTML = heading('Practice studio','Choose the English skill you want to work on today.') +
      `<div class="filters">${['All',...skills].map(s=>`<a class="chip ${(selected || 'All')===s?'selected':''}" href="#practice${s==='All'?'':'/'+s}">${s}</a>`).join('')}</div>` +
      lessons(all.map(x=>x.item).filter(item=>!selected || item[2]===selected)) +
      `<section class="block"><h2>Longer practice</h2><div class="cards"><article class="card unit mint"><h3>Listening Lab</h3><p>Summarize a voice note and respond when plans change.</p><a class="button" href="listening.html">Open Listening Lab</a></article><article class="card unit peach"><h3>Conversation simulator</h3><p>Give an opinion, answer an interview question, or speak up about a deadline.</p><a class="button" href="conversation.html#practice">Open simulator</a></article></div></section>`;
    return;
  }
  if (section === 'pals') {
    main.innerHTML = heading('Meet the pals','Pick a plush guide and try one of their lessons.') + `<div class="cards cast">${Object.entries(pals).map(([id,[name,role,line]])=>`<article class="card" data-pal="${id}">${portrait(id)}<div><p class="label">${role}</p><h2>${name}</h2><p>“${line}”</p>${button(all.find(({item})=>item[3]===id).item[0],'Practice with '+name)}</div></article>`).join('')}</div>`;
    return;
  }
  if (section === 'progress') {
    main.innerHTML = heading('Your progress',persistent ? 'Your completed lessons and practice notes are saved in this browser.' : 'Browser storage is unavailable. Your progress is available during this visit.') +
      `<div class="stats"><div><strong>${completed}/${all.length}</strong> lessons complete</div><div><strong>${skills.filter(skill=>all.some(({item})=>item[2]===skill && progress[item[0]])).length}/${skills.length}</strong> skills practiced</div></div>` +
      (aiActive() ? `<section class="block" id="ai-memory-section"><div class="card ai-panel"><p class="label" data-english dir="ltr" lang="en">AI LEARNER MEMORY &amp; TELEMETRY</p><p id="ai-memory-body" data-english dir="ltr" lang="en">Loading learner error graph and latency metrics…</p></div></section>` : '') +
      map() +
      `<section class="block"><h2>Practice history</h2><div id="history"></div>${old().length?'<p><a href="conversation.html#progress">View earlier conversation practice</a></p>':''}</section>`;
    if (aiActive()) hydrateAIMemory();
    const history = document.querySelector('#history');
    if (!completed) history.textContent = 'Your completed lessons will appear here.';
    for (const {item:[id,title]} of all.filter(({item})=>progress[item[0]]).sort((a,b)=>progress[b.item[0]].date-progress[a.item[0]].date)) {
      const row = document.createElement('details');
      row.className = 'history';
      const label = document.createElement('summary');
      label.textContent = title;
      const note = document.createElement('p');
      note.textContent = progress[id].note || 'Completed with spoken practice.';
      row.append(label,note);
      history.append(row);
    }
    return;
  }
  main.innerHTML = `<section class="hero"><div><p class="label">ENGLISH PRACTICE</p><h1>Find your voice<br>in English.</h1><p>Speak, listen, and write your way through everyday conversations and real-life situations.</p>${button(id, completed ? 'Continue practicing' : 'Start practicing')} <a class="text-link" href="#journey">Explore the map</a></div><div class="hero-art">${portrait('sprout','hero-pal')}${portrait('pip','hero-pal')}${portrait('echo','hero-pal')}</div></section>
  ${dailyPanel()}<section class="block"><div class="section-head"><h2>${completed === all.length ? 'Practice again' : 'Up next'}</h2><a href="#progress">${completed} of ${all.length} lessons complete</a></div><article class="card next">${portrait(pal)}<div><p class="label">${current.world.name} · ${skill}</p><h3>${title}</h3></div>${button(id,'Open lesson')}</article></section>
  <section class="block"><h2>Choose where to go</h2>${map(stages.find(([, , , ids]) => ids.includes(current.world.id))[0])}<a href="#journey" class="text-link">Explore the map</a></section>`;
}
function speak(model, rate, status, recover) {
  if (!window.speechSynthesis || !window.SpeechSynthesisUtterance) { status.textContent = tr('Audio is unavailable. You can open the transcript.'); recover(); return; }
  const line = new SpeechSynthesisUtterance(model);
  line.lang = 'en-US';
  line.rate = rate;
  line.onerror = event => { if (!['canceled','interrupted'].includes(event.error)) { status.textContent = tr('Audio is unavailable. You can open the transcript.'); recover(); } };
  speechSynthesis.cancel();
  speechSynthesis.speak(line);
}
const originalGrid = new Set(['pip','sprout']);
function expression(pal, state) {
  const fallback = {idle:null,greeting:null,retry:'thinking',recover:'thinking'};
  const pose = originalGrid.has(pal) ? state : Object.hasOwn(fallback,state) ? fallback[state] : state;
  return pose ? `expressions/${pal}-${pose}.webp` : `pals/${pal}.webp`;
}
function openLesson(id, isReview = false) {
  const lesson = all.find(({item})=>item[0]===id);
  if (!lesson) return;
  const [,title,skill,pal,model,question,options,correct,prompt] = lesson.item;
  const listening = skill === 'Listening';
  const spoken = ['Speaking','Pronunciation','Role-play'].includes(skill);
  active = lesson;
  reviewing = isReview;
  for (const state of ['idle','listening','thinking','hint','retry','celebrate','recover']) new Image().src = expression(pal,state);
  let greetingTimer;
  content.innerHTML = `<div class="lesson-top"><span class="label">${lesson.world.name} / ${skill}</span><form method="dialog"><button class="icon" aria-label="Close lesson">×</button></form></div>
  <div class="coach"><img id="coach-image" src="${expression(pal,'greeting')}" alt="${pals[pal][0]}"><div><h2 id="lesson-title">${title}</h2><p id="coach-message">${pals[pal][2]}</p></div></div>
  <div class="model"><button class="chip" id="play">Play audio</button> <button class="chip" id="slow">Play slowly</button>
    ${listening?`<details><summary>Show transcript</summary><p data-english dir="ltr" lang="en">${model}</p></details>`:`<p data-english dir="ltr" lang="en">${model}</p>`}<p id="audio-status" aria-live="polite"></p></div>
  <fieldset><legend data-english dir="ltr" lang="en">${question}</legend>${options.map((option,i)=>`<button class="choice" data-english dir="ltr" lang="en" data-option="${i}">${option}</button>`).join('')}</fieldset><p id="feedback" role="status"></p>
  <section id="apply" hidden><h3>Your turn</h3><p data-english dir="ltr" lang="en">${prompt}</p>${masri ? `<p class="lesson-help">${arabicHelp[id]}</p>` : ''}${spoken?'<button id="record" class="chip">Record yourself</button><p id="record-status" role="status"></p><audio id="playback" controls hidden></audio>':''}
  <label for="response">${spoken?'Practice notes (optional with a recording)':'Your response'}</label><textarea id="response" dir="auto" lang="en" rows="3"></textarea><p id="save-status" role="status"></p><div class="ai-actions"><button class="button" id="complete">Finish lesson</button>${aiActive()?`<button class="chip ai-btn" type="button" id="ask-ai">${masri?'اسأل الشخصيات':'Ask AI Pals for feedback'}</button>`:''}</div><div id="ai-feedback" aria-live="polite"></div></section>`;
  const query = selector => content.querySelector(selector);
  localize(content);
  const pose = state => {
    const img = query('#coach-image');
    if (img) {
      clearTimeout(greetingTimer);
      img.src = expression(pal,state);
      img.dataset.pose = state;
      if (img.animate && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
        img.animate([{transform:'translateY(2px) scale(.97)'},{transform:'translateY(0) scale(1)'}],{duration:220,easing:'ease-out'});
      }
    }
  };
  const play = rate => {
    pose('listening');
    speak(model, rate, query('#audio-status'), () => pose('recover'));
  };
  query('#response').value = reviewing ? '' : progress[id]?.note ?? '';
  query('#response').addEventListener('input', () => pose('thinking'));
  greetingTimer = setTimeout(() => { if (dialog.open && active === lesson && query('#coach-image')?.isConnected && !query('#coach-image').dataset.pose) pose('idle'); }, 1400);
  query('#play').onclick = () => play(1);
  query('#slow').onclick = () => play(.72);
  for (const option of content.querySelectorAll('[data-option]')) {
    option.onclick = () => {
      const right = Number(option.dataset.option) === correct;
      pose(right ? 'hint' : 'retry');
      query('#feedback').textContent = tr(right ? '✓ That’s it. Now use the pattern in your own response.' : 'Try again. Listen or read the model once more for a clue.');
      if (right) {
        option.classList.add('right');
        for (const choice of content.querySelectorAll('[data-option]')) choice.disabled = true;
        query('#apply').hidden = false;
        query('#response').focus();
      }
    };
  }
  if (spoken) query('#record').onclick = async () => {
    const recordButton = query('#record');
    const status = query('#record-status');
    if (recorder?.state === 'recording') { recorder.stop(); return; }
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) { status.textContent = tr('Recording is unavailable here. You can write your practice response.'); return; }
    recordButton.disabled = true;
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({audio:true});
      if (active !== lesson || !dialog.open || !recordButton.isConnected) { stream.getTracks().forEach(track=>track.stop()); return; }
      const capture = new MediaRecorder(stream);
      recorder = capture;
      const chunks = [];
      capture.ondataavailable = event => { if (event.data.size) chunks.push(event.data); };
      capture.onstop = () => {
        stream.getTracks().forEach(track=>track.stop());
        if (active !== lesson || !dialog.open || !recordButton.isConnected) return;
        if (recordingUrl) URL.revokeObjectURL(recordingUrl);
        recordingBlob = chunks.length ? new Blob(chunks,{type:capture.mimeType}) : undefined;
        recordingUrl = recordingBlob ? URL.createObjectURL(recordingBlob) : undefined;
        const player = query('#playback');
        if (recordingUrl) player.src = recordingUrl;
        player.hidden = !recordingUrl;
        pose(recordingUrl ? 'hint' : 'recover');
        recordButton.textContent = tr('Record again');
        status.textContent = tr(recordingUrl ? 'Listen back before finishing. This recording stays in the lesson.' : 'No audio was captured. Try again or write your response.');
      };
      capture.start();
      pose('listening');
      recordButton.textContent = tr('Stop recording');
      status.textContent = tr('Recording');
    } catch {
      stream?.getTracks().forEach(track=>track.stop());
      pose('recover');
      status.textContent = tr('The microphone is unavailable. You can write your response.');
    } finally { recordButton.disabled = false; }
  };
  query('#complete').onclick = () => {
    const note = query('#response').value.trim();
    if (!note && !recordingUrl) { query('#save-status').textContent = tr('Add a response before finishing.'); query('#response').focus(); return; }
    const previous = progress[id];
    const date = Date.now();
    const interval = reviewing ? Math.min((previous?.interval || 1) * 2, 30) : previous?.interval || 1;
    progress[id] = {
      note: note || previous?.note || '', date, interval,
      due: reviewing || !previous ? date + interval * oneDay : dueTime(id)
    };
    daily[todayKey()] = (daily[todayKey()] || 0) + 1;
    try { localStorage.setItem(key,JSON.stringify(progress)); localStorage.setItem('open-voice-daily',JSON.stringify(daily)); } catch { persistent = false; }
    content.innerHTML = `<div class="celebrate"><img src="${expression(pal,'celebrate')}" alt="${pals[pal][0]}"><h2 id="lesson-title">${reviewing?'Review complete':'Lesson complete'}</h2><p>${reviewing?'Your next review is scheduled.':'You finished the lesson and updated your journey map.'}</p><form method="dialog"><button class="button">Done</button></form></div>`;
    localize(content);
    query('.celebrate button').focus();
  };
  const askAi = query('#ask-ai');
  if (askAi) askAi.onclick = async () => {
    let note = query('#response').value.trim();
    const box = query('#ai-feedback');
    if (!note && !recordingBlob) { query('#save-status').textContent = tr('Add a response before finishing.'); query('#response').focus(); return; }
    askAi.disabled = true;
    pose('thinking');
    box.innerHTML = `<p class="ai-loading" data-english dir="ltr" lang="en">${recordingBlob ? 'Milo is analyzing your voice recording while Pip &amp; Finn review your English…' : 'Pip, Finn, and Milo are reviewing your answer…'}</p>`;
    try {
      const loc = masri ? 'ar-EG' : 'en';
      let pronReport = null;
      if (recordingBlob && window.OpenVoiceAI.blobToWavBase64) {
        try {
          const audioB64 = await window.OpenVoiceAI.blobToWavBase64(recordingBlob);
          const pronRes = await window.OpenVoiceAI.evaluatePronunciation({
            audioB64,
            transcript: note,
            lessonId: id,
            locale: loc,
          });
          pronReport = pronRes.report || null;
          if (!note && pronRes.transcript) {
            note = pronRes.transcript;
            query('#response').value = note;
          }
        } catch {}
      }
      const res = await window.OpenVoiceAI.evaluateLesson(id, note || model, loc);
      pose(res.pal_expression || 'hint');
      box.innerHTML = renderAIFeedbackCard(res, pronReport);
    } catch {
      pose('recover');
      box.innerHTML = `<p class="ai-loading" data-english dir="ltr" lang="en">AI feedback is temporarily unavailable — you can still finish the lesson.</p>`;
    } finally { askAi.disabled = false; }
  };
  dialog.showModal();
}
dialog.addEventListener('close', () => {
  const finishedId = active?.item[0];
  const selector = reviewing ? 'data-review' : 'data-lesson';
  active = null;
  window.speechSynthesis?.cancel();
  if (recorder?.state === 'recording') recorder.stop();
  recorder = undefined;
  if (recordingUrl) URL.revokeObjectURL(recordingUrl);
  recordingUrl = undefined;
  recordingBlob = undefined;
  render();
  (main.querySelector(`[${selector}="${finishedId}"]`) || main).focus({preventScroll:true});
});
main.addEventListener('click', event => {
  if (event.target.closest('#synthesize-review')) { openSynthesizedReview(); return; }
  const trigger = event.target.closest('[data-lesson], [data-review]');
  if (trigger) openLesson(trigger.dataset.lesson || trigger.dataset.review, Boolean(trigger.dataset.review));
});
for (const [enter, leave] of [['pointerover','pointerout'], ['focusin','focusout']]) {
  for (const [type,state] of [[enter,'celebrate'],[leave,'greeting']]) {
    main.addEventListener(type, event => {
      const card = event.target.closest('[data-pal]');
      if (card && !card.contains(event.relatedTarget)) card.querySelector('img').src = expression(card.dataset.pal,state);
    });
  }
}
main.addEventListener('change', event => {
  if (event.target.id !== 'daily-goal') return;
  goal = Number(event.target.value);
  try { localStorage.setItem('open-voice-daily-goal',String(goal)); } catch { persistent = false; }
  render();
  document.querySelector('#daily-goal')?.focus();
});
function renderAIFeedbackCard(res, pronReport = null) {
  const g = res.diagnostics?.grammar || {};
  const a = res.diagnostics?.argument || {};
  const f = res.diagnostics?.fluency || {};
  const sc = res.bilingual_scaffold || {};
  const tiers = [...new Set((res.telemetry_nodes || []).filter(n => n.tier !== 'deterministic').map(n => n.tier))].join(' / ');
  const provider = (res.telemetry_nodes || []).find(n => n.provider)?.provider || 'local';
  const errItems = (g.errors || []).map(err =>
    `<li><strong>${esc(err.span)}</strong> → <span class="ai-fix">${esc(err.correction)}</span>${err.is_l1_arabic_transfer ? ' <span class="ai-tag">L1→L2</span>' : ''}<br><small>${esc(err.explanation)}</small></li>`
  ).join('');
  const stressTags = (f.stress_focus_words || []).map(w => `<span class="ai-tag">${esc(w)}</span>`).join(' ');
  let pronHtml = '';
  if (pronReport) {
    const wordChips = (pronReport.word_timings || []).map(wt => {
      const cls = wt.is_target_focus ? (wt.is_stressed ? 'ai-word-hit' : 'ai-word-miss') : (wt.is_stressed ? 'ai-word-stressed' : 'ai-word-neutral');
      return `<span class="ai-word-chip ${cls}" title="${wt.energy_db} dBFS">${esc(wt.word)}</span>`;
    }).join(' ');
    const drillHtml = (pronReport.phoneme_drills || []).map(d =>
      `<li><strong>${esc(d.word)}</strong> (${esc(d.target_sound)}) <span class="ai-tag">L1→L2</span> — ${esc(d.tip_en)}</li>`
    ).join('');
    pronHtml = `<div class="ai-box ai-pron-box">
      <div class="ai-score-row">
        <strong>Milo · Acoustic Voice (${Math.round((pronReport.overall_score || 0) * 100)}%)</strong>
        <span class="ai-cefr-badge">${Math.round(pronReport.words_per_minute || 0)} WPM · ${esc(pronReport.pacing_verdict)}</span>
        <span class="ai-tag">SNR ${pronReport.snr_db} dB</span>
      </div>
      ${wordChips ? `<div class="ai-word-strip">${wordChips}</div>` : ''}
      <p>${esc(pronReport.milo_coaching_en || '')}</p>
      ${drillHtml ? `<ul>${drillHtml}</ul>` : ''}
      ${masri && pronReport.milo_coaching_masri ? `<p class="lesson-help ai-masri" dir="rtl" lang="ar-EG">${esc(pronReport.milo_coaching_masri)}</p>` : ''}
    </div>`;
  }
  return `<div class="ai-feedback-card" data-english dir="ltr" lang="en">
    <div class="ai-score-row">
      <span class="ai-score-badge">Score: ${Math.round((res.overall_score || 0) * 100)}%</span>
      ${a.estimated_cefr ? `<span class="ai-cefr-badge">CEFR ${esc(a.estimated_cefr)}</span>` : ''}
      <span class="ai-telemetry-pill">${esc(provider)} · ${Math.round(res.total_latency_ms || 0)} ms${tiers ? ` · ${esc(tiers)}` : ''}</span>
    </div>
    <div class="ai-grid">
      <div class="ai-box"><strong>Pip · Grammar (${Math.round((g.score || 0) * 100)}%)</strong><p>${esc(g.praise || '')} ${esc(g.tip || '')}</p>${errItems ? `<ul>${errItems}</ul>` : ''}${g.corrected_sentence ? `<p class="ai-model-line"><em>Clean:</em> ${esc(g.corrected_sentence)}</p>` : ''}</div>
      <div class="ai-box"><strong>Finn · Structure (${Math.round((a.score || 0) * 100)}%)</strong><p>${esc(a.strength || '')}</p><p><small>Next: ${esc(a.next_improvement || '')}</small></p></div>
      <div class="ai-box"><strong>Milo · Fluency (${Math.round((f.score || 0) * 100)}%)</strong><p>${esc(f.clarity_feedback || '')}</p>${stressTags ? `<p>Stress: ${stressTags}</p>` : ''}${f.natural_upgrade ? `<p class="ai-model-line"><em>Upgrade:</em> ${esc(f.natural_upgrade)}</p>` : ''}</div>
    </div>
    ${pronHtml}
    ${sc.needed && sc.masri_hint ? `<div class="lesson-help ai-masri" dir="rtl" lang="ar-EG"><strong>تلميح بالمصري:</strong> ${esc(sc.masri_hint)}${sc.english_starter ? `<div dir="ltr" lang="en"><small>Starter: <em>${esc(sc.english_starter)}</em></small></div>` : ''}</div>` : ''}
  </div>`;
}
async function openSynthesizedReview() {
  const btn = document.querySelector('#synthesize-review');
  if (btn) btn.disabled = true;
  try {
    const data = await window.OpenVoiceAI.synthesizeReview(masri ? 'ar-EG' : 'en');
    const l = data.lesson;
    content.innerHTML = `<div class="lesson-top"><span class="label" data-english dir="ltr" lang="en">AI Adaptive Review · Target: ${esc((l.target_error_categories || []).join(', '))}</span><form method="dialog"><button class="icon" aria-label="Close lesson">×</button></form></div>
    <div class="coach"><img src="${expression(l.pal_id || 'pip', 'greeting')}" alt="${esc(pals[l.pal_id || 'pip'][0])}"><div><h2 id="lesson-title">${esc(masri ? l.masri_title : l.title)}</h2><p data-english dir="ltr" lang="en">${esc(l.scenario_context)}</p></div></div>
    <div class="model"><p data-english dir="ltr" lang="en">${esc(l.model_response)}</p></div>
    <fieldset><legend data-english dir="ltr" lang="en">${esc(l.check_question)}</legend>${(l.check_options || []).map((opt, i) => `<button class="choice" data-english dir="ltr" lang="en" data-synth-opt="${i}">${esc(opt)}</button>`).join('')}</fieldset>
    <p id="synth-feedback" role="status"></p>
    <section id="synth-apply" hidden><h3>${masri ? 'دورك' : 'Your turn'}</h3><p data-english dir="ltr" lang="en">${esc(l.prompt)}</p><p class="lesson-help" dir="rtl" lang="ar-EG">${esc(l.masri_hint)}</p><textarea id="synth-response" dir="auto" lang="en" rows="3"></textarea><button class="button" type="button" id="synth-eval">${masri ? 'اسأل الشخصيات' : 'Check with AI Pals'}</button><div id="synth-ai-out"></div></section>`;
    for (const optBtn of content.querySelectorAll('[data-synth-opt]')) {
      optBtn.onclick = () => {
        const right = Number(optBtn.dataset.synthOpt) === l.correct_index;
        content.querySelector('#synth-feedback').textContent = right ? (masri ? '✓ تمام! جرّب تستخدمه دلوقتي.' : '✓ Spot on! Now try your own response.') : (masri ? 'جرّب تاني.' : 'Try again — look at the model above.');
        if (right) {
          optBtn.classList.add('right');
          for (const b of content.querySelectorAll('[data-synth-opt]')) b.disabled = true;
          content.querySelector('#synth-apply').hidden = false;
        }
      };
    }
    content.querySelector('#synth-eval').onclick = async () => {
      const text = content.querySelector('#synth-response').value.trim();
      if (!text) return;
      const out = content.querySelector('#synth-ai-out');
      out.innerHTML = `<p class="ai-loading" data-english dir="ltr" lang="en">Evaluating your targeted review…</p>`;
      const res = await window.OpenVoiceAI.evaluateLesson('intro', text, masri ? 'ar-EG' : 'en');
      out.innerHTML = renderAIFeedbackCard(res);
    };
    dialog.showModal();
  } catch {
    if (btn) btn.textContent = masri ? 'تعذّر توليد التحدّي' : 'Could not generate challenge';
  } finally {
    if (btn) btn.disabled = false;
  }
}
async function hydrateAIMemory() {
  const body = document.querySelector('#ai-memory-body');
  if (!body) return;
  try {
    const [profile, telemetry] = await Promise.all([window.OpenVoiceAI.getProfile(), window.OpenVoiceAI.getTelemetry()]);
    const errs = profile.top_error_patterns || [];
    const errHtml = errs.length
      ? `<div class="ai-error-list">${errs.map(e => `<div class="ai-error-row"><div><strong>${esc(e.category)}</strong>${e.is_l1_arabic_transfer ? ' <span class="ai-tag">L1→L2</span>' : ''}<br><small>Seen ${e.count}× · Latest: ${esc(e.latest_example)} → ${esc(e.latest_correction)}</small></div><div class="ai-mastery"><progress value="${Math.round(e.mastery_score * 100)}" max="100"></progress><span>${Math.round(e.mastery_score * 100)}%</span></div></div>`).join('')}</div>`
      : `<p>Complete a lesson with AI feedback to populate your semantic L1→L2 error graph.</p>`;
    const tierSummary = Object.entries(telemetry.by_tier || {}).map(([tier, s]) => `${esc(tier)}: ${s.calls} calls (${Math.round(s.avg_latency_ms)} ms avg)`).join(' · ');
    body.innerHTML = `<div class="stats ai-stats"><div><strong>${esc(profile.profile?.estimated_cefr || 'A2')}</strong> estimated CEFR</div><div><strong>${telemetry.total_runs || 0}</strong> agent runs</div><div><strong>${Math.round(telemetry.p50_latency_ms || 0)} ms</strong> P50</div><div><strong>${Math.round(telemetry.p95_latency_ms || 0)} ms</strong> P95</div><div><strong>$${Number(telemetry.total_cost_usd || 0).toFixed(5)}</strong> total cost</div></div>${errHtml}${tierSummary ? `<p class="ai-telemetry-line"><small>Model tiers — ${tierSummary}</small></p>` : ''}`;
  } catch {
    body.textContent = 'AI telemetry is unavailable right now.';
  }
}
const language = document.querySelector('#language');
const localizedShell = [...document.querySelectorAll('nav a, .skip, footer')].map(el=>[el,el.textContent]);
function updateLocale() {
  document.documentElement.lang = masri ? 'ar-EG' : 'en';
  document.documentElement.dir = masri ? 'rtl' : 'ltr';
  language.textContent = masri ? 'English' : 'مصري';
  language.setAttribute('lang',masri ? 'en' : 'ar-EG');
  document.title = masri ? 'Open Voice · تمرين إنجليزي' : 'Open Voice · English practice';
  for (const [node,label] of localizedShell) node.textContent = tr(label);
}
language.onclick = () => {
  masri = !masri;
  try { localStorage.setItem('open-voice-language',masri ? 'ar-EG' : 'en'); } catch {}
  updateLocale();
  render();
};
updateLocale();
window.addEventListener('hashchange', () => { if (location.hash === '#main') return; render(); window.scrollTo(0,0); main.focus({preventScroll:true}); });
window.addEventListener('pageshow', render);
render();
if (window.OpenVoiceAI) {
  window.OpenVoiceAI.checkHealth().then(ok => {
    if (ok && !dialog.open) render();
  });
}
