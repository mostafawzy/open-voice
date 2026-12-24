"""Acoustic prosody, word-stress prominence, and Egyptian Arabic L1->L2 pronunciation scorer."""

from __future__ import annotations

import math
import re

from open_voice.llm.router import STOPWORDS

from .schemas import PacingVerdict, PhonemeDrill, PronunciationReport, WordTiming
from .vad import TARGET_SAMPLE_RATE, compute_frame_features, decode_audio_to_pcm16_16k

WORD_RE = re.compile(r"[A-Za-z'’]+")
VOWEL_GROUP_RE = re.compile(r"[aeiouy]+", re.IGNORECASE)

# Egyptian Arabic (ar-EG) L1 -> English L2 high-impact phonological patterns
L1_PHONEME_RULES: list[tuple[str, re.Pattern[str], str, str, str]] = [
    (
        "l1_phonology_th",
        re.compile(
            r"\b(think|thought|three|through|whereas|this|that|these|those|with|other|together|both|month|months|thank|thanks|something|anything|everything)\b",
            re.IGNORECASE,
        ),
        "/θ/ & /ð/ ('th')",
        "Place the tip of your tongue lightly between your teeth for 'th' instead of substituting /s/ or /z/.",
        "طلّع طرف لسانك خفيف بين سنانك في صوت th عشان ميتسمعش زي حرف س أو ز.",
    ),
    (
        "l1_phonology_p_aspiration",
        re.compile(
            r"\b(p[a-z]{2,}|support|approach|important|explain|report|depend|compare|adapt|keep|help)\b",
            re.IGNORECASE,
        ),
        "Aspirated /p/",
        "Release a crisp puff of air on /p/ (lips unvoiced) so it contrasts clearly with /b/.",
        "خلّي فيه نفخة هوا واضحة من الشفايف من غير ذبذبة في الأحبال الصوتية مع حرف p عشان يبان مختلف عن b.",
    ),
    (
        "l1_phonology_v_voicing",
        re.compile(
            r"\b(very|verify|venue|view|value|available|interview|have|improve|every|even|over|give|move|live|level)\b",
            re.IGNORECASE,
        ),
        "Voiced /v/",
        "Rest your top teeth gently on your lower lip and vibrate your vocal cords for /v/ (distinct from /f/).",
        "خلّي سنانك اللي فوق تلمس شفتك اللي تحت مع ذبذبة صوتية في حرف v عشان ميبقاش شبه f.",
    ),
    (
        "l1_phonology_clusters",
        re.compile(
            r"\b(next|months|tests|scripts|prompt|tasks|asked|first|projects|risks|strength|contexts|attempts)\b",
            re.IGNORECASE,
        ),
        "Consonant clusters",
        "Link consecutive consonants smoothly without inserting an extra short vowel between them.",
        "انطق الحروف الساكنة ورا بعض بنعومة من غير ما تزوّد كسرة صغيرة بينهم.",
    ),
]


def estimate_syllables(word: str) -> int:
    clean = re.sub(r"[^a-zA-Z]", "", word).lower()
    if not clean:
        return 1
    groups = VOWEL_GROUP_RE.findall(clean)
    count = len(groups)
    if clean.endswith("e") and not clean.endswith("le") and count > 1:
        count -= 1
    return max(1, count)


def infer_target_stress_words(transcript: str, explicit_targets: list[str] | None = None) -> list[str]:
    """Identify 1-4 target contrast/content words that should carry sentence stress."""
    if explicit_targets:
        cleaned = [re.sub(r"[^A-Za-z'’]", "", w) for w in explicit_targets]
        valid = [w for w in cleaned if w]
        if valid:
            return valid[:4]

    # Check explicit contrast cues first ("I mean Saturday, not Friday" / "First ... Next ... Finally")
    contrast = re.findall(
        r"\b(?:i\s+mean|not|instead\s+of|whereas|first|next|then|finally)\s+([A-Za-z'’]+)",
        transcript,
        re.IGNORECASE,
    )
    signposts = re.findall(r"\b(first|next|finally|saturday|instead|recommend|because)\b", transcript, re.IGNORECASE)
    merged: list[str] = []
    seen: set[str] = set()
    for candidate in [*signposts, *contrast]:
        low = candidate.lower()
        if low not in seen and len(low) >= 3:
            seen.add(low)
            merged.append(candidate)
    if merged:
        return merged[:4]

    words = WORD_RE.findall(transcript)
    content = []
    for w in words:
        low = w.lower()
        if low not in STOPWORDS and len(low) >= 4 and low not in seen:
            seen.add(low)
            content.append(w)
    return content[:3] or (words[:1] if words else [])


def _percentile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return -60.0
    idx = (len(sorted_vals) - 1) * q
    lo = int(math.floor(idx))
    hi = int(math.ceil(idx))
    if lo == hi:
        return sorted_vals[lo]
    frac = idx - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


class PronunciationScorer:
    """Evaluates PCM16 speech recordings for pacing, word-stress prominence, clarity, and L1->L2 drills."""

    def __init__(self, frame_ms: int = 20) -> None:
        self.frame_ms = frame_ms
        self.frame_bytes = int(TARGET_SAMPLE_RATE * (frame_ms / 1000.0)) * 2

    def evaluate(
        self,
        *,
        audio_bytes: bytes,
        transcript: str,
        target_stress_words: list[str] | None = None,
        word_timings: list[WordTiming] | None = None,
        input_sample_rate: int = TARGET_SAMPLE_RATE,
    ) -> PronunciationReport:
        pcm16 = decode_audio_to_pcm16_16k(audio_bytes, input_sample_rate=input_sample_rate)
        words = WORD_RE.findall(transcript)
        targets = infer_target_stress_words(transcript, target_stress_words)
        target_set = {t.lower() for t in targets}

        # 1. Extract 20ms frame dBFS contour
        frame_energies: list[float] = []
        for offset in range(0, len(pcm16) - self.frame_bytes + 1, self.frame_bytes):
            dbfs, _ = compute_frame_features(pcm16[offset : offset + self.frame_bytes])
            frame_energies.append(dbfs)

        if not frame_energies:
            return self._empty_report(targets)

        duration_sec = round(len(pcm16) / (2 * TARGET_SAMPLE_RATE), 2)
        sorted_e = sorted(frame_energies)
        floor_db = _percentile(sorted_e, 0.15)
        peak_p90_db = _percentile(sorted_e, 0.90)
        snr_db = round(max(0.0, peak_p90_db - floor_db), 1)

        speech_threshold = max(-48.0, floor_db + 6.0)
        voiced_energies = [e for e in frame_energies if e >= speech_threshold]
        voiced_ratio = len(voiced_energies) / len(frame_energies)
        pause_ratio = round(max(0.0, min(1.0, 1.0 - voiced_ratio)), 2)

        if len(voiced_energies) >= 4:
            sorted_v = sorted(voiced_energies)
            dynamic_range_db = round(max(0.5, _percentile(sorted_v, 0.92) - _percentile(sorted_v, 0.20)), 1)
        else:
            dynamic_range_db = round(max(0.5, peak_p90_db - floor_db), 1)

        # 2. Pacing & WPM
        word_count = len(words)
        wpm = round((word_count / max(0.25, duration_sec)) * 60.0, 1) if word_count else 0.0
        voiced_sec = max(0.2, duration_sec * max(0.15, voiced_ratio))
        articulation_wpm = round((word_count / voiced_sec) * 60.0, 1) if word_count else 0.0

        pacing_verdict: PacingVerdict
        if duration_sec < 0.45 or word_count < 2:
            pacing_verdict = "too_short"
            pacing_score = 0.52
        elif 95.0 <= wpm <= 185.0:
            pacing_verdict = "optimal"
            pacing_score = 0.94
        elif 75.0 <= wpm < 95.0:
            pacing_verdict = "too_slow"
            pacing_score = 0.74
        elif 185.0 < wpm <= 215.0:
            pacing_verdict = "too_fast"
            pacing_score = 0.75
        elif wpm < 75.0:
            pacing_verdict = "too_slow"
            pacing_score = 0.58
        else:
            pacing_verdict = "too_fast"
            pacing_score = 0.58

        # 3. Word-level timing & stress prominence
        aligned_words = self._align_word_energies(
            words=words,
            word_timings=word_timings,
            frame_energies=frame_energies,
            speech_threshold=speech_threshold,
            duration_sec=duration_sec,
            target_set=target_set,
        )

        stressed_hits: list[str] = []
        missed_targets: list[str] = []
        for t in targets:
            t_low = t.lower()
            matching = [wt for wt in aligned_words if wt.word.lower().strip("'’") == t_low]
            if matching and any(m.is_stressed for m in matching):
                stressed_hits.append(t)
            else:
                missed_targets.append(t)

        if not targets:
            stress_score = 0.85
        elif len(words) <= 2:
            stress_score = 0.80 if voiced_energies else 0.45
        else:
            hit_ratio = len(stressed_hits) / len(targets)
            modulation_bonus = 0.12 if dynamic_range_db >= 4.0 else 0.0
            stress_score = round(min(1.0, max(0.35, 0.42 + 0.48 * hit_ratio + modulation_bonus)), 2)

        # 4. Acoustic clarity score from SNR & pause naturalness
        snr_norm = min(1.0, max(0.25, (snr_db + 4.0) / 22.0))
        pause_penalty = 0.15 if pause_ratio > 0.68 else 0.0
        clarity_score = round(max(0.30, min(1.0, 0.35 + 0.65 * snr_norm - pause_penalty)), 2)

        overall = round(
            0.40 * stress_score + 0.32 * pacing_score + 0.28 * clarity_score,
            2,
        )

        # 5. L1 -> L2 phonological drills
        drills = self._extract_phoneme_drills(transcript)

        coaching_en, coaching_masri = self._build_milo_feedback(
            pacing_verdict=pacing_verdict,
            wpm=wpm,
            stressed_hits=stressed_hits,
            missed_targets=missed_targets,
            drills=drills,
            snr_db=snr_db,
        )

        return PronunciationReport(
            overall_score=overall,
            stress_accuracy_score=stress_score,
            pacing_score=round(pacing_score, 2),
            clarity_score=clarity_score,
            duration_sec=duration_sec,
            words_per_minute=wpm,
            articulation_wpm=articulation_wpm,
            pause_ratio=pause_ratio,
            snr_db=snr_db,
            dynamic_range_db=dynamic_range_db,
            pacing_verdict=pacing_verdict,
            target_stress_words=targets,
            stressed_target_hits=stressed_hits,
            missed_stress_targets=missed_targets,
            word_timings=aligned_words,
            phoneme_drills=drills,
            milo_coaching_en=coaching_en,
            milo_coaching_masri=coaching_masri,
        )

    def _align_word_energies(
        self,
        *,
        words: list[str],
        word_timings: list[WordTiming] | None,
        frame_energies: list[float],
        speech_threshold: float,
        duration_sec: float,
        target_set: set[str],
    ) -> list[WordTiming]:
        if not words:
            return []

        n_frames = len(frame_energies)
        frame_sec = self.frame_ms / 1000.0

        # Identify active speech onset & offset frames so silence padding doesn't skew proportional alignment
        active_indices = [i for i, e in enumerate(frame_energies) if e >= speech_threshold]
        start_frame = active_indices[0] if active_indices else 0
        end_frame = (active_indices[-1] + 1) if active_indices else n_frames
        active_start_sec = start_frame * frame_sec
        active_span_sec = max(frame_sec, (end_frame - start_frame) * frame_sec)

        raw_windows: list[tuple[str, float, float, float]] = []
        if word_timings and len(word_timings) == len(words):
            for wt in word_timings:
                raw_windows.append((wt.word, wt.start_sec, max(wt.start_sec + frame_sec, wt.end_sec), wt.confidence))
        else:
            syllables = [estimate_syllables(w) for w in words]
            total_syl = max(1, sum(syllables))
            cursor = active_start_sec
            for w, syl in zip(words, syllables, strict=True):
                span = active_span_sec * (syl / total_syl)
                w_end = min(duration_sec, cursor + span)
                raw_windows.append((w, round(cursor, 3), round(max(cursor + frame_sec, w_end), 3), 0.85))
                cursor = w_end

        energies: list[float] = []
        durations_norm: list[float] = []
        for w, s_sec, e_sec, _ in raw_windows:
            f_lo = max(0, min(n_frames - 1, int(s_sec / frame_sec)))
            f_hi = max(f_lo + 1, min(n_frames, int(math.ceil(e_sec / frame_sec))))
            slice_e = frame_energies[f_lo:f_hi]
            # Blend peak (65%) and mean (35%) energy to capture vowel nucleus stress accurately
            peak_e = max(slice_e)
            mean_e = sum(slice_e) / len(slice_e)
            w_energy = 0.65 * peak_e + 0.35 * mean_e
            energies.append(w_energy)
            syl = estimate_syllables(w)
            durations_norm.append((e_sec - s_sec) / syl)

        mean_energy = sum(energies) / len(energies)
        variance = sum((e - mean_energy) ** 2 for e in energies) / len(energies)
        std_energy = math.sqrt(variance) if variance > 1e-3 else 1.5
        mean_dur = sum(durations_norm) / len(durations_norm) if durations_norm else 0.15

        out: list[WordTiming] = []
        for (w, s_sec, e_sec, conf), w_energy, dur_per_syl in zip(
            raw_windows, energies, durations_norm, strict=True
        ):
            e_z = (w_energy - mean_energy) / std_energy
            dur_bonus = 0.35 * ((dur_per_syl - mean_dur) / max(0.05, mean_dur))
            z = round(e_z + dur_bonus, 2)
            is_target = w.lower().strip("'’") in target_set
            # Stressed if noticeably above utterance mean prominence (or single-word utterance above threshold)
            is_stressed = bool(z >= 0.28 or (len(words) == 1 and w_energy >= speech_threshold))
            out.append(
                WordTiming(
                    word=w,
                    start_sec=s_sec,
                    end_sec=e_sec,
                    confidence=conf,
                    energy_db=round(w_energy, 1),
                    prominence_zscore=z,
                    is_stressed=is_stressed,
                    is_target_focus=is_target,
                )
            )
        return out

    def _extract_phoneme_drills(self, transcript: str) -> list[PhonemeDrill]:
        drills: list[PhonemeDrill] = []
        seen_categories: set[str] = set()
        for category, pattern, target_sound, tip_en, tip_masri in L1_PHONEME_RULES:
            match = pattern.search(transcript)
            if match and category not in seen_categories:
                seen_categories.add(category)
                drills.append(
                    PhonemeDrill(
                        category=category,
                        word=match.group(0),
                        target_sound=target_sound,
                        tip_en=tip_en,
                        tip_masri=tip_masri,
                        is_l1_arabic_transfer=True,
                    )
                )
        return drills[:3]

    def _build_milo_feedback(
        self,
        *,
        pacing_verdict: PacingVerdict,
        wpm: float,
        stressed_hits: list[str],
        missed_targets: list[str],
        drills: list[PhonemeDrill],
        snr_db: float,
    ) -> tuple[str, str]:
        en_parts: list[str] = []
        ar_parts: list[str] = []

        if stressed_hits and not missed_targets:
            en_parts.append(f"Great vocal emphasis on {', '.join(stressed_hits)}!")
            ar_parts.append(f"برافو! التشديد الصوتي كان واضح جداً على {', '.join(stressed_hits)}.")
        elif stressed_hits and missed_targets:
            en_parts.append(
                f"Nice emphasis on {', '.join(stressed_hits)}; try giving {', '.join(missed_targets)} a slightly louder, longer vowel peak."
            )
            ar_parts.append(
                f"شدّدت كويس على {', '.join(stressed_hits)} — جرّب تبرز كلمة {', '.join(missed_targets)} بنبرة أوضح."
            )
        elif missed_targets:
            en_parts.append(
                f"Your pitch sounded even across words — punch {', '.join(missed_targets)} slightly louder so your key point stands out."
            )
            ar_parts.append(
                f"نبرة الصوت كانت متساوية — علّي صوتك سنة وطوّل المد شوية في {', '.join(missed_targets)} عشان المعنى يبان."
            )

        if pacing_verdict == "optimal":
            en_parts.append(f"Natural conversational pace ({round(wpm)} WPM).")
            ar_parts.append(f"سرعة كلامك طبيعية ومريحة ({round(wpm)} كلمة/دقيقة).")
        elif pacing_verdict == "too_fast":
            en_parts.append(f"You spoke briskly ({round(wpm)} WPM) — pause briefly before key ideas.")
            ar_parts.append(f"سرعتك كانت سريعة شوية ({round(wpm)} كلمة/دقيقة) — خد وقفة خفيفة قبل الكلمات المهمة.")
        elif pacing_verdict == "too_slow":
            en_parts.append(f"Steady start ({round(wpm)} WPM) — try linking short words together smoothly.")
            ar_parts.append("بداية هادية — جرّب تربط الكلمات القصيرة ببعض عشان الإيقاع يبقى أسرع شوية.")
        else:
            en_parts.append("Try speaking a full sentence so Milo can measure your natural rhythm.")
            ar_parts.append("جرّب تقول جملة كاملة عشان مايلو يقدر يقيس إيقاع كلامك صح.")

        if snr_db < 6.0:
            en_parts.append("Audio was a bit quiet — speak slightly closer to the mic if possible.")
        elif drills:
            en_parts.append(f"Focus sound in '{drills[0].word}': {drills[0].tip_en}")
            ar_parts.append(f"ملحوظة نُطق في '{drills[0].word}': {drills[0].tip_masri}")

        return " ".join(en_parts), " ".join(ar_parts)

    def _empty_report(self, targets: list[str]) -> PronunciationReport:
        return PronunciationReport(
            overall_score=0.0,
            stress_accuracy_score=0.0,
            pacing_score=0.0,
            clarity_score=0.0,
            duration_sec=0.0,
            words_per_minute=0.0,
            articulation_wpm=0.0,
            pause_ratio=1.0,
            snr_db=0.0,
            dynamic_range_db=0.0,
            pacing_verdict="too_short",
            target_stress_words=targets,
            stressed_target_hits=[],
            missed_stress_targets=targets,
            word_timings=[],
            phoneme_drills=[],
            milo_coaching_en="No audio frames were captured. Check your microphone and try recording again.",
            milo_coaching_masri="مفيش صوت اتسجّل. اتأكد من الميكروفون وجرّب تاني.",
        )
