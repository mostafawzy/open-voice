"""Provider-agnostic tiered LLM router with Pydantic self-repair and local heuristic engine."""

from __future__ import annotations

import json
import re
import time
import uuid
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from open_voice.config import ResolvedProvider, Settings
from open_voice.observability.telemetry import NodeTelemetry, get_tracer

from .schemas import (
    ArgumentDiagnostic,
    BilingualScaffoldOutput,
    DetectedError,
    FluencyDiagnostic,
    GrammarDiagnostic,
    LLMCallResult,
    ModelTier,
    RoleplayTurnOutput,
    SynthesizedReviewLesson,
)

T = TypeVar("T", bound=BaseModel)

# Approximate USD per 1M tokens (input, output)
MODEL_COSTS_PER_1M: dict[str, tuple[float, float]] = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.5-pro": (1.25, 10.00),
    "claude-haiku-4-5": (0.80, 4.00),
    "claude-sonnet-4-5": (3.00, 15.00),
    "local-heuristic-fast": (0.0, 0.0),
    "local-heuristic-reasoning": (0.0, 0.0),
}

ARABIC_SCRIPT_RE = re.compile(r"[\u0600-\u06FF]+")
FRANCO_ARAB_RE = re.compile(
    r"\b(ya3ni|ana|3ayez|3ayza|msh|mesh|enta|enty|tab|keda|awi|el|7aga|5alas|ew3a|yalla|bardo|ezzay|leh|eh)\b",
    re.IGNORECASE,
)

PREPOSITION_TRANSFERS: list[tuple[re.Pattern[str], str, str, str]] = [
    (
        re.compile(r"\bmarried from\b", re.IGNORECASE),
        "married from",
        "married to",
        "In English we say 'married to' someone, not 'married from' (متجوز من).",
    ),
    (
        re.compile(r"\bafraid from\b", re.IGNORECASE),
        "afraid from",
        "afraid of",
        "Use 'afraid of' in English, not 'afraid from' (خايف من).",
    ),
    (
        re.compile(r"\bdiscuss about\b", re.IGNORECASE),
        "discuss about",
        "discuss",
        "'Discuss' already includes 'about' — drop 'about' (e.g., 'discuss the plan').",
    ),
    (
        re.compile(r"\bdepends from\b", re.IGNORECASE),
        "depends from",
        "depends on",
        "In English we say 'depends on', not 'depends from' (يعتمد على).",
    ),
    (
        re.compile(r"\bdepend from\b", re.IGNORECASE),
        "depend from",
        "depend on",
        "In English we say 'depend on', not 'depend from' (يعتمد على).",
    ),
    (
        re.compile(r"\bexplain me\b", re.IGNORECASE),
        "explain me",
        "explain to me",
        "'Explain' needs 'to' before a person: 'explain it to me'.",
    ),
    (
        re.compile(r"\barrived to\b", re.IGNORECASE),
        "arrived to",
        "arrived at",
        "Use 'arrive at' (a place/station) or 'arrive in' (a city/country), not 'arrive to'.",
    ),
    (
        re.compile(r"\blisten music\b", re.IGNORECASE),
        "listen music",
        "listen to music",
        "Always add 'to' after 'listen' before an object: 'listen to music'.",
    ),
    (
        re.compile(r"\bresponsible of\b", re.IGNORECASE),
        "responsible of",
        "responsible for",
        "Use 'responsible for' in English (مسؤول عن).",
    ),
]

ARTICLE_OVERUSE_RE = re.compile(
    r"\bthe\s+(life|work|english|experience|happiness|technology|friendship|honesty|success)\b",
    re.IGNORECASE,
)

MISSING_COPULA_RE = re.compile(
    r"(?<!\bam\s)(?<!\bis\s)(?<!\bare\s)(?<!\bwas\s)(?<!\bwere\s)(?<!\bbe\s)(?<!\bbeen\s)"
    r"\b(i|he|she|we|they)\s+(happy|ready|busy|tired|late|excited|worried|angry|hungry|from|here|available|a\s+student|an\s+engineer|a\s+developer)\b",
    re.IGNORECASE,
)

PAST_MISMATCH_PATTERNS: list[tuple[str, str]] = [
    ("go", "went"),
    ("buy", "bought"),
    ("make", "made"),
    ("do", "did"),
    ("come", "came"),
    ("meet", "met"),
    ("see", "saw"),
    ("take", "took"),
    ("have", "had"),
    ("eat", "ate"),
    ("sleep", "slept"),
]

SVA_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"\b(he|she|it)\s+go\b", re.IGNORECASE), "go", "goes"),
    (re.compile(r"\b(he|she|it)\s+want\b", re.IGNORECASE), "want", "wants"),
    (re.compile(r"\b(he|she|it)\s+have\b", re.IGNORECASE), "have", "has"),
    (re.compile(r"\b(he|she|it)\s+like\b", re.IGNORECASE), "like", "likes"),
    (re.compile(r"\bpeople\s+is\b", re.IGNORECASE), "people is", "people are"),
]

INFORMAL_MARKERS = re.compile(
    r"\b(gonna|wanna|gotta|bruh|dude|whatever|lol|idk|nope|yeah|kinda|sorta|give it now)\b",
    re.IGNORECASE,
)

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "to", "of", "in", "on", "at", "for", "with",
    "is", "are", "am", "was", "were", "be", "been", "i", "you", "we", "they", "he", "she",
    "it", "my", "our", "your", "their", "this", "that", "so", "if", "as", "by", "from",
    "would", "could", "should", "can", "will", "just", "very", "also", "have", "has", "do",
}

ERROR_REVIEW_TEMPLATES: dict[str, dict[str, Any]] = {
    "l1_preposition_transfer": {
        "title": "Fix tricky English prepositions",
        "masri_title": "ظبّط حروف الجر في الإنجليزي",
        "pal_id": "pip",
        "scenario_context": "You're chatting with a new coworker about a project deadline and what your team relies on.",
        "model_response": "Success depends on clear communication. I'm responsible for testing, and I'm not afraid of sharing risks early.",
        "prompt": "Write two sentences about your work or studies using 'depend on', 'responsible for', or 'afraid of'.",
        "masri_hint": "خد بالك: بنقول depend on و responsible for و afraid of — مش from ولا of.",
        "check_question": "Which sentence uses the natural English preposition?",
        "check_options": [
            "We depend from our mentor.",
            "We depend on our mentor.",
            "I'm afraid from speaking.",
        ],
        "correct_index": 1,
    },
    "l1_missing_copula": {
        "title": "Keep am / is / are in the sentence",
        "masri_title": "متنساش am و is و are",
        "pal_id": "pip",
        "scenario_context": "A teammate asks how ready you are for today's presentation.",
        "model_response": "I am ready for the demo. My slides are simple, and the team is excited to answer questions.",
        "prompt": "Write three short sentences describing how you feel today, where you are, and what you are working on.",
        "masri_hint": "في الإنجليزي لازم فعل مساعد (am / is / are) بين الفاعل والصفة — يعني 'I am ready' مش 'I ready'.",
        "check_question": "Which sentence is grammatically complete in English?",
        "check_options": [
            "She ready for the meeting.",
            "She is ready for the meeting.",
            "We happy with the result.",
        ],
        "correct_index": 1,
    },
    "l1_article_overuse": {
        "title": "Drop unnecessary 'the' with general ideas",
        "masri_title": "امتى نشيل the مع الأفكار العامة",
        "pal_id": "cleo",
        "scenario_context": "You are explaining what motivates you in an interview.",
        "model_response": "Experience teaches you more than theory alone, and technology helps teams work faster.",
        "prompt": "Write two sentences about life, work, experience, or technology without adding 'the' before general nouns.",
        "masri_hint": "في المصري بنحط 'الـ' قبل الكلام العام (الحياة، الشغل)، بس في الإنجليزي بنسيبها من غير the.",
        "check_question": "Which sentence sounds most natural when speaking generally?",
        "check_options": [
            "The experience matters in the life.",
            "Experience matters in life.",
            "I am learning the English for the work.",
        ],
        "correct_index": 1,
    },
    "tense_aspect_mismatch": {
        "title": "Match past time clues with past verbs",
        "masri_title": "ظبّط زمن الماضي مع yesterday و last week",
        "pal_id": "pip",
        "scenario_context": "You're giving a quick stand-up update about yesterday's tasks.",
        "model_response": "Yesterday I went to the client office and met the designer. Last week we made the prototype simpler.",
        "prompt": "Describe two things you did yesterday or last week using irregular past verbs (went, made, saw, met, bought).",
        "masri_hint": "لو فيه yesterday أو last week، حوّل الفعل للماضي على طول (go ← went، make ← made).",
        "check_question": "Which verb fits: 'Yesterday, I ___ the new design to the team.'?",
        "check_options": ["showed", "show", "showing"],
        "correct_index": 0,
    },
    "missing_reason": {
        "title": "Link your choice to a clear reason",
        "masri_title": "اربط رأيك بسبب واضح",
        "pal_id": "finn",
        "scenario_context": "Your team must choose between launching a quick pilot or waiting for full polish.",
        "model_response": "I recommend a small pilot because we can gather real feedback early without risking the main release.",
        "prompt": "Pick an option for a team decision and justify it using 'because' or 'so that'.",
        "masri_hint": "ابدأ بقرارك وبعدين اربطه بالسبب بكلمة because أو so that عشان رأيك يبقى مقنع.",
        "check_question": "Which phrase introduces an explicit reason?",
        "check_options": ["For example", "Because we need feedback", "Anyway"],
        "correct_index": 1,
    },
    "missing_example": {
        "title": "Support opinions with concrete examples",
        "masri_title": "دعّم رأيك بمثال حقيقي",
        "pal_id": "finn",
        "scenario_context": "You are pitching a weekly study group to your classmates.",
        "model_response": "Short pair exercises help everyone participate. For example, we can spend ten minutes role-playing an interview.",
        "prompt": "State one idea you believe in and back it up with 'for example' or 'such as'.",
        "masri_hint": "بعد ما تقول رأيك، زوّد جملة بتبدأ بـ 'For example,' عشان اللي بيسمعك يتخيّل الفكرة.",
        "check_question": "Which sentence gives concrete supporting evidence?",
        "check_options": [
            "Workshops are very good for everyone.",
            "For example, pairs can practice a 2-minute pitch.",
            "I think it is better.",
        ],
        "correct_index": 1,
    },
}


def estimate_tokens(text: str) -> int:
    """Cheap token estimate (~4 characters per token)."""
    return max(1, (len(text) + 3) // 4)


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    rates = MODEL_COSTS_PER_1M.get(model)
    if rates is None:
        if "mini" in model or "flash" in model or "haiku" in model:
            rates = (0.15, 0.60)
        elif "local" in model:
            rates = (0.0, 0.0)
        else:
            rates = (2.50, 10.00)
    in_cost, out_cost = rates
    return round((input_tokens * in_cost + output_tokens * out_cost) / 1_000_000, 8)


def _strip_json_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _extract_stress_words(text: str) -> list[str]:
    words = re.findall(r"[A-Za-z']+", text)
    candidates: list[str] = []
    seen: set[str] = set()
    for word in words:
        low = word.lower()
        if low in STOPWORDS or len(low) < 4 or low in seen:
            continue
        seen.add(low)
        candidates.append(word)
    # Prefer informative/contrast words near start and end
    if len(candidates) > 4:
        return candidates[:2] + candidates[-2:]
    return candidates or ["clarity", "because"]


class LLMRouter:
    """Routes structured generation calls across OpenAI-compatible, Gemini, Anthropic, or local engine."""

    def __init__(
        self,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or Settings()
        self._http_client = http_client

    @property
    def active_provider(self) -> ResolvedProvider:
        return self.settings.resolve_active_provider()

    async def generate_structured(
        self,
        *,
        task: str,
        agent_pal: str,
        tier: ModelTier,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        context: dict[str, Any] | None = None,
        trace_id: str = "",
    ) -> LLMCallResult[T]:
        provider = self.active_provider
        model = self.settings.resolve_model_name(tier, provider)
        tracer = get_tracer("open_voice.llm")
        start = time.perf_counter()
        retries = 0
        fallback_used = False
        prompt_text = user_prompt
        in_tokens = estimate_tokens(system_prompt + user_prompt)
        out_tokens = 0
        parsed: T | None = None

        with tracer.start_as_current_span(f"llm.{task}") as span:
            span.set_attribute("agent.pal", agent_pal)
            span.set_attribute("llm.provider", provider)
            span.set_attribute("llm.model", model)
            span.set_attribute("llm.tier", tier)

            if provider != "local":
                schema_hint = json.dumps(response_model.model_json_schema(), ensure_ascii=False)
                repair_suffix = ""
                for attempt in range(self.settings.max_structured_retries + 1):
                    try:
                        raw_json, u_in, u_out = await self._dispatch_remote(
                            provider=provider,
                            model=model,
                            system_prompt=system_prompt,
                            user_prompt=prompt_text + repair_suffix,
                            schema_hint=schema_hint,
                            tool_name=f"emit_{response_model.__name__.lower()}",
                        )
                        in_tokens = max(in_tokens, u_in)
                        out_tokens += u_out
                        cleaned = _strip_json_fences(raw_json)
                        parsed = response_model.model_validate(json.loads(cleaned))
                        break
                    except (ValidationError, json.JSONDecodeError, ValueError) as exc:
                        retries += 1
                        if attempt >= self.settings.max_structured_retries:
                            if self.settings.fallback_to_local:
                                fallback_used = True
                                span.set_attribute("llm.fallback_reason", f"validation_failed: {exc}")
                                break
                            raise
                        repair_suffix = (
                            "\n\nYour previous JSON failed schema validation:\n"
                            f"{exc}\nReturn ONLY valid JSON matching the schema exactly."
                        )
                    except httpx.HTTPError as exc:
                        if self.settings.fallback_to_local:
                            fallback_used = True
                            span.set_attribute("llm.fallback_reason", f"http_error: {exc}")
                            break
                        raise

            if parsed is None:
                used_provider: ResolvedProvider = "local"
                used_model = self.settings.resolve_model_name(tier, "local")
                parsed = self._local_heuristic_generate(response_model, user_prompt, context or {})
                out_tokens = estimate_tokens(parsed.model_dump_json())
                if fallback_used:
                    provider_out = used_provider
                    model_out = used_model
                else:
                    provider_out = "local"
                    model_out = used_model
            else:
                provider_out = provider
                model_out = model

            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            cost = estimate_cost_usd(model_out, in_tokens, out_tokens)
            span.set_attribute("llm.latency_ms", latency_ms)
            span.set_attribute("llm.retries", retries)
            span.set_attribute("llm.fallback_used", fallback_used)
            span.set_attribute("llm.cost_usd", cost)

            telemetry = NodeTelemetry(
                trace_id=trace_id,
                node=task,
                agent_pal=agent_pal,
                provider=provider_out,
                model=model_out,
                tier=tier,
                latency_ms=latency_ms,
                input_tokens=in_tokens,
                output_tokens=out_tokens,
                estimated_cost_usd=cost,
                retries=retries,
                fallback_used=fallback_used,
            )
            return LLMCallResult(parsed=parsed, telemetry=telemetry)

    async def _dispatch_remote(
        self,
        *,
        provider: ResolvedProvider,
        model: str,
        system_prompt: str,
        user_prompt: str,
        schema_hint: str,
        tool_name: str,
    ) -> tuple[str, int, int]:
        if provider == "openai":
            return await self._call_openai_compatible(model, system_prompt, user_prompt, schema_hint)
        if provider == "gemini":
            return await self._call_gemini(model, system_prompt, user_prompt, schema_hint)
        if provider == "anthropic":
            return await self._call_anthropic(model, system_prompt, user_prompt, schema_hint, tool_name)
        raise ValueError(f"Unsupported remote provider: {provider}")

    async def _post_json(
        self, url: str, headers: dict[str, str], payload: dict[str, Any]
    ) -> dict[str, Any]:
        if self._http_client is not None:
            resp = await self._http_client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            return resp.json()
        async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            return resp.json()

    async def _call_openai_compatible(
        self, model: str, system_prompt: str, user_prompt: str, schema_hint: str
    ) -> tuple[str, int, int]:
        url = f"{self.settings.openai_base_url.rstrip('/')}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.settings.openai_api_key:
            headers["Authorization"] = f"Bearer {self.settings.openai_api_key}"
        payload = {
            "model": model,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": f"{system_prompt}\nJSON Schema:\n{schema_hint}"},
                {"role": "user", "content": user_prompt},
            ],
        }
        data = await self._post_json(url, headers, payload)
        content = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        return (
            content,
            int(usage.get("prompt_tokens", estimate_tokens(system_prompt + user_prompt))),
            int(usage.get("completion_tokens", estimate_tokens(content))),
        )

    async def _call_gemini(
        self, model: str, system_prompt: str, user_prompt: str, schema_hint: str
    ) -> tuple[str, int, int]:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            f"?key={self.settings.gemini_api_key}"
        )
        payload = {
            "systemInstruction": {
                "parts": [{"text": f"{system_prompt}\nJSON Schema:\n{schema_hint}"}]
            },
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
            },
        }
        data = await self._post_json(url, {"Content-Type": "application/json"}, payload)
        content = data["candidates"][0]["content"]["parts"][0]["text"]
        usage = data.get("usageMetadata", {})
        return (
            content,
            int(usage.get("promptTokenCount", estimate_tokens(system_prompt + user_prompt))),
            int(usage.get("candidatesTokenCount", estimate_tokens(content))),
        )

    async def _call_anthropic(
        self, model: str, system_prompt: str, user_prompt: str, schema_hint: str, tool_name: str
    ) -> tuple[str, int, int]:
        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "Content-Type": "application/json",
            "x-api-key": self.settings.anthropic_api_key or "",
            "anthropic-version": "2023-06-01",
        }
        schema_dict = json.loads(schema_hint)
        payload = {
            "model": model,
            "max_tokens": 1024,
            "system": system_prompt,
            "tools": [
                {
                    "name": tool_name,
                    "description": "Emit the validated structured tutoring output.",
                    "input_schema": schema_dict,
                }
            ],
            "tool_choice": {"type": "tool", "name": tool_name},
            "messages": [{"role": "user", "content": user_prompt}],
        }
        data = await self._post_json(url, headers, payload)
        tool_input: Any = {}
        for block in data.get("content", []):
            if block.get("type") == "tool_use":
                tool_input = block.get("input", {})
                break
        content = json.dumps(tool_input, ensure_ascii=False)
        usage = data.get("usage", {})
        return (
            content,
            int(usage.get("input_tokens", estimate_tokens(system_prompt + user_prompt))),
            int(usage.get("output_tokens", estimate_tokens(content))),
        )

    # ------------------------------------------------------------------
    # Deterministic high-fidelity linguistic engine for local / fallback
    # ------------------------------------------------------------------

    def _local_heuristic_generate(
        self, response_model: type[T], user_prompt: str, context: dict[str, Any]
    ) -> T:
        utterance = str(context.get("user_input", user_prompt)).strip()
        if response_model is GrammarDiagnostic:
            return self._heuristic_grammar(utterance)  # type: ignore[return-value]
        if response_model is ArgumentDiagnostic:
            return self._heuristic_argument(utterance, context)  # type: ignore[return-value]
        if response_model is FluencyDiagnostic:
            return self._heuristic_fluency(utterance, context)  # type: ignore[return-value]
        if response_model is RoleplayTurnOutput:
            return self._heuristic_roleplay(utterance, context)  # type: ignore[return-value]
        if response_model is BilingualScaffoldOutput:
            return self._heuristic_scaffold(utterance, context)  # type: ignore[return-value]
        if response_model is SynthesizedReviewLesson:
            return self._heuristic_review(context)  # type: ignore[return-value]
        raise ValueError(f"No local heuristic generator for {response_model.__name__}")

    def _heuristic_grammar(self, text: str) -> GrammarDiagnostic:
        errors: list[DetectedError] = []
        corrected = text

        # 1. Preposition transfer (Egyptian Arabic -> English)
        for pattern, _bad, good, explanation in PREPOSITION_TRANSFERS:
            match = pattern.search(corrected)
            if match:
                errors.append(
                    DetectedError(
                        category="l1_preposition_transfer",
                        span=match.group(0),
                        correction=good,
                        explanation=explanation,
                        is_l1_arabic_transfer=True,
                        severity="medium",
                    )
                )
                corrected = pattern.sub(good, corrected)

        # 2. Missing copula (e.g., "I happy", "She ready")
        for match in MISSING_COPULA_RE.finditer(text):
            subj = match.group(1)
            pred = match.group(2)
            verb = "am" if subj.lower() == "i" else ("is" if subj.lower() in {"he", "she"} else "are")
            fix = f"{subj} {verb} {pred}"
            errors.append(
                DetectedError(
                    category="l1_missing_copula",
                    span=match.group(0),
                    correction=fix,
                    explanation=(
                        "English present-tense sentences require a linking verb (am/is/are) "
                        "between the subject and adjective/noun — unlike Arabic nominal sentences."
                    ),
                    is_l1_arabic_transfer=True,
                    severity="high",
                )
            )
            corrected = corrected.replace(match.group(0), fix, 1)

        # 3. Definite article overuse before abstract/uncountable nouns
        for match in ARTICLE_OVERUSE_RE.finditer(text):
            noun = match.group(1)
            errors.append(
                DetectedError(
                    category="l1_article_overuse",
                    span=match.group(0),
                    correction=noun,
                    explanation=(
                        f"Avoid 'the' before general/abstract '{noun}' in English (Arabic uses 'الـ' here, "
                        "but English leaves general concepts bare)."
                    ),
                    is_l1_arabic_transfer=True,
                    severity="low",
                )
            )
            corrected = re.sub(re.escape(match.group(0)), noun, corrected, count=1)

        # 4. Past tense mismatch with past time marker
        if re.search(r"\b(yesterday|last\s+(?:week|month|year|night|friday|monday))\b", text, re.IGNORECASE):
            for base, past in PAST_MISMATCH_PATTERNS:
                pat = re.compile(rf"\b(i|we|they|he|she)\s+{base}\b", re.IGNORECASE)
                match = pat.search(corrected)
                if match:
                    replacement = f"{match.group(1)} {past}"
                    errors.append(
                        DetectedError(
                            category="tense_aspect_mismatch",
                            span=match.group(0),
                            correction=replacement,
                            explanation=f"Because you used a past time marker, change '{base}' to past tense '{past}'.",
                            is_l1_arabic_transfer=False,
                            severity="high",
                        )
                    )
                    corrected = pat.sub(replacement, corrected, count=1)
                    break

        # 5. Subject-verb agreement
        for pat, _bad_part, good_part in SVA_PATTERNS:
            match = pat.search(corrected)
            if match:
                span_txt = match.group(0)
                if "people" in span_txt.lower():
                    fix = good_part
                else:
                    fix = f"{match.group(1)} {good_part}"
                errors.append(
                    DetectedError(
                        category="subject_verb_agreement",
                        span=span_txt,
                        correction=fix,
                        explanation=f"Match the verb form with the subject: use '{fix}'.",
                        is_l1_arabic_transfer=False,
                        severity="medium",
                    )
                )
                corrected = pat.sub(fix, corrected, count=1)

        # 6. Arabic / Franco-Arab code-switching
        ar_match = ARABIC_SCRIPT_RE.search(text)
        fr_match = FRANCO_ARAB_RE.search(text)
        if ar_match or fr_match:
            span_txt = ar_match.group(0) if ar_match else fr_match.group(0)  # type: ignore[union-attr]
            errors.append(
                DetectedError(
                    category="code_switching_interference",
                    span=span_txt,
                    correction="[English phrase]",
                    explanation="You switched briefly into Egyptian Arabic — totally fine while learning! Try replacing that phrase in English.",
                    is_l1_arabic_transfer=True,
                    severity="low",
                )
            )

        words = text.split()
        penalty = 0.0
        for err in errors:
            penalty += 0.18 if err.severity == "high" else (0.12 if err.severity == "medium" else 0.08)
        if len(words) < 4:
            penalty += 0.25
        score = round(max(0.25, min(1.0, 0.96 - penalty)), 2)

        if not errors and len(words) >= 5:
            praise = "Clean sentence structure — no recurring grammar or L1 transfer slips spotted!"
            tip = "Try adding a connecting phrase like 'whereas' or 'so that' to push into B1–B2 territory."
        elif not errors:
            praise = "Good start with accurate wording."
            tip = "Expand your answer into a full sentence with a verb and a specific detail."
        else:
            l1_count = sum(1 for e in errors if e.is_l1_arabic_transfer)
            praise = "Your meaning came through clearly."
            tip = (
                f"Pip spotted {l1_count} Egyptian Arabic -> English transfer clue(s): "
                f"{errors[0].explanation}"
                if l1_count
                else errors[0].explanation
            )

        return GrammarDiagnostic(
            score=score,
            errors=errors,
            corrected_sentence=corrected.strip(),
            praise=praise,
            tip=tip,
        )

    def _heuristic_argument(self, text: str, context: dict[str, Any]) -> ArgumentDiagnostic:
        low = text.lower()
        words = re.findall(r"[A-Za-z']+", text)
        word_count = len(words)
        item_id = str(context.get("item_id", ""))
        hidden_triggered = bool(context.get("hidden_constraint_triggered", False))

        has_clear_claim = bool(
            re.search(
                r"\b(i['’]?d choose|i recommend|i prefer|i think|we should|i propose|my plan|i would|let['’]?s|i['’]?m|i am|could i|would it be)\b",
                low,
            )
            or word_count >= 8
        )
        has_explicit_reason = bool(
            re.search(r"\b(because|since|so that|the reason|due to|therefore|as a result|so we can|in order to)\b", low)
        )
        has_concrete_example = bool(
            re.search(r"\b(for example|for instance|such as|specifically|like when|pairs|prototype|survey|seat|platform|monday|friday|morning|six|three|ten|minutes)\b", low)
            or bool(re.search(r"\d", text))
        )
        has_personal_ownership = bool(
            re.search(r"\b(i built|i created|i designed|i tested|i led|i managed|i wrote|i called|i checked|i can|i will|i['’]?ll|my role|my part|my contribution|\bi\b)\b", low)
        )
        addressed_constraint = bool(
            not hidden_triggered
            or re.search(
                r"\b(beginner|beginners|newcomer|client|budget|risk|pilot|backup|alternative|delay|step by step|non[- ]?technical|impact|users|team|outside)\b",
                low,
            )
        )

        raw_score = 0.25
        if has_clear_claim:
            raw_score += 0.20
        if has_explicit_reason:
            raw_score += 0.20
        if has_concrete_example:
            raw_score += 0.18
        if has_personal_ownership:
            raw_score += 0.10
        if addressed_constraint and hidden_triggered:
            raw_score += 0.07
        if word_count < 5:
            raw_score -= 0.15
        score = round(max(0.15, min(1.0, raw_score)), 2)

        if word_count < 6:
            cefr = "A1"
        elif score >= 0.85 and word_count >= 18 and has_explicit_reason and has_concrete_example:
            cefr = "B2"
        elif score >= 0.65 and has_explicit_reason:
            cefr = "B1"
        else:
            cefr = "A2"

        if has_explicit_reason and has_concrete_example:
            strength = "Strong reasoning paired with a concrete supporting detail."
        elif has_explicit_reason:
            strength = "You clearly explained the 'why' behind your choice."
        elif has_clear_claim:
            strength = "You stated your main point clearly."
        else:
            strength = "You shared an initial thought to build on."

        if item_id == "interview" and not re.search(r"\b(i|my)\b", low):
            next_imp = "Make your own contribution clear using 'I built / I tested / I decided...'."
        elif not has_explicit_reason:
            next_imp = "Link your point to a reason using 'because', 'since', or 'so that'."
        elif not has_concrete_example:
            next_imp = "Add one concrete example ('for example, ...') so listeners can picture it."
        elif hidden_triggered and not addressed_constraint:
            next_imp = "Directly address the new constraint before proposing your next step."
        else:
            next_imp = "Finish with a clear next step and owner to sound executive-ready."

        return ArgumentDiagnostic(
            score=score,
            has_clear_claim=has_clear_claim,
            has_explicit_reason=has_explicit_reason,
            has_concrete_example=has_concrete_example,
            has_personal_ownership=has_personal_ownership,
            addressed_constraint=addressed_constraint,
            estimated_cefr=cefr,  # type: ignore[arg-type]
            strength=strength,
            next_improvement=next_imp,
        )

    def _heuristic_fluency(self, text: str, context: dict[str, Any]) -> FluencyDiagnostic:
        cefr_level = str(context.get("cefr_level", "A2-B1"))
        item_id = str(context.get("item_id", ""))
        workplace = any(tag in cefr_level for tag in ("B1", "B2")) or item_id in {
            "interview",
            "team",
            "cv",
            "profile",
            "priorities",
            "register",
        }
        informal_hits = INFORMAL_MARKERS.findall(text)
        stress_words = _extract_stress_words(text)
        words = text.split()

        if informal_hits and workplace:
            register_fit = "too_informal"
            score = 0.58
            clarity = f"Watch the casual phrasing ({', '.join(dict.fromkeys(informal_hits))}) in a workplace context."
            upgraded = re.sub(r"\bgonna\b", "going to", text, flags=re.IGNORECASE)
            upgraded = re.sub(r"\bwanna\b", "would like to", upgraded, flags=re.IGNORECASE)
            upgraded = re.sub(r"\bgotta\b", "need to", upgraded, flags=re.IGNORECASE)
            upgraded = re.sub(r"\b(bruh|dude|lol|whatever)\b", "", upgraded, flags=re.IGNORECASE).strip()
            if not upgraded.lower().startswith(("i ", "we ", "could ")):
                upgraded = f"I'd suggest: {upgraded}"
        elif len(words) < 4:
            register_fit = "appropriate"
            score = 0.50
            clarity = "Short phrases work for quick checks, but try a full rhythmic clause aloud."
            upgraded = f"Could you say more? For example: '{text} because it helps the team.'"
        else:
            register_fit = "appropriate"
            score = 0.88 if len(words) >= 8 else 0.76
            clarity = (
                f"Natural pacing. Lean slightly heavier on {', '.join(stress_words[:3])} "
                "when reading this aloud."
            )
            upgraded = (
                text if text.endswith((".", "!", "?")) else text + "."
            )
            if "because" not in text.lower() and len(words) < 15:
                upgraded = f"{upgraded.rstrip('.')} so that everyone stays aligned."

        return FluencyDiagnostic(
            score=round(score, 2),
            register_fit=register_fit,  # type: ignore[arg-type]
            clarity_feedback=clarity,
            stress_focus_words=stress_words,
            natural_upgrade=upgraded,
        )

    def _heuristic_roleplay(self, text: str, context: dict[str, Any]) -> RoleplayTurnOutput:
        turn_number = int(context.get("turn_number", 1))
        mode = str(context.get("mode", "conversation"))
        goals: list[str] = list(context.get("goals", []))
        prior_achieved: list[str] = list(context.get("goals_achieved", []))
        hidden_constraint = str(context.get("hidden_constraint", ""))
        already_triggered = bool(context.get("hidden_constraint_triggered", False))
        follow_up_hint = str(context.get("follow_up", ""))
        low = text.lower()

        achieved = list(prior_achieved)
        has_reason = bool(re.search(r"\b(because|since|so that|due to|therefore)\b", low))
        has_example = bool(re.search(r"\b(for example|for instance|such as|specifically|like)\b", low))
        has_ownership = bool(re.search(r"\b(i built|i created|i designed|i tested|i led|i|my)\b", low))
        addressed_constraint = bool(
            re.search(r"\b(beginner|newcomer|client|budget|risk|pilot|backup|alternative|delay|impact|non[- ]?technical|pair)\b", low)
        )

        if goals:
            if len(text.split()) >= 5 and goals[0] not in achieved:
                achieved.append(goals[0])
            if (has_reason or len(text.split()) >= 12) and len(goals) > 1 and goals[1] not in achieved:
                achieved.append(goals[1])
            if (has_example or (has_ownership and len(text.split()) >= 10)) and len(goals) > 2 and goals[2] not in achieved:
                achieved.append(goals[2])
            if already_triggered and addressed_constraint and len(goals) > 3 and goals[3] not in achieved:
                achieved.append(goals[3])

        trigger_now = False
        if mode == "lesson":
            reply = (
                "Nice attempt! Check Pip, Finn, and Milo's notes below, then try reading your "
                "upgraded sentence aloud once before finishing."
            )
            complete = True
            focus = "Transfer task reviewed"
        elif not already_triggered and hidden_constraint and (turn_number >= 2 or (has_reason and len(text.split()) >= 8)):
            trigger_now = True
            reply = f"I hear your point. Here's a quick twist: {hidden_constraint}"
            focus = "Adapt your plan to the new constraint"
            complete = False
        elif not has_reason:
            reply = "That's a fair pick — what's the main reason behind it? Give me one detail that makes your choice stronger."
            focus = "Add an explicit reason using 'because' or 'since'"
            complete = False
        elif not has_example and not already_triggered:
            reply = "Good reasoning! Can you picture one concrete example of how that would work in practice?"
            focus = "Support your point with a concrete example"
            complete = False
        elif already_triggered and not addressed_constraint and turn_number < 4:
            reply = f"Wait — let's make sure we solve this part too: {follow_up_hint or hidden_constraint}"
            focus = "Address the constraint directly"
            complete = False
        else:
            complete = bool((goals and len(achieved) >= len(goals)) or (already_triggered and turn_number >= 2) or turn_number >= 3)
            if complete:
                reply = (
                    "Great wrap-up! You stated your position clearly, gave solid reasoning, and "
                    "adapted when the situation shifted. Ready to save this session to your progress?"
                )
                focus = "Session goals completed"
            else:
                reply = "Solid progress — can you add one quick next step or deadline so everyone knows what happens next?"
                focus = "Define a concrete next step"

        return RoleplayTurnOutput(
            reply=reply,
            goals_achieved=achieved,
            hidden_constraint_triggered=already_triggered or trigger_now,
            follow_up_focus=focus,
            session_complete=complete,
        )

    def _heuristic_scaffold(self, text: str, context: dict[str, Any]) -> BilingualScaffoldOutput:
        grammar = context.get("grammar_diagnostic") or {}
        argument = context.get("argument_diagnostic") or {}
        errors = grammar.get("errors") or []
        avg_score = float(context.get("avg_score", 0.65))
        needed = bool(
            context.get("locale") == "ar-EG"
            or context.get("detected_arabic_script")
            or context.get("detected_franco_arab")
            or context.get("learner_hesitant")
            or avg_score < 0.72
            or errors
        )
        if not needed:
            return BilingualScaffoldOutput(needed=False)

        if errors:
            cat = errors[0].get("category", "")
            if cat == "l1_preposition_transfer":
                masri = f"فكرة ممتازة! بس خد بالك من حرف الجر: بدل '{errors[0]['span']}' بنقول '{errors[0]['correction']}'."
            elif cat == "l1_missing_copula":
                masri = "في الإنجليزي لازم نستخدم am / is / are بين الفاعل والصفة. جرّب تعدّل الجملة وتحطها."
            elif cat == "l1_article_overuse":
                masri = "مع الأفكار العامة في الإنجليزي مش بنحط 'the'. شيلها وجرّب تقول الجملة تاني."
            elif cat == "tense_aspect_mismatch":
                masri = "طالما ذكرت وقت في الماضي، خلي الفعل في زمن الماضي كمان."
            elif cat == "code_switching_interference":
                masri = "عادي خالص إن كلمة عربي تطلع وسط الكلام — جرّب تستبدلها بتعبير بسيط بالإنجليزي."
            else:
                masri = f"معنى كلامك واضح! جرّب تصلّح الحتة دي: '{errors[0]['span']}' ← '{errors[0]['correction']}'."
        elif not argument.get("has_explicit_reason"):
            masri = "رأيك واضح — الخطوة الجاية اربطه بالسبب بكلمة because عشان كلامك يبقى أقوى."
        elif not argument.get("has_concrete_example"):
            masri = "ممتاز! زوّد مثال عملي واحد بيبدأ بـ 'For example,' يوضّح فكرتك."
        else:
            masri = "شغل حلو أوي! جرّب تقرأ الجملة المعدّلة بصوت عالي وتركّز على الكلمات المهمة."

        starter = "I'd recommend ... because ..., for example ..."
        if errors:
            starter = str(errors[0].get("correction") or starter)
        elif not argument.get("has_explicit_reason"):
            starter = "I choose this option because ..."
        elif not argument.get("has_concrete_example"):
            starter = "For example, we could ..."

        vocab_bridge = [
            "because = عشان",
            "for example = مثلاً",
            "recommend = أرشّح / أقترح",
        ]
        if errors and errors[0].get("category") == "l1_preposition_transfer":
            vocab_bridge = [
                f"{errors[0]['correction']} (بدل {errors[0]['span']})",
                "depend on = يعتمد على",
                "responsible for = مسؤول عن",
            ]

        return BilingualScaffoldOutput(
            needed=True,
            masri_hint=masri,
            english_starter=starter,
            vocabulary_bridge=vocab_bridge,
        )

    def _heuristic_review(self, context: dict[str, Any]) -> SynthesizedReviewLesson:
        categories: list[str] = list(context.get("target_error_categories") or [])
        chosen = next((c for c in categories if c in ERROR_REVIEW_TEMPLATES), "missing_reason")
        tpl = ERROR_REVIEW_TEMPLATES[chosen]
        return SynthesizedReviewLesson(
            lesson_id=f"synth-{chosen}-{uuid.uuid4().hex[:6]}",
            target_error_categories=categories[:3] if categories else [chosen],
            title=tpl["title"],
            masri_title=tpl["masri_title"],
            pal_id=tpl["pal_id"],
            scenario_context=tpl["scenario_context"],
            model_response=tpl["model_response"],
            prompt=tpl["prompt"],
            masri_hint=tpl["masri_hint"],
            check_question=tpl["check_question"],
            check_options=tpl["check_options"],
            correct_index=tpl["correct_index"],
        )
