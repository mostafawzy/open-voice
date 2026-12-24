"""Streaming Voice Activity Detection (VAD), WAV/PCM16 codecs, and barge-in detector."""

from __future__ import annotations

import array
import io
import math
import sys
import wave

from .schemas import VADEvent

TARGET_SAMPLE_RATE = 16000
MIN_DBFS = -90.0


def _pcm_bytes_to_samples(pcm16: bytes) -> array.array[int]:
    usable = len(pcm16) - (len(pcm16) % 2)
    samples = array.array("h")
    if usable <= 0:
        return samples
    samples.frombytes(pcm16[:usable])
    if sys.byteorder != "little":
        samples.byteswap()
    return samples


def _samples_to_pcm_bytes(samples: array.array[int]) -> bytes:
    if sys.byteorder != "little":
        copied = array.array("h", samples)
        copied.byteswap()
        return copied.tobytes()
    return samples.tobytes()


def encode_pcm16_to_wav(pcm16: bytes, sample_rate: int = TARGET_SAMPLE_RATE) -> bytes:
    """Wrap raw 16-bit mono little-endian PCM bytes in a RIFF WAVE header."""
    usable = len(pcm16) - (len(pcm16) % 2)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16[:usable])
    return buf.getvalue()


def decode_audio_to_pcm16_16k(
    raw_bytes: bytes, input_sample_rate: int = TARGET_SAMPLE_RATE
) -> bytes:
    """Convert RIFF WAVE or raw s16le PCM bytes into mono 16kHz 16-bit little-endian PCM."""
    if not raw_bytes:
        return b""

    channels = 1
    sampwidth = 2
    src_rate = input_sample_rate
    frames_bytes = raw_bytes

    if raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WAVE":
        with wave.open(io.BytesIO(raw_bytes), "rb") as wf:
            channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            src_rate = wf.getframerate()
            frames_bytes = wf.readframes(wf.getnframes())

    if sampwidth == 1:
        # 8-bit unsigned PCM -> 16-bit signed
        u8 = frames_bytes
        mono_or_interleaved = array.array("h", (((b - 128) << 8) for b in u8))
    elif sampwidth == 2:
        mono_or_interleaved = _pcm_bytes_to_samples(frames_bytes)
    elif sampwidth == 4:
        # 32-bit signed int -> top 16 bits
        usable = len(frames_bytes) - (len(frames_bytes) % 4)
        i32 = array.array("i")
        i32.frombytes(frames_bytes[:usable])
        if sys.byteorder != "little":
            i32.byteswap()
        mono_or_interleaved = array.array("h", ((val >> 16) for val in i32))
    else:
        raise ValueError(f"Unsupported PCM sample width: {sampwidth} bytes")

    if channels > 1:
        total_frames = len(mono_or_interleaved) // channels
        mono = array.array(
            "h",
            (
                int(
                    sum(mono_or_interleaved[i * channels + ch] for ch in range(channels))
                    / channels
                )
                for i in range(total_frames)
            ),
        )
    else:
        mono = mono_or_interleaved

    if src_rate == TARGET_SAMPLE_RATE or len(mono) == 0:
        return _samples_to_pcm_bytes(mono)

    # Linear interpolation resampling to 16kHz
    ratio = src_rate / TARGET_SAMPLE_RATE
    out_len = max(1, int(round(len(mono) / ratio)))
    last_idx = len(mono) - 1
    resampled = array.array("h")
    for out_i in range(out_len):
        pos = out_i * ratio
        lo = min(last_idx, int(pos))
        hi = min(last_idx, lo + 1)
        frac = pos - lo
        val = int(round(mono[lo] * (1.0 - frac) + mono[hi] * frac))
        resampled.append(max(-32768, min(32767, val)))
    return _samples_to_pcm_bytes(resampled)


def compute_frame_features(pcm16_frame: bytes) -> tuple[float, float]:
    """Return (rms_dbfs, zero_crossing_rate) for a 16-bit mono PCM frame."""
    samples = _pcm_bytes_to_samples(pcm16_frame)
    n = len(samples)
    if n == 0:
        return MIN_DBFS, 0.0

    sum_sq = 0.0
    crossings = 0
    prev = samples[0]
    for s in samples:
        sum_sq += float(s) * float(s)
        if (s >= 0 > prev) or (s < 0 <= prev):
            crossings += 1
        prev = s

    rms = math.sqrt(sum_sq / n)
    if rms < 1.0:
        dbfs = MIN_DBFS
    else:
        dbfs = max(MIN_DBFS, round(20.0 * math.log10(rms / 32768.0), 2))
    zcr = round(crossings / max(1, n - 1), 4)
    return dbfs, zcr


def synthesize_speech_like_pcm16(
    *,
    duration_ms: int = 640,
    amplitude: int = 9500,
    base_freq_hz: float = 175.0,
    word_pulses: int = 4,
    emphasized_pulse: int | None = None,
    sample_rate: int = TARGET_SAMPLE_RATE,
) -> bytes:
    """Generate harmonic speech-cadence PCM16 audio with syllable envelopes (useful for local TTS & tests)."""
    total_samples = max(1, int(sample_rate * duration_ms / 1000))
    samples = array.array("h")
    pulses = max(1, word_pulses)
    two_pi = 2.0 * math.pi

    for idx in range(total_samples):
        t = idx / sample_rate
        progress = idx / total_samples
        pulse_pos = progress * pulses
        pulse_idx = int(pulse_pos)
        local_phase = pulse_pos - pulse_idx
        # Smooth syllable envelope with brief inter-word valleys
        envelope = math.sin(math.pi * min(1.0, local_phase / 0.86)) if local_phase < 0.86 else 0.05
        gain = 1.45 if (emphasized_pulse is not None and pulse_idx == emphasized_pulse) else 1.0
        f0 = base_freq_hz * (1.0 + 0.08 * math.sin(two_pi * 2.5 * t))
        # Fundamental + first two vocal-tract harmonics
        wave_val = (
            0.62 * math.sin(two_pi * f0 * t)
            + 0.25 * math.sin(two_pi * (2.0 * f0) * t)
            + 0.13 * math.sin(two_pi * (3.0 * f0) * t)
        )
        sample = int(max(-32767, min(32767, amplitude * gain * envelope * wave_val)))
        samples.append(sample)

    return _samples_to_pcm_bytes(samples)


class StreamingVAD:
    """Adaptive energy + ZCR Voice Activity Detector with endpointing and barge-in detection."""

    def __init__(
        self,
        *,
        sample_rate: int = TARGET_SAMPLE_RATE,
        frame_ms: int = 20,
        energy_margin_db: float = 8.5,
        min_speech_dbfs: float = -45.0,
        min_speech_ms: float = 100.0,
        barge_in_ms: float = 140.0,
        silence_timeout_ms: float = 500.0,
        max_utterance_ms: float = 20_000.0,
    ) -> None:
        self.sample_rate = sample_rate
        self.frame_ms = frame_ms
        self.frame_bytes = int(sample_rate * (frame_ms / 1000.0)) * 2
        self.energy_margin_db = energy_margin_db
        self.min_speech_dbfs = min_speech_dbfs
        self.min_speech_frames = max(1, int(round(min_speech_ms / frame_ms)))
        self.barge_in_frames = max(1, int(round(barge_in_ms / frame_ms)))
        self.silence_timeout_frames = max(1, int(round(silence_timeout_ms / frame_ms)))
        self.max_utterance_frames = max(10, int(round(max_utterance_ms / frame_ms)))

        self._residual = bytearray()
        self._noise_floor_dbfs = -62.0
        self._assistant_speaking = False
        self._barge_in_emitted = False
        self._barge_in_streak = 0

        self._in_speech = False
        self._onset_buffer: list[bytes] = []
        self._utterance_frames: list[bytes] = []
        self._trailing_silence_frames = 0

    @property
    def in_speech(self) -> bool:
        return self._in_speech

    @property
    def noise_floor_dbfs(self) -> float:
        return round(self._noise_floor_dbfs, 2)

    def set_assistant_speaking(self, active: bool) -> None:
        """Notify VAD whether assistant TTS audio is currently playing (enables barge-in)."""
        self._assistant_speaking = active
        if not active:
            self._barge_in_emitted = False
            self._barge_in_streak = 0

    def reset(self) -> None:
        self._residual.clear()
        self._in_speech = False
        self._onset_buffer.clear()
        self._utterance_frames.clear()
        self._trailing_silence_frames = 0
        self._barge_in_streak = 0
        self._barge_in_emitted = False

    def process_chunk(self, pcm16_chunk: bytes) -> list[VADEvent]:
        """Push arbitrary-length 16kHz PCM16 bytes and return any resulting VAD events."""
        if not pcm16_chunk:
            return []
        self._residual.extend(pcm16_chunk)
        events: list[VADEvent] = []
        while len(self._residual) >= self.frame_bytes:
            frame = bytes(self._residual[: self.frame_bytes])
            del self._residual[: self.frame_bytes]
            events.extend(self._process_frame(frame))
        return events

    def flush(self) -> VADEvent | None:
        """Force-endpoint any buffered speech (used when client commits end-of-turn)."""
        if self._residual:
            padded = bytes(self._residual) + b"\x00" * (self.frame_bytes - len(self._residual))
            self._residual.clear()
            if self._in_speech:
                self._utterance_frames.append(padded)
            elif self._onset_buffer:
                self._onset_buffer.append(padded)

        frames = self._utterance_frames if self._in_speech else self._onset_buffer
        if not frames:
            self.reset()
            return None

        utterance = b"".join(frames)
        speech_ms = round(len(frames) * self.frame_ms, 1)
        dbfs, zcr = compute_frame_features(frames[-1])
        self._in_speech = False
        self._onset_buffer.clear()
        self._utterance_frames.clear()
        self._trailing_silence_frames = 0
        return VADEvent(
            kind="endpoint_detected",
            rms_dbfs=dbfs,
            noise_floor_dbfs=self.noise_floor_dbfs,
            zcr=zcr,
            is_speech=False,
            speech_duration_ms=speech_ms,
            utterance_pcm16=utterance,
        )

    def _is_speech_frame(self, dbfs: float, zcr: float) -> bool:
        threshold = max(self.min_speech_dbfs, self._noise_floor_dbfs + self.energy_margin_db)
        if self._assistant_speaking:
            # Slightly higher threshold while TTS is playing to reject mild echo
            threshold += 2.0
        # Speech ZCR at 16kHz typically lies between 0.005 (voiced vowels) and 0.45 (fricatives)
        plausible_zcr = 0.003 <= zcr <= 0.55
        return dbfs >= threshold and plausible_zcr

    def _process_frame(self, frame: bytes) -> list[VADEvent]:
        dbfs, zcr = compute_frame_features(frame)
        speech = self._is_speech_frame(dbfs, zcr)
        emitted: list[VADEvent] = []

        if not speech and not self._in_speech:
            # Update ambient noise floor slowly during background silence
            clamped = max(-75.0, min(-30.0, dbfs))
            self._noise_floor_dbfs = 0.94 * self._noise_floor_dbfs + 0.06 * clamped

        # Check barge-in while assistant is actively speaking
        if self._assistant_speaking:
            if speech:
                self._barge_in_streak += 1
                if self._barge_in_streak >= self.barge_in_frames and not self._barge_in_emitted:
                    self._barge_in_emitted = True
                    self._assistant_speaking = False
                    emitted.append(
                        VADEvent(
                            kind="barge_in",
                            rms_dbfs=dbfs,
                            noise_floor_dbfs=self.noise_floor_dbfs,
                            zcr=zcr,
                            is_speech=True,
                            speech_duration_ms=round(self._barge_in_streak * self.frame_ms, 1),
                        )
                    )
            else:
                self._barge_in_streak = 0

        if not self._in_speech:
            if speech:
                self._onset_buffer.append(frame)
                if len(self._onset_buffer) >= self.min_speech_frames:
                    self._in_speech = True
                    self._utterance_frames.extend(self._onset_buffer)
                    self._onset_buffer.clear()
                    self._trailing_silence_frames = 0
                    emitted.append(
                        VADEvent(
                            kind="speech_start",
                            rms_dbfs=dbfs,
                            noise_floor_dbfs=self.noise_floor_dbfs,
                            zcr=zcr,
                            is_speech=True,
                            speech_duration_ms=round(len(self._utterance_frames) * self.frame_ms, 1),
                        )
                    )
            else:
                self._onset_buffer.clear()
                emitted.append(
                    VADEvent(
                        kind="silence",
                        rms_dbfs=dbfs,
                        noise_floor_dbfs=self.noise_floor_dbfs,
                        zcr=zcr,
                        is_speech=False,
                    )
                )
            return emitted

        # Currently inside an active speech utterance
        self._utterance_frames.append(frame)
        speech_ms = round(len(self._utterance_frames) * self.frame_ms, 1)
        if speech:
            self._trailing_silence_frames = 0
            emitted.append(
                VADEvent(
                    kind="speech_frame",
                    rms_dbfs=dbfs,
                    noise_floor_dbfs=self.noise_floor_dbfs,
                    zcr=zcr,
                    is_speech=True,
                    speech_duration_ms=speech_ms,
                )
            )
        else:
            self._trailing_silence_frames += 1

        if (
            self._trailing_silence_frames >= self.silence_timeout_frames
            or len(self._utterance_frames) >= self.max_utterance_frames
        ):
            utterance = b"".join(self._utterance_frames)
            self._in_speech = False
            self._utterance_frames.clear()
            self._trailing_silence_frames = 0
            emitted.append(
                VADEvent(
                    kind="endpoint_detected",
                    rms_dbfs=dbfs,
                    noise_floor_dbfs=self.noise_floor_dbfs,
                    zcr=zcr,
                    is_speech=False,
                    speech_duration_ms=speech_ms,
                    utterance_pcm16=utterance,
                )
            )

        return emitted
