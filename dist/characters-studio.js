'use strict';
(function () {
  const OVERLAYS = {
    idle: `<circle cx="192" cy="36" r="4" fill="#82c99b" class="ov-pulse"/><circle cx="28" cy="48" r="3" fill="#f3b76b" class="ov-pulse" style="animation-delay:.5s"/>`,
    hearts: `<path class="ov-float-up" d="M188 46c-5-8-16-4-16 4 0 8 16 16 16 16s16-8 16-16c0-8-11-12-16-4z" fill="#f27d9b"/>
      <path class="ov-float-up" style="animation-delay:.45s" d="M36 62c-3.5-5.5-11-2.5-11 3 0 5.5 11 11 11 11s11-5.5 11-11c0-5.5-7.5-8.5-11-3z" fill="#f7a1b7"/>`,
    waves: `<path class="ov-pulse" d="M18 92c-7 10-7 26 0 36" fill="none" stroke="#3b82f6" stroke-width="4" stroke-linecap="round"/>
      <path class="ov-pulse" style="animation-delay:.25s" d="M8 82c-11 16-11 40 0 56" fill="none" stroke="#60a5fa" stroke-width="3.5" stroke-linecap="round"/>
      <path class="ov-pulse" d="M202 92c7 10 7 26 0 36" fill="none" stroke="#3b82f6" stroke-width="4" stroke-linecap="round"/>
      <path class="ov-pulse" style="animation-delay:.25s" d="M212 82c11 16 11 40 0 56" fill="none" stroke="#60a5fa" stroke-width="3.5" stroke-linecap="round"/>`,
    clouds: `<circle cx="166" cy="48" r="5" fill="#cbd5e1" class="ov-pulse"/>
      <circle cx="178" cy="34" r="8" fill="#cbd5e1" class="ov-pulse" style="animation-delay:.2s"/>
      <g class="ov-float-up"><ellipse cx="194" cy="18" rx="18" ry="12" fill="#e2e8f0"/><text x="194" y="23" text-anchor="middle" font-size="14" font-weight="800" fill="#475569">?</text></g>`,
    bulb: `<g class="ov-pulse"><circle cx="188" cy="30" r="14" fill="#fde047" stroke="#eab308" stroke-width="2.5"/>
      <rect x="182" y="44" width="12" height="6" rx="2" fill="#94a3b8"/>
      <line x1="188" y1="6" x2="188" y2="12" stroke="#eab308" stroke-width="3" stroke-linecap="round"/>
      <line x1="208" y1="20" x2="214" y2="16" stroke="#eab308" stroke-width="3" stroke-linecap="round"/>
      <line x1="168" y1="20" x2="162" y2="16" stroke="#eab308" stroke-width="3" stroke-linecap="round"/></g>`,
    confetti: `<polygon class="ov-spin-pop" points="30,30 34,40 44,40 36,46 39,56 30,50 21,56 24,46 16,40 26,40" fill="#f59e0b"/>
      <polygon class="ov-spin-pop" style="animation-delay:.25s" points="190,26 193,34 202,34 195,39 198,47 190,42 182,47 185,39 178,34 187,34" fill="#ec4899"/>
      <circle class="ov-float-up" cx="56" cy="24" r="5" fill="#10b981"/>
      <circle class="ov-float-up" style="animation-delay:.35s" cx="164" cy="22" r="5" fill="#3b82f6"/>
      <rect class="ov-spin-pop" style="animation-delay:.45s" x="196" y="72" width="9" height="9" rx="2" fill="#8b5cf6"/>`,
    spark: `<g class="ov-pulse"><path d="M188 18 L194 46" stroke="#ef4444" stroke-width="5" stroke-linecap="round"/>
      <circle cx="195" cy="56" r="3.5" fill="#ef4444"/>
      <path d="M30 28 L38 42 M22 44 L36 48" stroke="#f59e0b" stroke-width="4" stroke-linecap="round"/></g>`,
    sweat: `<path class="ov-float-up" d="M186 38 C186 38 196 52 196 58 A10 10 0 1 1 176 58 C176 52 186 38 186 38 Z" fill="#60a5fa" opacity="0.88"/>
      <circle class="ov-pulse" cx="34" cy="46" r="4" fill="#94a3b8"/>`,
  };

  const esc = s => String(s || '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  // Reusable animated avatar helper for any Open Voice page
  window.OpenVoiceExpressions = {
    overlays: OVERLAYS,
    renderAvatar(container, charId, state = 'idle') {
      const data = window.OPEN_VOICE_CHARACTERS;
      if (!data || !container) return;
      const ch = data.characters.find(c => c.id === charId) || data.characters[0];
      const expr = data.expressions.find(e => e.id === state) || data.expressions[0];
      container.innerHTML = `<div class="avatar-rig ${expr.anim}" data-char="${esc(ch.id)}" data-state="${esc(expr.id)}">
        <img src="${esc(ch.avatar)}" alt="${esc(ch.name)}" width="210" height="210">
        <svg class="avatar-overlay" viewBox="0 0 220 220" aria-hidden="true">${OVERLAYS[expr.overlay] || ''}</svg>
      </div>`;
    },
  };

  function bootStudio() {
    const data = window.OPEN_VOICE_CHARACTERS;
    if (!data) return;

    let locale = 'en';
    try {
      if (localStorage.getItem('open-voice-language') === 'ar-EG') locale = 'ar-EG';
    } catch {}

    let activeChar = data.characters[0];
    let activeExpr = data.expressions[0];
    let searchTerm = '';

    const stageHost = document.getElementById('stageHost');
    const sheetHost = document.getElementById('sheetHost');
    const galleryHost = document.getElementById('galleryHost');
    const searchInput = document.getElementById('charSearch');
    const langBtn = document.getElementById('langToggle');
    const heroTitle = document.getElementById('heroTitle');
    const heroSub = document.getElementById('heroSub');
    const galleryTitle = document.getElementById('galleryTitle');

    const isMasri = () => locale === 'ar-EG';

    function speakLine(text, isArabic = false) {
      if (!window.speechSynthesis || !window.SpeechSynthesisUtterance) return;
      try {
        window.speechSynthesis.cancel();
        const u = new SpeechSynthesisUtterance(text);
        u.lang = isArabic ? 'ar-EG' : 'en-US';
        u.rate = 0.95;
        window.speechSynthesis.speak(u);
      } catch {}
    }

    function applyLocaleChrome() {
      document.documentElement.dir = isMasri() ? 'rtl' : 'ltr';
      document.documentElement.lang = isMasri() ? 'ar-EG' : 'en';
      langBtn.textContent = isMasri() ? 'Switch to English' : 'تبديل للمصري (ar-EG)';
      heroTitle.textContent = isMasri()
        ? 'استوديو الشخصيات والتعبيرات المتحركة (١٨ شخصية)'
        : 'Character Sheets & Animated Expressions Studio (18 Pals)';
      heroSub.textContent = isMasri()
        ? 'كل شخصية ليها بيرسونا واضحة، أسلوب تدريب بالمصري والإنجليزي، و٨ تعبيرات متحركة ومتفاعلة تقدر تجرّبها لايف.'
        : 'Every plushie Pal has a dedicated persona sheet, Egyptian Arabic + English coaching style, and 8 interactive animated expressions.';
      galleryTitle.textContent = isMasri() ? 'اختار شخصية من الـ ١٨' : 'Choose from all 18 Characters';
      searchInput.placeholder = isMasri() ? 'ابحث بالاسم أو المهارة…' : 'Filter by name, species, or skill…';
    }

    function renderStageAndSheet() {
      const ch = activeChar;
      const expr = activeExpr;
      const [enReact, arReact] = ch.reactions[expr.id] || [ch.tagline_en, ch.tagline_masri];

      stageHost.innerHTML = `
        <div class="stage-viewport" id="viewport" style="background:${esc(ch.bg)}">
          <div class="avatar-rig ${esc(expr.anim)}" id="liveRig" title="${isMasri() ? 'اضغط عليّ للتفاعل!' : 'Click or tap to pet me!'}">
            <img src="${esc(ch.avatar)}" alt="${esc(ch.name)}" width="210" height="210">
            <svg class="avatar-overlay" viewBox="0 0 220 220" aria-hidden="true">${OVERLAYS[expr.overlay] || ''}</svg>
          </div>
          <div class="avatar-shadow"></div>
          <div class="speech-bubble">
            <p class="en-line" dir="ltr" lang="en">${esc(enReact)}</p>
            <p class="ar-line" dir="rtl" lang="ar-EG">${esc(arReact)}</p>
          </div>
          <div class="pet-hint">${isMasri() ? 'اضغط على الشخصية للتفاعل · أو جرّب التعبيرات تحت' : 'Tap the character to pet & react · or trigger expressions below'}</div>
        </div>
        <div class="expr-grid" role="group" aria-label="Expressions">
          ${data.expressions.map(e => `
            <button type="button" class="expr-btn" data-expr="${esc(e.id)}" aria-pressed="${e.id === expr.id}">
              ${esc(isMasri() ? e.label_masri : e.label_en)}
            </button>
          `).join('')}
        </div>
        <div class="sim-bar">
          <button type="button" class="sim-btn" data-sim="celebrate">${isMasri() ? '✓ إجابة صح' : '✓ Correct Answer'}</button>
          <button type="button" class="sim-btn" data-sim="hint">${isMasri() ? '💡 محتاج تلميح' : '💡 Needs Hint'}</button>
          <button type="button" class="sim-btn" data-sim="listening">${isMasri() ? '🎙 صوت شغال' : '🎙 Voice Active'}</button>
          <button type="button" class="sim-btn" data-sim="retry">${isMasri() ? '🔁 غلطة بسيطة' : '🔁 Gentle Retry'}</button>
          <button type="button" class="sim-btn" id="speakBtn">${isMasri() ? '🔊 اسمع الرد' : '🔊 Speak Reaction'}</button>
        </div>
      `;

      // Click-to-pet interactive squish + hearts reaction
      const rig = document.getElementById('liveRig');
      rig.onclick = () => {
        rig.className = 'avatar-rig ov-anim-pet';
        rig.querySelector('.avatar-overlay').innerHTML = OVERLAYS.hearts;
        setTimeout(() => {
          rig.className = `avatar-rig ${activeExpr.anim}`;
          rig.querySelector('.avatar-overlay').innerHTML = OVERLAYS[activeExpr.overlay] || '';
        }, 480);
      };

      // Subtle interactive pointer tilt on the stage
      const vp = document.getElementById('viewport');
      vp.onmousemove = ev => {
        const rect = vp.getBoundingClientRect();
        const dx = ((ev.clientX - rect.left) / rect.width - 0.5) * 10;
        const dy = ((ev.clientY - rect.top) / rect.height - 0.5) * 6;
        rig.style.transform = `translate(${dx.toFixed(1)}px, ${dy.toFixed(1)}px)`;
      };
      vp.onmouseleave = () => { rig.style.transform = ''; };

      stageHost.querySelectorAll('[data-expr]').forEach(btn => {
        btn.onclick = () => {
          const found = data.expressions.find(e => e.id === btn.dataset.expr);
          if (found) {
            activeExpr = found;
            renderStageAndSheet();
          }
        };
      });

      stageHost.querySelectorAll('[data-sim]').forEach(btn => {
        btn.onclick = () => {
          const found = data.expressions.find(e => e.id === btn.dataset.sim);
          if (found) {
            activeExpr = found;
            renderStageAndSheet();
          }
        };
      });

      document.getElementById('speakBtn').onclick = () => speakLine(enReact, false);

      const traits = isMasri() ? ch.masri_traits : ch.traits;
      sheetHost.innerHTML = `
        <div class="sheet-head">
          <div>
            <span class="chip" style="background:${esc(ch.bg)};border:1px solid ${esc(ch.accent)}">${esc(isMasri() ? ch.masri_species : ch.species)} · CEFR ${esc(ch.cefr_focus)}</span>
            <h2>${esc(isMasri() ? `${ch.masri_name} (${ch.name})` : `${ch.name} (${ch.masri_name})`)}</h2>
            <p style="margin:0;color:var(--muted);font-weight:600">${esc(isMasri() ? ch.role_masri : ch.role_en)} — ${esc(ch.skill_focus)}</p>
          </div>
          <span class="chip">ID: ${esc(ch.id)}</span>
        </div>
        <div class="traits-row">
          ${traits.map(t => `<span class="trait-pill">${esc(t)}</span>`).join('')}
        </div>
        <div class="sheet-grid">
          <div class="sheet-box">
            <h4>${isMasri() ? 'الشعار بالإنجليزي' : 'English Tagline'}</h4>
            <p dir="ltr" lang="en">“${esc(ch.tagline_en)}”</p>
          </div>
          <div class="sheet-box">
            <h4>${isMasri() ? 'الشعار بالمصري' : 'Egyptian Arabic (Masri) Tagline'}</h4>
            <p dir="rtl" lang="ar-EG">«${esc(ch.tagline_masri)}»</p>
          </div>
          <div class="sheet-box">
            <h4>${isMasri() ? 'تخصص الـ Agent' : 'Agent Specialty'}</h4>
            <p>${esc(ch.agent_specialty)}</p>
          </div>
          <div class="sheet-box">
            <h4>${isMasri() ? 'أسلوب الصوت والأداء' : 'Voice & Delivery Style'}</h4>
            <p>${esc(ch.voice_style)}</p>
          </div>
        </div>
        <div class="sheet-box" style="margin-bottom:14px">
          <h4>${isMasri() ? 'أسلوب التدريب لمتحدثي المصري' : 'Egyptian Arabic (ar-EG) Coaching Style'}</h4>
          <p>${esc(ch.masri_coaching_style)}</p>
        </div>
        <details>
          <summary style="cursor:pointer;font-weight:700">${isMasri() ? 'عرض ملف الشخصية بصيغة JSON' : 'Inspect Character Sheet JSON'}</summary>
          <pre dir="ltr" style="background:#132a23;color:#e6f4ea;padding:12px;border-radius:12px;overflow:auto;font-size:12px;max-height:240px">${esc(JSON.stringify(ch, null, 2))}</pre>
        </details>
      `;
    }

    function renderGallery() {
      const q = searchTerm.trim().toLowerCase();
      const filtered = data.characters.filter(ch => {
        if (!q) return true;
        return [ch.id, ch.name, ch.masri_name, ch.species, ch.role_en, ch.role_masri, ch.skill_focus, ch.cefr_focus]
          .join(' ')
          .toLowerCase()
          .includes(q);
      });
      galleryHost.innerHTML = filtered.map(ch => `
        <button type="button" class="char-tile" data-pick="${esc(ch.id)}" aria-current="${ch.id === activeChar.id}">
          <div class="char-tile-thumb" style="background:${esc(ch.bg)}">
            <img src="${esc(ch.avatar)}" alt="${esc(ch.name)}" loading="lazy" width="112" height="112">
          </div>
          <strong>${esc(isMasri() ? ch.masri_name : ch.name)}</strong>
          <small>${esc(isMasri() ? ch.role_masri : ch.role_en)}</small>
        </button>
      `).join('');

      galleryHost.querySelectorAll('[data-pick]').forEach(btn => {
        btn.onclick = () => {
          const found = data.characters.find(c => c.id === btn.dataset.pick);
          if (found) {
            activeChar = found;
            activeExpr = data.expressions[1]; // Greet when selected!
            renderStageAndSheet();
            renderGallery();
            stageHost.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
          }
        };
      });
    }

    langBtn.onclick = () => {
      locale = isMasri() ? 'en' : 'ar-EG';
      try { localStorage.setItem('open-voice-language', locale); } catch {}
      applyLocaleChrome();
      renderStageAndSheet();
      renderGallery();
    };

    searchInput.oninput = () => {
      searchTerm = searchInput.value;
      renderGallery();
    };

    applyLocaleChrome();
    renderStageAndSheet();
    renderGallery();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', bootStudio);
  } else {
    bootStudio();
  }
})();
