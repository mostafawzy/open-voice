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
  const TARGET_SR = 16000;

  async function fetchJson(url, options = {}) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), options.timeoutMs || 15000);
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

  function floatTo16BitPCM(float32Array, srcRate, dstRate = TARGET_SR) {
    if (!float32Array || !float32Array.length) return new Int16Array(0);
    const ratio = srcRate / dstRate;
    const outLen = Math.max(1, Math.round(float32Array.length / ratio));
    const out = new Int16Array(outLen);
    const last = float32Array.length - 1;
    for (let i = 0; i < outLen; i++) {
      const pos = i * ratio;
      const lo = Math.min(last, pos | 0);
      const hi = Math.min(last, lo + 1);
      const frac = pos - lo;
      const sample = float32Array[lo] * (1 - frac) + float32Array[hi] * frac;
      const clamped = Math.max(-1, Math.min(1, sample));
      out[i] = clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff;
    }
    return out;
  }

  function encodeWavFromInt16(int16Samples, sampleRate = TARGET_SR) {
    const byteLen = int16Samples.length * 2;
    const buffer = new ArrayBuffer(44 + byteLen);
    const view = new DataView(buffer);
    const writeStr = (offset, str) => {
      for (let i = 0; i < str.length; i++) view.setUint8(offset + i, str.charCodeAt(i));
    };
    writeStr(0, 'RIFF');
    view.setUint32(4, 36 + byteLen, true);
    writeStr(8, 'WAVE');
    writeStr(12, 'fmt ');
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeStr(36, 'data');
    view.setUint32(40, byteLen, true);
    new Int16Array(buffer, 44).set(int16Samples);
    return new Uint8Array(buffer);
  }

  function bytesToBase64(uint8) {
    let binary = '';
    const chunk = 0x8000;
    for (let i = 0; i < uint8.length; i += chunk) {
      binary += String.fromCharCode.apply(null, uint8.subarray(i, i + chunk));
    }
    return btoa(binary);
  }

  function base64ToInt16(b64) {
    const bin = atob(b64);
    const len = bin.length - (bin.length % 2);
    const bytes = new Uint8Array(len);
    for (let i = 0; i < len; i++) bytes[i] = bin.charCodeAt(i);
    return new Int16Array(bytes.buffer);
  }

  async function blobToWavBase64(blob) {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) throw new Error('Web Audio API unavailable');
    const ctx = new AudioCtx();
    try {
      const arr = await blob.arrayBuffer();
      const decoded = await ctx.decodeAudioData(arr);
      const ch0 = decoded.getChannelData(0);
      const pcm16 = floatTo16BitPCM(ch0, decoded.sampleRate, TARGET_SR);
      const wavBytes = encodeWavFromInt16(pcm16, TARGET_SR);
      return bytesToBase64(wavBytes);
    } finally {
      ctx.close().catch(() => {});
    }
  }

  const OpenVoiceAI = {
    learnerId,
    available: false,
    info: null,
    blobToWavBase64,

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

    async evaluatePronunciation({ audioB64, transcript, lessonId, locale }) {
      return fetchJson('/api/v1/voice/pronunciation/evaluate', {
        method: 'POST',
        body: JSON.stringify({
          learner_id: this.learnerId,
          audio_b64: audioB64,
          input_sample_rate: TARGET_SR,
          transcript: transcript || '',
          lesson_id: lessonId || null,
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

    async startLiveVoice({ sessionId, mode, itemId, locale, onEvent }) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!navigator.mediaDevices?.getUserMedia || !AudioCtx) {
        throw new Error('Microphone or Web Audio API unavailable');
      }
      const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
      const qs = new URLSearchParams({
        learner_id: this.learnerId,
        mode: mode || 'conversation',
        item_id: itemId || 'opinion',
        locale: locale || 'en',
      });
      const wsUrl = `${proto}//${location.host}/api/v1/voice/ws/${encodeURIComponent(sessionId)}?${qs}`;
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });

      const audioCtx = new AudioCtx();
      const source = audioCtx.createMediaStreamSource(stream);
      const processor = audioCtx.createScriptProcessor(2048, 1, 1);
      const muteGain = audioCtx.createGain();
      muteGain.gain.value = 0;
      source.connect(processor);
      processor.connect(muteGain);
      muteGain.connect(audioCtx.destination);

      const ws = new WebSocket(wsUrl);
      ws.binaryType = 'arraybuffer';

      const activeSources = new Set();
      let nextPlayTime = 0;
      let ttsProvider = this.info?.tts_provider || 'local';
      let closed = false;

      function stopPlayback() {
        for (const srcNode of activeSources) {
          try { srcNode.stop(); } catch {}
        }
        activeSources.clear();
        nextPlayTime = audioCtx.currentTime;
        window.speechSynthesis?.cancel();
      }

      function enqueuePcmChunk(b64, sampleRate) {
        if (closed || ttsProvider === 'local') return;
        const pcm16 = base64ToInt16(b64);
        if (!pcm16.length) return;
        const buf = audioCtx.createBuffer(1, pcm16.length, sampleRate || TARGET_SR);
        const chan = buf.getChannelData(0);
        for (let i = 0; i < pcm16.length; i++) chan[i] = pcm16[i] / 32768;
        const srcNode = audioCtx.createBufferSource();
        srcNode.buffer = buf;
        srcNode.connect(audioCtx.destination);
        const startAt = Math.max(audioCtx.currentTime + 0.01, nextPlayTime);
        srcNode.start(startAt);
        nextPlayTime = startAt + buf.duration;
        activeSources.add(srcNode);
        srcNode.onended = () => activeSources.delete(srcNode);
      }

      // Optional browser SpeechRecognition hint for zero-API-key verbatim transcription
      let recognition = null;
      const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (SpeechRec && (this.info?.stt_provider || 'local') === 'local') {
        try {
          recognition = new SpeechRec();
          recognition.lang = 'en-US';
          recognition.continuous = true;
          recognition.interimResults = true;
          recognition.onresult = evt => {
            let text = '';
            for (let i = evt.resultIndex; i < evt.results.length; i++) {
              text += evt.results[i][0].transcript;
            }
            if (text.trim() && ws.readyState === WebSocket.OPEN) {
              ws.send(JSON.stringify({ type: 'speech.hint', text: text.trim() }));
            }
          };
          recognition.start();
        } catch {
          recognition = null;
        }
      }

      ws.onmessage = evt => {
        if (typeof evt.data !== 'string') return;
        let msg;
        try { msg = JSON.parse(evt.data); } catch { return; }
        if (msg.type === 'session.ready' && msg.tts_provider) {
          ttsProvider = msg.tts_provider;
        } else if (msg.type === 'barge_in_ack') {
          stopPlayback();
        } else if (msg.type === 'tts.chunk' && msg.audio_b64) {
          enqueuePcmChunk(msg.audio_b64, msg.sample_rate);
        } else if (msg.type === 'agent.complete' && ttsProvider === 'local' && msg.turn?.reply) {
          if (window.speechSynthesis && window.SpeechSynthesisUtterance) {
            window.speechSynthesis.cancel();
            const utt = new SpeechSynthesisUtterance(msg.turn.reply);
            utt.lang = 'en-GB';
            utt.rate = 0.94;
            window.speechSynthesis.speak(utt);
          }
        }
        if (onEvent) onEvent(msg);
      };

      processor.onaudioprocess = evt => {
        if (closed || ws.readyState !== WebSocket.OPEN) return;
        const input = evt.inputBuffer.getChannelData(0);
        const pcm16 = floatTo16BitPCM(input, audioCtx.sampleRate, TARGET_SR);
        if (pcm16.length) ws.send(pcm16.buffer);
      };

      return {
        bargeIn() {
          stopPlayback();
          if (ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: 'barge_in' }));
          }
        },
        commitTurn(optionalHint) {
          if (ws.readyState === WebSocket.OPEN) {
            if (optionalHint) ws.send(JSON.stringify({ type: 'speech.hint', text: optionalHint }));
            ws.send(JSON.stringify({ type: 'audio.commit' }));
          }
        },
        close() {
          if (closed) return;
          closed = true;
          stopPlayback();
          try { recognition?.stop(); } catch {}
          try { processor.disconnect(); source.disconnect(); muteGain.disconnect(); } catch {}
          stream.getTracks().forEach(t => t.stop());
          audioCtx.close().catch(() => {});
          if (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING) {
            ws.close();
          }
        },
      };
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

    async ingestCareerDocument({ docKind, title, content }) {
      return fetchJson('/api/v1/rag/documents', {
        method: 'POST',
        body: JSON.stringify({
          learner_id: this.learnerId,
          doc_kind: docKind || 'cv',
          title,
          content,
        }),
      });
    },

    async listCareerDocuments() {
      return fetchJson(`/api/v1/rag/learners/${encodeURIComponent(this.learnerId)}/documents`);
    },

    async deleteCareerDocument(docId) {
      return fetchJson(
        `/api/v1/rag/documents/${encodeURIComponent(docId)}?learner_id=${encodeURIComponent(this.learnerId)}`,
        { method: 'DELETE' }
      );
    },

    async searchCareerDocuments({ query, mode, docKind, topK }) {
      return fetchJson('/api/v1/rag/search', {
        method: 'POST',
        body: JSON.stringify({
          learner_id: this.learnerId,
          query,
          mode: mode || 'hybrid',
          doc_kind: docKind || null,
          top_k: topK || 4,
        }),
      });
    },

    async prepareInterviewDrill({ focusTopic, locale }) {
      return fetchJson('/api/v1/rag/interview/prepare', {
        method: 'POST',
        body: JSON.stringify({
          learner_id: this.learnerId,
          focus_topic: focusTopic || '',
          locale: locale || 'en',
        }),
      });
    },

    async verifyInterviewAnswer({ question, answer, locale }) {
      return fetchJson('/api/v1/rag/interview/verify', {
        method: 'POST',
        body: JSON.stringify({
          learner_id: this.learnerId,
          question,
          answer,
          locale: locale || 'en',
        }),
      });
    },
  };

  window.OpenVoiceAI = OpenVoiceAI;
})();
