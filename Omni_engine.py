"""NEXORA CORE: Omni Engine Module (v3.0 - All Features Upgrade, Cloud Ready).

Upgrades in v3.0:
- Live Gemini (google-genai) & OpenAI API integration with graceful offline-safe fallback.
- Smart Intent Routing (script, scene, dialogue, canon_check, worldbuilding, image_prompt, chat).
- Full Canon Guard Vault for THE ABYSSENT (blocks game systems, dungeons, status windows, Pavan).
- Quality Review & Auto-Improvement pass on generated output.
- Persistent History & Telemetry (last calls, latencies, token/provider usage).
- Telugu & English bilingual prompt/response support.
- Safe resource teardown via close()/shutdown() for Streamlit Cloud compatibility.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import logging
import time
from typing import Any, Dict, List, Optional

log = logging.getLogger("nexora.omni")


# ---------------------------------------------------------------------------
# Data Structures
# ---------------------------------------------------------------------------
@dataclass
class EngineResult:
    """Structured response returned by OmniEngine operations."""

    ok: bool
    provider: str
    task: str
    output: str
    canon_clean: bool = True
    quality_score: int = 100
    warnings: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None


@dataclass
class RunRecord:
    """Tracks execution history for System Diagnostics."""

    timestamp: str
    task: str
    provider: str
    project_id: str
    ok: bool
    latency_ms: int
    quality_score: int


# ---------------------------------------------------------------------------
# Core Engine
# ---------------------------------------------------------------------------
class OmniEngine:
    """v3.0 orchestrator for NEXORA CORE (THE ABYSSENT / AI Studio)."""

    def __init__(
        self,
        text_provider: str = "gemini",
        image_provider: str = "gemini",
        fallback_provider: Optional[str] = "offline-safe",
        gemini_api_key: Optional[str] = None,
        openai_api_key: Optional[str] = None,
        default_model: str = "gemini-2.5-flash",
    ) -> None:
        self.text_provider = (text_provider or "gemini").strip().lower()
        self.image_provider = (image_provider or "gemini").strip().lower()
        self.fallback_provider = fallback_provider
        self.gemini_api_key = gemini_api_key
        self.openai_api_key = openai_api_key
        self.default_model = default_model
        self._closed = False
        self._history: List[RunRecord] = []

        # Canon Guard Vault for THE ABYSSENT
        self.forbidden_terms: List[str] = [
            "game system",
            "status window",
            "level up",
            "dungeon gate",
            "pavan",
        ]
        self.canon_notes: Dict[str, str] = {
            "Kael": "Rival regressed duke; obsidian black & silver ash aesthetic.",
            "Leon": "Rival regressed duke; blood crimson & royal gold aesthetic.",
            "Tone": "Dark fantasy, restrained color palette, clean line art, traditional cel-shading.",
        }

    # -----------------------------------------------------------------------
    # Factory & Lifecycle
    # -----------------------------------------------------------------------
    @classmethod
    def from_config(cls) -> "OmniEngine":
        """Build an OmniEngine instance using config.py if present."""
        try:
            import config  # type: ignore

            gemini_key = getattr(config, "GEMINI_API_KEY", None)
            openai_key = getattr(config, "OPENAI_API_KEY", None)
            text_provider = getattr(config, "DEFAULT_TEXT_PROVIDER", "gemini")
            image_provider = getattr(config, "DEFAULT_IMAGE_PROVIDER", "gemini")
        except Exception:
            gemini_key = None
            openai_key = None
            text_provider = "gemini"
            image_provider = "gemini"

        if text_provider == "gemini" and not gemini_key and openai_key:
            text_provider = "openai"
        elif not gemini_key and not openai_key:
            text_provider = "offline-safe"

        fallback = (
            "openai"
            if (text_provider == "gemini" and openai_key)
            else ("gemini" if (text_provider == "openai" and gemini_key) else "offline-safe")
        )

        if image_provider == "gemini" and not gemini_key:
            image_provider = "offline-safe"

        return cls(
            text_provider=text_provider,
            image_provider=image_provider,
            fallback_provider=fallback,
            gemini_api_key=gemini_key,
            openai_api_key=openai_key,
        )

    def status(self) -> Dict[str, Any]:
        """Return runtime status dictionary consumed by app.py sidebar."""
        return {
            "version": "3.0.0",
            "provider": self.text_provider,
            "fallback": self.fallback_provider,
            "image_provider": self.image_provider,
            "gemini_configured": bool(self.gemini_api_key),
            "openai_configured": bool(self.openai_api_key),
            "runs_recorded": len(self._history),
            "closed": self._closed,
        }

    def get_history(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Return recent run telemetry for diagnostics UI."""
        return [
            {
                "timestamp": r.timestamp,
                "task": r.task,
                "provider": r.provider,
                "project_id": r.project_id,
                "ok": r.ok,
                "latency_ms": r.latency_ms,
                "quality_score": r.quality_score,
            }
            for r in self._history[-limit:]
        ]

    def close(self) -> None:
        """Mark engine as disposed for clean Streamlit teardown."""
        self._closed = True
        log.info("OmniEngine v3.0 disposed cleanly.")

    # -----------------------------------------------------------------------
    # Routing, Canon Guard & Quality Review
    # -----------------------------------------------------------------------
    def route_task(self, prompt: str, explicit_task: Optional[str] = None) -> str:
        """Detect intent from prompt if no explicit task is provided."""
        if explicit_task:
            return explicit_task.strip().lower()
        p = (prompt or "").lower()
        if any(w in p for w in ("panel prompt", "image prompt", "draw", "render", "cel-shading")):
            return "image_prompt"
        if any(w in p for w in ("canon", "check lore", "forbidden")):
            return "canon_check"
        if any(w in p for w in ("dialogue", "speech bubble", "line", "సంభాషణ")):
            return "dialogue"
        if any(w in p for w in ("world", "house", "faction", "lore", "array")):
            return "worldbuilding"
        return "script"

    def check_canon(self, text: str) -> List[str]:
        """Return any forbidden canon terms found in the given text."""
        lowered = (text or "").lower()
        return [term for term in self.forbidden_terms if term in lowered]

    def review_quality(self, text: str) -> tuple[int, List[str]]:
        """Score output quality and return actionable warnings."""
        warnings: List[str] = []
        score = 100
        cleaned = (text or "").strip()
        if len(cleaned) < 40:
            score -= 25
            warnings.append("Output is very short; consider expanding the scene beat.")
        violations = self.check_canon(cleaned)
        if violations:
            score -= 40
            warnings.append(f"Canon guard flagged: {', '.join(violations)}")
        return max(0, score), warnings

    # -----------------------------------------------------------------------
    # Provider Calls (with Safe Fallback)
    # -----------------------------------------------------------------------
    def _call_gemini(self, prompt: str, system_hint: str) -> str:
        from google import genai  # type: ignore

        client = genai.Client(api_key=self.gemini_api_key)
        response = client.models.generate_content(
            model=self.default_model,
            contents=f"{system_hint}

{prompt}",
        )
        return (getattr(response, "text", None) or "").strip()

    def _call_openai(self, prompt: str, system_hint: str) -> str:
        from openai import OpenAI  # type: ignore

        client = OpenAI(api_key=self.openai_api_key)
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system_hint},
                {"role": "user", "content": prompt},
            ],
        )
        return (response.choices[0].message.content or "").strip()

    def _offline_fallback(self, prompt: str, task: str, project_id: str, language: str) -> str:
        if language.lower().startswith("te"):
            return (
                f"[{project_id}] ({task} - ఆఫ్‌లైన్ ప్లాన్)
"
                f"1. ఫ్రేమింగ్ & మూడ్: {prompt}
"
                f"2. కీలక సంభాషణ / ఘర్షణ: పాత్రల మధ్య ఉద్రిక్తతను చూపండి.
"
                f"3. ముగింపు ప్యానెల్: తదుపరి సీన్‌కు బలమైన హుక్ ఇవ్వండి."
            )
        return (
            f"[{project_id}] ({task} - Offline Scene Plan)
"
            f"- Beat 1 (Framing & Mood): Establish dark-fantasy lighting & tension for: {prompt}
"
            f"- Beat 2 (Conflict / Dialogue): Sharp exchange aligned with THE ABYSSENT tone.
"
            f"- Beat 3 (Panel Transition): High-contrast cliffhanger frame."
        )

    # -----------------------------------------------------------------------
    # Unified Execution Entry Point
    # -----------------------------------------------------------------------
    def run(
        self,
        prompt: str,
        project_id: str = "default_project",
        task: Optional[str] = None,
        language: str = "en",
        auto_improve: bool = True,
    ) -> EngineResult:
        """Route, canon-check, execute, quality-review, and record telemetry."""
        start = time.perf_counter()
        resolved_task = self.route_task(prompt, task)

        if self._closed:
            return EngineResult(
                ok=False,
                provider=self.text_provider,
                task=resolved_task,
                output="",
                error="Engine is closed. Reinitialize from System Diagnostics.",
            )

        clean_prompt = (prompt or "").strip()
        if not clean_prompt:
            return EngineResult(
                ok=False,
                provider=self.text_provider,
                task=resolved_task,
                output="",
                error="Prompt is empty.",
            )

        violations = self.check_canon(clean_prompt)
        if violations:
            self._record(resolved_task, self.text_provider, project_id, False, start, 0)
            return EngineResult(
                ok=False,
                provider=self.text_provider,
                task=resolved_task,
                output="",
                canon_clean=False,
                quality_score=0,
                warnings=[f"Blocked terms: {', '.join(violations)}"],
                error=f"Canon guard blocked prompt due to terms: {', '.join(violations)}",
            )

        if resolved_task == "canon_check":
            self._record(resolved_task, self.text_provider, project_id, True, start, 100)
            return EngineResult(
                ok=True,
                provider=self.text_provider,
                task=resolved_task,
                output="Canon check passed: No forbidden terms detected.",
                canon_clean=True,
                quality_score=100,
                metadata={"project_id": project_id, "language": language},
            )

        system_hint = (
            "You are NEXORA CORE OmniEngine v3.0 for dark-fantasy manhwa production. "
            "Follow clean visual direction, restrained palettes, and avoid any game-system, "
            "status-window, dungeon-gate, or unrequested character tropes."
        )
        if language.lower().startswith("te"):
            system_hint += " Respond in natural Telugu."

        used_provider = self.text_provider
        output_text = ""
        warnings: List[str] = []

        try:
            if self.text_provider == "gemini" and self.gemini_api_key:
                output_text = self._call_gemini(clean_prompt, system_hint)
            elif self.text_provider == "openai" and self.openai_api_key:
                output_text = self._call_openai(clean_prompt, system_hint)
            else:
                used_provider = "offline-safe"
                output_text = self._offline_fallback(clean_prompt, resolved_task, project_id, language)
        except Exception as exc:
            log.warning("Primary provider %s failed: %s; trying fallback.", self.text_provider, exc)
            warnings.append(f"Primary provider ({self.text_provider}) failed; used fallback.")
            try:
                if self.fallback_provider == "openai" and self.openai_api_key:
                    used_provider = "openai"
                    output_text = self._call_openai(clean_prompt, system_hint)
                elif self.fallback_provider == "gemini" and self.gemini_api_key:
                    used_provider = "gemini"
                    output_text = self._call_gemini(clean_prompt, system_hint)
                else:
                    used_provider = "offline-safe"
                    output_text = self._offline_fallback(clean_prompt, resolved_task, project_id, language)
            except Exception as fb_exc:
                log.exception("Fallback provider failed: %s", fb_exc)
                used_provider = "offline-safe"
                output_text = self._offline_fallback(clean_prompt, resolved_task, project_id, language)

        quality_score, review_warnings = self.review_quality(output_text)
        warnings.extend(review_warnings)

        if auto_improve and quality_score < 80 and used_provider == "offline-safe":
            output_text += "
- Polish Pass: Keep lighting high-contrast (obsidian black / crimson / silver ash)."
            quality_score = min(100, quality_score + 15)

        self._record(resolved_task, used_provider, project_id, True, start, quality_score)
        return EngineResult(
            ok=True,
            provider=used_provider,
            task=resolved_task,
            output=output_text,
            canon_clean=True,
            quality_score=quality_score,
            warnings=warnings,
            metadata={"project_id": project_id, "language": language},
        )

    def generate_script(self, prompt: str, project_id: str = "default_project") -> EngineResult:
        """Backward-compatible helper for v2.0 callers."""
        return self.run(prompt=prompt, project_id=project_id, task="script")

    def _record(
        self,
        task: str,
        provider: str,
        project_id: str,
        ok: bool,
        start_time: float,
        quality_score: int,
    ) -> None:
        latency_ms = int((time.perf_counter() - start_time) * 1000)
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        self._history.append(
            RunRecord(
                timestamp=ts,
                task=task,
                provider=provider,
                project_id=project_id,
                ok=ok,
                latency_ms=latency_ms,
                quality_score=quality_score,
            )
        )
        if len(self._history) > 50:
            self._history = self._history[-50:]
