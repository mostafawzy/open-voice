'use strict';
(function () {
  const LEARNER_KEY = 'open-voice-learner-id';
  let learnerId = 'anon';
  try {
    learnerId = localStorage.getItem(LEARNER_KEY) || '';
    if (!learnerId) {
      learnerId = 'ov-' + Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4);
      localStorage.setItem(LEARNER_KEY, learnerId);
    }
  } catch {}

  let healthPromise = null;

  async function fetchJson(url, options = {}) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), options.timeoutMs || 12000);
    try {
      const res = await fetch(url, {
        ...options,
        signal: controller.signal,
        headers: {
          'Content-Type': 'application/json',
          ...(options.headers || {}),
        },
      });
      if (!res.ok) {
        const detail = await res.text().catch(() => '');
        throw new Error(`HTTP ${res.status}: ${detail || res.statusText}`);
      }
      return await res.json();
    } finally {
      clearTimeout(timer);
    }
  }

  const OpenVoiceAI = {
    learnerId,
    available: false,
    info: null,

    async checkHealth() {
      if (healthPromise) return healthPromise;
      healthPromise = (async () => {
        try {
          const data = await fetchJson('/api/v1/health', { timeoutMs: 1800 });
          this.available = data && data.status === 'ok';
          this.info = data;
          return this.available;
        } catch {
          this.available = false;
          this.info = null;
          return false;
        }
      })();
      return healthPromise;
    },

    async startSession({ mode, itemId, locale }) {
      return fetchJson('/api/v1/tutor/sessions', {
        method: 'POST',
        body: JSON.stringify({
          learner_id: this.learnerId,
          mode,
          item_id: itemId,
          locale: locale || 'en',
        }),
      });
    },

    async evaluateLesson(lessonId, userInput, locale) {
      return fetchJson(`/api/v1/tutor/lessons/${encodeURIComponent(lessonId)}/evaluate`, {
        method: 'POST',
        body: JSON.stringify({
          learner_id: this.learnerId,
          user_input: userInput,
          locale: locale || 'en',
        }),
      });
    },

    async streamTurn(sessionId, payload, onEvent) {
      const res = await fetch(`/api/v1/tutor/sessions/${encodeURIComponent(sessionId)}/turn/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          learner_id: this.learnerId,
          mode: payload.mode || 'conversation',
          item_id: payload.itemId,
          user_input: payload.userInput,
          locale: payload.locale || 'en',
        }),
      });
      if (!res.ok || !res.body) {
        throw new Error(`Streaming failed with HTTP ${res.status}`);
      }
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let finalPayload = null;

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split('\n\n');
        buffer = parts.pop() || '';
        for (const chunk of parts) {
          let eventName = 'message';
          const dataLines = [];
          for (const line of chunk.split('\n')) {
            if (line.startsWith('event:')) eventName = line.slice(6).trim();
            else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim());
          }
          if (!dataLines.length) continue;
          const data = JSON.parse(dataLines.join('\n'));
          if (eventName === 'complete') finalPayload = data;
          if (onEvent) onEvent(eventName, data);
        }
      }
      return finalPayload;
    },

    async synthesizeReview(locale) {
      return fetchJson('/api/v1/tutor/review/synthesize', {
        method: 'POST',
        body: JSON.stringify({
          learner_id: this.learnerId,
          locale: locale || 'en',
        }),
      });
    },

    async getProfile() {
      return fetchJson(`/api/v1/learners/${encodeURIComponent(this.learnerId)}/profile`);
    },

    async getTelemetry() {
      return fetchJson('/api/v1/telemetry/summary');
    },
  };

  window.OpenVoiceAI = OpenVoiceAI;
})();
