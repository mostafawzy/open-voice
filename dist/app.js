'use strict';
const scenarios = [
  {id:'opinion',title:'Say what you think',topic:'University life',time:5,prompt:'Your student club has enough time for one activity next month: a guest talk or a hands-on workshop. What would you choose, and why?',example:'I’d choose the workshop because students can practice what they learn. For example, we could ask them to finish a small task in pairs.',follow:'Some members are worried your choice will exclude beginners. How would you make it work for them?'},
  {id:'interview',title:'Own your part of the project',topic:'Interview practice',time:6,prompt:'Tell me about a university project. What did you personally contribute, and why did you choose that approach?',example:'I built the registration form because the team needed a way to capture attendance. I tested it with three classmates before we shared it.',follow:'Imagine you’re explaining that contribution to someone outside your field. What impact would you highlight?'},
  {id:'team',title:'Speak up about a deadline',topic:'Team communication',time:6,prompt:'Your team has promised a full demo by Friday, but one feature is still unreliable. What would you recommend to your manager, and why?',example:'I recommend we show the features we’ve tested because the client needs a reliable demo. I can send a new date for the missing feature after checking with the team.',follow:'The manager says the client specifically asked to see the unreliable feature. What would you clarify or propose?'}
];
const chapters = [
  ['Find your voice','Listen closely, summarize a message, and give your opinion.','opinion'],
  ['Think and decide','Compare options and adapt when someone challenges your reasoning.','team'],
  ['Present yourself','Explain your contribution and respond to an interview follow-up.','interview'],
  ['Work with people','Practice active listening, feedback, and respectful disagreement.'],
  ['Take initiative','Flag risks, manage priorities, and make realistic commitments.'],
  ['Navigate work culture','Adapt to different teams and handle professional dilemmas.'],
  ['Deliver a project','Build a capstone and defend a decision in live Q&A.']
];
const screen = document.querySelector('#screen');
const dialog = document.querySelector('#lesson');
const body = document.querySelector('#lessonBody');
const key = 'open-voice-journey-v2';
let attempts = [];
let storageAvailable = true;
try { const raw = JSON.parse(localStorage.getItem(key)); if (Array.isArray(raw)) attempts = raw; } catch { storageAvailable = false; }
const finished = id => attempts.some(attempt => attempt.id === id);
const escapeText = value => String(value).replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const startButton = (id, label) => '<button class="btn" data-start="' + id + '">' + label + '</button>';
function render() {
  const section = ['today','journey','practice','career','progress'].find(view => '#' + view === location.hash) || 'today';
  document.querySelectorAll('nav a').forEach(link => {
    if (link.hash === '#' + section) link.setAttribute('aria-current','page');
    else link.removeAttribute('aria-current');
  });
  const next = scenarios.find(item => !finished(item.id)) || scenarios[0];
  const cards = scenarios.map(item => '<article class="card"><p class="small">' + item.topic + ' · ' + item.time + ' min</p><h2>' + item.title + '</h2>' + startButton(item.id, finished(item.id) ? 'Practice again' : 'Start practice') + '</article>').join('');
  const pages = {
    today:'<section class="hero"><div><p class="small">Today’s practice · ' + next.time + ' min</p><h1>' + next.title + '.</h1><p>Listen to a situation, share your view, and see how the conversation changes.</p>' + startButton(next.id, 'Start practice') + '</div><div class="art" aria-hidden="true"><span class="echo">✦</span><span class="bubble">•••</span><span class="spark">✧</span></div></section><section class="section grid"><article class="card"><h2>Your journey</h2><p>See how a short speaking task leads to interviews, teamwork, and your final project.</p><a class="btn secondary" href="#journey">Open journey</a></article><article class="card"><h2>Career RAG Studio</h2><p>Upload your CV &amp; target JD for grounded mock interviews with faithfulness auditing.</p><a class="btn secondary" href="#career">Open Career RAG</a></article></section>',
    journey:'<h1>Your journey</h1><p class="muted">Open a chapter to see what you’ll practice.</p><ol class="path">' + chapters.map(([title,description,id], index) => '<li><span class="node">' + (id && finished(id) ? '✓' : index + 1) + '</span><details class="card"' + (index === 0 ? ' open' : '') + '><summary>' + title + '</summary><p>' + description + '</p>' + (id ? startButton(id, finished(id) ? 'Practice again' : 'Start practice') : '<span class="status">Planned chapter</span>') + '</details></li>').join('') + '</ol>',
    practice:'<h1>Practice</h1><p class="muted">Choose a situation you want to get better at.</p><section class="grid">' + cards + '<article class="card"><p class="small">Agentic Career RAG</p><h2>CV &times; JD Mock Interview</h2><p>Index your CV and target Job Description for hybrid BM25 + vector grounded interview drills.</p><a class="btn secondary" href="#career">Open Career RAG</a></article><article class="card"><p class="small">Listening Lab</p><h2>Summarize a voice note</h2><p>Work out which room fits a student event and adapt when the budget changes.</p><a class="btn secondary" href="listening.html">Open listening lesson</a></article></section>',
    career:'<h1>Career RAG Interview Studio</h1><p class="muted">Index your CV and target Job Description (SQLite FTS5 BM25 + dense vector RRF) to synthesize grounded STAR interview drills and verify answer faithfulness.</p><div id="careerStudio"><p class="small">Checking AI backend…</p></div>',
    progress:'<h1>Your progress</h1><p class="muted">' + (storageAvailable ? 'Written reflections and transcripts are saved in this browser. Recordings are available during the lesson.' : 'Storage is unavailable. Progress is available for this visit.') + '</p>' + (!attempts.length ? '<div class="empty"><h2>Your first attempt starts here</h2><p>Finish a scenario to see your responses and the skill you practiced.</p><a class="btn" href="#today">Find a practice</a></div>' : '<section class="grid">' + scenarios.filter(item => finished(item.id)).map(item => {
      const latest = [...attempts].reverse().find(attempt => attempt.id === item.id);
      return '<article class="card"><p class="small">' + item.topic + ' · Completed practice</p><h2>' + item.title + '</h2><details><summary>View your latest responses</summary><p class="attempt"><strong>First response</strong><br>' + escapeText(latest.first) + '</p><p class="attempt"><strong>Follow-up response</strong><br>' + escapeText(latest.second) + '</p><p class="attempt"><strong>Revision</strong><br>' + escapeText(latest.revision) + '</p></details>' + startButton(item.id,'Practice again') + '</article>';
    }).join('') + '</section>')
  };
  screen.innerHTML = pages[section];
  if (section === 'career') initCareerStudio();
}
let scenario, initial, followup, note, audioUrl, recording, capture;
let generation = 0;
let aiSessionId = null;
let aiHistory = [];
let aiGoals = [];
let aiAchieved = [];
let liveVoiceHandle = null;
let lastPronunciation = null;
const activeLocale = () => { try { return localStorage.getItem('open-voice-language') === 'ar-EG' ? 'ar-EG' : 'en'; } catch { return 'en'; } };
function stopLiveVoice() {
  if (liveVoiceHandle) {
    try { liveVoiceHandle.close(); } catch {}
    liveVoiceHandle = null;
  }
}
async function start(id) {
  scenario = scenarios.find(item => item.id === id);
  if (!scenario) return;
  stopLiveVoice();
  initial = followup = note = '';
  scenarioReply = '';
  aiSessionId = null;
  aiHistory = [];
  aiGoals = [];
  aiAchieved = [];
  lastPronunciation = null;
  dialog.showModal();
  if (window.OpenVoiceAI) {
    const ok = await window.OpenVoiceAI.checkHealth();
    if (ok) {
      try {
        const session = await window.OpenVoiceAI.startSession({
          mode: 'conversation',
          itemId: scenario.id,
          locale: activeLocale(),
        });
        aiSessionId = session.session_id;
        aiGoals = session.goals || [];
        aiHistory = [{role:'assistant', content: session.opening_prompt, pal: session.pal_name || 'AI Pal'}];
        renderAISession(session);
        return;
      } catch {
        aiSessionId = null;
      }
    }
  }
  showStep(0);
}
function renderAISession(session, lastTurn = null) {
  stopCapture();
  document.querySelector('#lessonLabel').textContent = `Live AI · ${scenario.topic} · ${session.pal_name || 'Pal'}`;
  const goalsHtml = aiGoals.length
    ? `<div class="ai-goals">${aiGoals.map(g => `<span class="ai-goal ${aiAchieved.includes(g)?'met':''}">${aiAchieved.includes(g)?'✓ ':''}${escapeText(g)}</span>`).join('')}</div>`
    : '';
  const chatHtml = aiHistory.map(m =>
    `<div class="ai-msg ${m.role === 'user' ? 'user' : 'bot'}"><small>${escapeText(m.role === 'user' ? 'You' : (m.pal || 'Pal'))}</small><p>${escapeText(m.content)}</p></div>`
  ).join('');
  let diagHtml = '';
  if (lastTurn) {
    const g = lastTurn.diagnostics?.grammar || {};
    const a = lastTurn.diagnostics?.argument || {};
    const f = lastTurn.diagnostics?.fluency || {};
    const sc = lastTurn.bilingual_scaffold || {};
    const pronHtml = lastPronunciation
      ? `<div class="ai-pron-line"><strong>Milo Acoustic (${Math.round((lastPronunciation.overall_score || 0) * 100)}%)</strong> · ${Math.round(lastPronunciation.words_per_minute || 0)} WPM (${escapeText(lastPronunciation.pacing_verdict)}) · SNR ${lastPronunciation.snr_db} dB — ${escapeText(lastPronunciation.milo_coaching_en || '')}</div>`
      : '';
    diagHtml = `<div class="ai-rubric">
      <div class="ai-rubric-head"><strong>Score ${Math.round((lastTurn.overall_score || 0) * 100)}%</strong><span>CEFR ${escapeText(a.estimated_cefr || 'A2')}</span><span class="ai-lat">${Math.round(lastTurn.total_latency_ms || 0)} ms</span></div>
      <div class="ai-rubric-grid">
        <div><strong>Pip (Grammar ${Math.round((g.score || 0) * 100)}%)</strong><br>${escapeText(g.tip || g.praise || '')}</div>
        <div><strong>Finn (Structure ${Math.round((a.score || 0) * 100)}%)</strong><br>${escapeText(a.next_improvement || a.strength || '')}</div>
        <div><strong>Milo (Fluency ${Math.round((f.score || 0) * 100)}%)</strong><br>${escapeText(f.clarity_feedback || '')}</div>
      </div>
      ${pronHtml}
      ${sc.needed && sc.masri_hint ? `<p class="ai-masri" dir="rtl" lang="ar-EG"><strong>تلميح بالمصري:</strong> ${escapeText(sc.masri_hint)}</p>` : ''}
    </div>`;
  }
  const voiceActive = Boolean(liveVoiceHandle);
  const voiceBarHtml = `<div class="ai-voice-bar ${voiceActive ? 'on' : ''}" id="liveVoiceBar" ${voiceActive ? '' : 'hidden'}>
    <span class="ai-voice-dot"></span>
    <span id="liveVoiceStatus">Duplex voice connected — speak naturally or talk over the AI to barge in.</span>
    <button type="button" class="btn secondary ai-mini-btn" id="bargeInBtn">Barge-in</button>
    <button type="button" class="btn secondary ai-mini-btn" id="commitVoiceBtn">End turn</button>
  </div>`;
  const doneBtn = `<button type="button" class="btn secondary" id="aiFinish">Finish &amp; save</button>`;
  body.innerHTML = `<h2 id="lessonTitle">${escapeText(scenario.title)}</h2>
    ${goalsHtml}
    <div class="ai-chat" id="aiChat">${chatHtml}</div>
    ${voiceBarHtml}
    <div class="ai-pipeline" id="aiPipeline" aria-live="polite"></div>
    ${diagHtml}
    <form id="aiForm">
      <div class="actions">
        <button type="button" class="btn secondary" id="toggleLiveVoice">${voiceActive ? 'Stop Duplex Voice' : 'Live Duplex Voice (Barge-in)'}</button>
        <button type="button" class="btn secondary" id="listenLast">Play last reply</button>
        <button type="button" class="btn secondary" id="record">Record clip</button>
      </div>
      <audio class="record" controls hidden></audio>
      <p class="message" role="status"></p>
      <label for="answer">Your turn in English</label>
      <textarea id="answer" required maxlength="1600" placeholder="Type here or activate Live Duplex Voice above to stream 16kHz audio with VAD &amp; barge-in."></textarea>
      <div class="actions">
        <button class="btn" id="aiSend">${lastTurn?.session_complete ? 'Send another reply' : 'Send reply'}</button>
        ${doneBtn}
      </div>
    </form>`;
  const status = body.querySelector('[role=status]');
  const lastBot = [...aiHistory].reverse().find(m => m.role === 'assistant');
  body.querySelector('#listenLast').onclick = () => { if (lastBot) speak(lastBot.content, status); };
  const record = body.querySelector('#record');
  record.onclick = () => toggleRecording(record, status, body.querySelector('audio'));
  const chat = body.querySelector('#aiChat');
  chat.scrollTop = chat.scrollHeight;

  const pipe = body.querySelector('#aiPipeline');
  const badges = {};
  const mark = (name, label) => {
    if (!pipe.isConnected) return;
    if (!badges[name]) {
      const el = document.createElement('span');
      el.className = 'ai-node-pill';
      pipe.appendChild(el);
      badges[name] = el;
    }
    badges[name].textContent = '✓ ' + label;
  };
  const nodeLabels = {
    orchestrator: 'Orchestrator',
    guardrails: 'Guardrails',
    dispatch: 'Parallel fan-out',
    roleplay_actor: session.pal_name || 'Actor',
    pip_grammar: 'Pip',
    finn_argument: 'Finn',
    milo_fluency: 'Milo',
    bilingual_scaffold: 'Masri Hint',
    memory_consolidator: 'Memory',
    safe_redirect: 'Safe Redirect',
  };

  const liveBtn = body.querySelector('#toggleLiveVoice');
  const bargeBtn = body.querySelector('#bargeInBtn');
  const commitBtn = body.querySelector('#commitVoiceBtn');
  if (bargeBtn) bargeBtn.onclick = () => liveVoiceHandle?.bargeIn();
  if (commitBtn) commitBtn.onclick = () => liveVoiceHandle?.commitTurn(body.querySelector('#answer')?.value.trim());

  liveBtn.onclick = async () => {
    if (liveVoiceHandle) {
      stopLiveVoice();
      renderAISession(session, lastTurn);
      return;
    }
    liveBtn.disabled = true;
    try {
      let pendingTranscript = '';
      liveVoiceHandle = await window.OpenVoiceAI.startLiveVoice({
        sessionId: aiSessionId,
        mode: 'conversation',
        itemId: scenario.id,
        locale: activeLocale(),
        onEvent: msg => {
          const vStat = body.querySelector('#liveVoiceStatus');
          if (msg.type === 'vad.state' && msg.state === 'speech_start') {
            if (vStat) vStat.textContent = `Listening (${Math.round(msg.rms_dbfs)} dBFS)…`;
          } else if (msg.type === 'vad.level') {
            if (vStat) vStat.textContent = `Speaking · ${Math.round(msg.rms_dbfs)} dBFS (${Math.round(msg.speech_duration_ms)} ms)`;
          } else if (msg.type === 'barge_in_ack') {
            if (vStat) vStat.textContent = 'Barge-in acknowledged — assistant muted, listening to you!';
          } else if (msg.type === 'stt.transcript') {
            pendingTranscript = msg.text || '';
            if (vStat) vStat.textContent = `Transcribed (${Math.round(msg.latency_ms)} ms): “${pendingTranscript}”`;
          } else if (msg.type === 'agent.event' && msg.event === 'node_update') {
            mark(msg.data.node, nodeLabels[msg.data.node] || msg.data.node);
          } else if (msg.type === 'pronunciation.score') {
            lastPronunciation = msg.report;
          } else if (msg.type === 'agent.complete' && msg.turn) {
            if (pendingTranscript) aiHistory.push({role:'user', content: pendingTranscript});
            aiHistory.push({role:'assistant', content: msg.turn.reply, pal: session.pal_name || 'Pal'});
            aiAchieved = msg.turn.goals_achieved || aiAchieved;
            renderAISession(session, msg.turn);
          }
        },
      });
      renderAISession(session, lastTurn);
    } catch {
      liveVoiceHandle = null;
      status.textContent = 'Microphone unavailable for duplex streaming — type your response below.';
      liveBtn.disabled = false;
    }
  };

  body.querySelector('#aiFinish').onclick = () => {
    stopLiveVoice();
    const userMsgs = aiHistory.filter(m => m.role === 'user').map(m => m.content);
    if (userMsgs.length) {
      attempts = [
        ...attempts.filter(item => item.id !== scenario.id),
        {
          id: scenario.id,
          first: userMsgs[0] || '',
          second: userMsgs[1] || '',
          revision: userMsgs[userMsgs.length - 1] || '',
        },
      ];
      try { localStorage.setItem(key, JSON.stringify(attempts)); } catch { storageAvailable = false; }
      render();
    }
    dialog.close();
    location.hash = 'progress';
  };
  const field = body.querySelector('#answer');
  field.focus();
  body.querySelector('#aiForm').onsubmit = async event => {
    event.preventDefault();
    const answer = field.value.trim();
    if (!answer) return;
    if (!initial) initial = answer;
    else if (!scenarioReply) scenarioReply = answer;
    const sendBtn = body.querySelector('#aiSend');
    sendBtn.disabled = true;
    pipe.innerHTML = '';
    try {
      const turn = await window.OpenVoiceAI.streamTurn(
        aiSessionId,
        { mode: 'conversation', itemId: scenario.id, userInput: answer, locale: activeLocale() },
        (evt, data) => {
          if (evt === 'node_update') {
            mark(data.node, nodeLabels[data.node] || data.node);
          }
        }
      );
      if (turn) {
        aiHistory.push({role:'user', content: answer});
        aiHistory.push({role:'assistant', content: turn.reply, pal: session.pal_name || 'Pal'});
        aiAchieved = turn.goals_achieved || aiAchieved;
        renderAISession(session, turn);
      }
    } catch {
      status.textContent = 'Connection lost — switching to local offline practice.';
      sendBtn.disabled = false;
    }
  };
}
function coach(item, answer) {
  const reason = /\b(because|since|so that|the reason|as a result)\b/i.test(answer);
  const example = /\b(for example|for instance|such as|specifically)\b/i.test(answer);
  if (item.id === 'interview' && !/\b(I|my)\b/i.test(answer)) return ['Which part did you personally build or decide? Tell me one thing you did.', 'Make your own contribution clear. Start with “I…” and name the action you took.'];
  if (!reason) return ['What is the main reason for your answer? Give me one detail that supports it.', 'Try linking your choice to a reason with “because”. If your reason is already there, make the link explicit.'];
  if (!example) return ['Can you give me one concrete example of what that would look like?', 'Add one example that makes your reason easier to picture.'];
  return [item.follow,'You included a reason and an example. Make the next step explicit in your revised response.'];
}
function speak(text, status) {
  if (!window.speechSynthesis || !window.SpeechSynthesisUtterance) { status.textContent = 'Audio is unavailable. Open the transcript to continue.'; return; }
  const message = new SpeechSynthesisUtterance(text);
  message.lang = 'en-GB';
  message.rate = 0.9;
  message.onerror = e => { if (e.error !== 'canceled' && e.error !== 'interrupted') status.textContent = 'Audio is unavailable. Open the transcript to continue.'; };
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(message);
}
function stopCapture() {
  generation++;
  if (recording?.state === 'recording') recording.stop();
  capture?.getTracks().forEach(track => track.stop());
  recording = capture = null;
  if (audioUrl) URL.revokeObjectURL(audioUrl);
  audioUrl = null;
  window.speechSynthesis?.cancel();
}
async function toggleRecording(button, status, audio) {
  if (recording?.state === 'recording') { recording.stop(); button.textContent = 'Record again'; return; }
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) { status.textContent = 'Recording is unavailable on this device. You can type your response.'; return; }
  const current = generation;
  button.disabled = true;
  try {
    const stream = await navigator.mediaDevices.getUserMedia({audio:true});
    if (current !== generation || !dialog.open) { stream.getTracks().forEach(track => track.stop()); return; }
    capture = stream;
    const recorder = new MediaRecorder(stream);
    const chunks = [];
    recording = recorder;
    recorder.ondataavailable = event => { if (event.data.size) chunks.push(event.data); };
    recorder.onstop = () => {
      stream.getTracks().forEach(track => track.stop());
      if (current !== generation || recorder !== recording) return;
      if (audioUrl) URL.revokeObjectURL(audioUrl);
      if (!chunks.length) { status.textContent = 'No audio was captured. Try again or type your response.'; return; }
      audioUrl = URL.createObjectURL(new Blob(chunks,{type:recorder.mimeType}));
      audio.src = audioUrl;
      audio.hidden = false;
      status.textContent = 'Play your recording back, then type the key points below.';
    };
    recorder.start();
    button.textContent = 'Stop recording';
    status.textContent = 'Recording…';
  } catch {
    capture?.getTracks().forEach(track => track.stop());
    status.textContent = 'Microphone unavailable. You can type your response.';
  } finally { button.disabled = false; }
}
function showStep(step) {
  stopCapture();
  document.querySelector('#lessonLabel').textContent = step === 3 ? 'Practice complete' : 'Step ' + (step + 1) + ' of 3 · ' + scenario.topic;
  if (step === 3) {
    body.innerHTML = '<h2 id="lessonTitle">You finished the conversation.</h2><p>Try the same skill in a different setting next time.</p><button id="viewProgress" class="btn">View progress</button>';
    body.querySelector('button').onclick = () => { dialog.close(); location.hash = 'progress'; };
    body.querySelector('button').focus();
    return;
  }
  const prompt = step === 0 ? scenario.prompt : step === 1 ? followup : '';
  body.innerHTML = '<h2 id="lessonTitle">' + ['Listen and share your view','Handle the follow-up','Try it once more'][step] + '</h2>' +
    (prompt ? '<button class="btn secondary" id="listen">Play prompt</button><details><summary>Read the prompt</summary><p class="prompt" id="promptText"></p></details>' :
    '<p class="prompt" id="note"></p><details><summary>See an example</summary><p>' + scenario.example + '</p></details>') +
    '<form><div class="actions"><button type="button" class="btn secondary" id="record">Record my voice</button></div><audio class="record" controls hidden></audio><p class="message" role="status"></p><label for="answer">' + (step === 2 ? 'Your revised response' : 'What you said or would say') + '</label><textarea id="answer" required maxlength="1600" placeholder="Type your answer or the key points from your recording."></textarea><p class="small">Your written response guides the follow-up. Audio is available for playback in this step.</p><button class="btn">' + (step < 2 ? 'Continue' : 'Finish practice') + '</button></form>';
  const status = body.querySelector('[role=status]');
  if (prompt) {
    body.querySelector('#promptText').textContent = prompt;
    body.querySelector('#listen').onclick = () => speak(prompt,status);
  } else body.querySelector('#note').textContent = note;
  const record = body.querySelector('#record');
  record.onclick = () => toggleRecording(record,status,body.querySelector('audio'));
  const field = body.querySelector('textarea');
  field.oninput = () => field.setCustomValidity('');
  body.querySelector('form').onsubmit = event => {
    event.preventDefault();
    const answer = field.value.trim();
    if (!answer) { field.setCustomValidity('Write an answer before continuing.'); field.reportValidity(); return; }
    if (step === 0) { initial = answer; [followup,note] = coach(scenario,answer); }
    if (step === 1) scenarioReply = answer;
    if (step === 2) {
      attempts = [...attempts.filter(item => item.id !== scenario.id), {id:scenario.id,first:initial,second:scenarioReply,revision:answer}];
      try { localStorage.setItem(key,JSON.stringify(attempts)); } catch { storageAvailable = false; }
      render();
    }
    showStep(step + 1);
  };
  const title = body.querySelector('h2');
  title.tabIndex = -1;
  title.focus();
}
let scenarioReply = '';
let currentDrill = null;
async function initCareerStudio() {
  const host = document.querySelector('#careerStudio');
  if (!host) return;
  const ok = window.OpenVoiceAI ? await window.OpenVoiceAI.checkHealth() : false;
  if (!ok) {
    host.innerHTML = `<article class="card"><h2>Backend offline</h2><p class="muted">Career RAG requires the local FastAPI server. Start it with <code>uvicorn open_voice.api.app:app --port 8000</code> and reload this page.</p></article>`;
    return;
  }
  host.innerHTML = `<section class="grid">
    <article class="card">
      <p class="small">1 · Index career documents</p>
      <h2>CV &amp; Job Description</h2>
      <form id="ragIngestForm">
        <label for="ragKind">Document type</label>
        <select id="ragKind" style="width:100%;padding:8px;margin:4px 0 10px;border-radius:8px;border:1px solid #c9c3b6">
          <option value="cv">CV / Resume</option>
          <option value="job_description">Target Job Description (JD)</option>
          <option value="project_notes">Project Notes</option>
        </select>
        <label for="ragTitle">Title</label>
        <input id="ragTitle" required maxlength="140" placeholder="e.g., Applied AI Engineer CV" style="width:100%;padding:8px;margin:4px 0 10px;border-radius:8px;border:1px solid #c9c3b6">
        <label for="ragContent">Paste text (markdown or bullets)</label>
        <textarea id="ragContent" required maxlength="25000" placeholder="Paste your CV or target Job Description…"></textarea>
        <div class="actions">
          <button class="btn" type="submit">Index into Career RAG</button>
          <button class="btn secondary" type="button" id="ragLoadSample">Load sample AI Engineer CV &amp; JD</button>
        </div>
        <p class="small" id="ragIngestStatus" role="status"></p>
      </form>
      <div id="ragDocList" style="margin-top:12px"></div>
    </article>
    <article class="card">
      <p class="small">2 · Grounded STAR mock interview &amp; verification</p>
      <h2>Prepare &amp; Verify</h2>
      <label for="ragFocus">Optional focus topic</label>
      <input id="ragFocus" maxlength="200" placeholder="e.g., latency optimization, hybrid RAG, LangGraph" style="width:100%;padding:8px;margin:4px 0 10px;border-radius:8px;border:1px solid #c9c3b6">
      <div class="actions">
        <button class="btn" type="button" id="ragPrepBtn">Prepare Grounded Drill</button>
      </div>
      <div id="ragDrillBox" style="margin-top:14px"></div>
      <form id="ragVerifyForm" hidden style="margin-top:14px">
        <label for="ragAnswer">Your interview answer</label>
        <textarea id="ragAnswer" required maxlength="3500" placeholder="Answer using STAR + real metrics from your CV…"></textarea>
        <div class="actions">
          <button class="btn" type="submit">Verify Faithfulness &amp; JD Alignment</button>
        </div>
      </form>
      <div id="ragVerifyBox" style="margin-top:14px"></div>
    </article>
  </section>`;

  const refreshDocs = async () => {
    const box = host.querySelector('#ragDocList');
    try {
      const data = await window.OpenVoiceAI.listCareerDocuments();
      if (!data.documents.length) {
        box.innerHTML = '<p class="small muted">No documents indexed yet. Paste a CV and JD or load the sample.</p>';
        return;
      }
      box.innerHTML = data.documents.map(d =>
        `<div class="ai-rubric" style="margin-top:8px"><div class="ai-rubric-head"><strong>${escapeText(d.title)}</strong><span>${escapeText(d.doc_kind)} · ${d.chunk_count} chunks</span><button type="button" class="btn secondary ai-mini-btn" data-del-doc="${escapeText(d.doc_id)}">Remove</button></div><p class="small">Skills: ${escapeText((d.extracted_skills || []).slice(0, 8).join(', ') || 'none detected')}</p></div>`
      ).join('');
      box.querySelectorAll('[data-del-doc]').forEach(btn => {
        btn.onclick = async () => {
          await window.OpenVoiceAI.deleteCareerDocument(btn.dataset.delDoc);
          refreshDocs();
        };
      });
    } catch {
      box.innerHTML = '<p class="small muted">Could not load indexed documents.</p>';
    }
  };

  host.querySelector('#ragIngestForm').onsubmit = async ev => {
    ev.preventDefault();
    const status = host.querySelector('#ragIngestStatus');
    status.textContent = 'Chunking and indexing into FTS5 + vector store…';
    try {
      const doc = await window.OpenVoiceAI.ingestCareerDocument({
        docKind: host.querySelector('#ragKind').value,
        title: host.querySelector('#ragTitle').value.trim(),
        content: host.querySelector('#ragContent').value.trim(),
      });
      status.textContent = `Indexed "${doc.title}" (${doc.chunk_count} chunks, ${(doc.extracted_skills || []).length} skills).`;
      host.querySelector('#ragTitle').value = '';
      host.querySelector('#ragContent').value = '';
      refreshDocs();
    } catch (err) {
      status.textContent = 'Index failed: ' + (err.message || 'error');
    }
  };

  host.querySelector('#ragLoadSample').onclick = async () => {
    const status = host.querySelector('#ragIngestStatus');
    status.textContent = 'Indexing sample CV and JD…';
    try {
      await window.OpenVoiceAI.ingestCareerDocument({
        docKind: 'cv',
        title: 'Sample Applied AI Engineer CV',
        content: '# Experience\n- Built a LangGraph multi-agent voice tutor in Python and FastAPI serving 12,000 monthly learners, cutting p95 latency by 42%.\n- Engineered a hybrid BM25 + dense vector RAG pipeline with SQLite FTS5 and RRF, boosting Recall@3 by 28%.\n- Deployed with Docker, OpenTelemetry tracing, and automated pytest CI/CD.',
      });
      await window.OpenVoiceAI.ingestCareerDocument({
        docKind: 'job_description',
        title: 'Sample Senior Applied AI Engineer JD',
        content: '# Requirements\n- Production Python, FastAPI, and LangGraph multi-agent orchestration.\n- Hybrid RAG (BM25 + vector search), evaluation harnesses, and latency optimization.\n- Docker, CI/CD, and OpenTelemetry observability.',
      });
      status.textContent = 'Sample CV & JD indexed! Click "Prepare Grounded Drill" on the right.';
      refreshDocs();
    } catch (err) {
      status.textContent = 'Sample load failed: ' + (err.message || 'error');
    }
  };

  host.querySelector('#ragPrepBtn').onclick = async () => {
    const box = host.querySelector('#ragDrillBox');
    box.innerHTML = '<p class="small">Running hybrid RRF retrieval over your CV &times; JD…</p>';
    try {
      const drill = await window.OpenVoiceAI.prepareInterviewDrill({
        focusTopic: host.querySelector('#ragFocus').value.trim(),
        locale: activeLocale(),
      });
      currentDrill = drill;
      const factsHtml = (drill.suggested_cv_facts || []).length
        ? `<p class="small"><strong>Suggested CV facts to cite:</strong> ${drill.suggested_cv_facts.map(escapeText).join(' · ')}</p>`
        : '';
      box.innerHTML = `<div class="ai-rubric">
        <div class="ai-rubric-head"><strong>${escapeText(drill.title)}</strong><span>${(drill.cited_cv_chunk_ids || []).length} CV chunks cited</span></div>
        <p><strong>Question:</strong> ${escapeText(drill.question)}</p>
        <p class="small"><strong>Follow-up probe:</strong> ${escapeText(drill.follow_up_probe)}</p>
        ${factsHtml}
        ${drill.masri_coaching_hint ? `<p class="ai-masri" dir="rtl" lang="ar-EG"><strong>تلميح بالمصري:</strong> ${escapeText(drill.masri_coaching_hint)}</p>` : ''}
      </div>`;
      host.querySelector('#ragVerifyForm').hidden = false;
      host.querySelector('#ragVerifyBox').innerHTML = '';
    } catch (err) {
      box.innerHTML = `<p class="small">Could not prepare drill: ${escapeText(err.message || 'error')}</p>`;
    }
  };

  host.querySelector('#ragVerifyForm').onsubmit = async ev => {
    ev.preventDefault();
    if (!currentDrill) return;
    const box = host.querySelector('#ragVerifyBox');
    box.innerHTML = '<p class="small">Auditing faithfulness, quantified impact, and JD alignment…</p>';
    try {
      const v = await window.OpenVoiceAI.verifyInterviewAnswer({
        question: currentDrill.question,
        answer: host.querySelector('#ragAnswer').value.trim(),
        locale: activeLocale(),
      });
      const ungroundedHtml = (v.ungrounded_numeric_claims || []).length
        ? `<p class="small" style="color:#8b201a"><strong>Ungrounded numbers (not found in CV):</strong> ${escapeText(v.ungrounded_numeric_claims.join(', '))}</p>`
        : '';
      const missedHtml = (v.missed_high_impact_facts || []).length
        ? `<p class="small"><strong>Missed high-impact CV facts:</strong> ${escapeText(v.missed_high_impact_facts.slice(0, 2).join(' · '))}</p>`
        : '';
      box.innerHTML = `<div class="ai-rubric">
        <div class="ai-rubric-head">
          <strong>Faithfulness ${Math.round((v.faithfulness_score || 0) * 100)}%</strong>
          <span>JD Alignment ${Math.round((v.jd_alignment_score || 0) * 100)}%</span>
          <span>${v.quantified_impact_used ? '✓ Metrics cited' : 'Add metrics'}</span>
        </div>
        <p class="small"><strong>Matched JD skills:</strong> ${escapeText((v.matched_jd_skills || []).join(', ') || 'none')}</p>
        ${(v.missing_jd_skills || []).length ? `<p class="small"><strong>Missing JD skills:</strong> ${escapeText(v.missing_jd_skills.join(', '))}</p>` : ''}
        ${ungroundedHtml}
        ${missedHtml}
        <p><strong>Teddy:</strong> ${escapeText(v.teddy_feedback_en || '')}</p>
        ${v.teddy_feedback_masri ? `<p class="ai-masri" dir="rtl" lang="ar-EG"><strong>تيدي بالمصري:</strong> ${escapeText(v.teddy_feedback_masri)}</p>` : ''}
      </div>`;
    } catch (err) {
      box.innerHTML = `<p class="small">Verification failed: ${escapeText(err.message || 'error')}</p>`;
    }
  };

  refreshDocs();
}
screen.addEventListener('click',event => {
  const button = event.target.closest('[data-start]');
  if (button) start(button.dataset.start);
});
document.querySelector('#close').onclick = () => dialog.close();
dialog.addEventListener('close', () => { stopLiveVoice(); stopCapture(); });
window.addEventListener('hashchange',() => { render(); window.scrollTo(0,0); });
render();
