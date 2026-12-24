"""NEXORA CORE: Upgraded Streamlit entry point (v2.1 - Cloud Ready).

Features:
- Comprehensive error handling & graceful recovery (no silent crashes).
- Robust EngineState tracking with @st.cache_resource and UTC timestamps.
- Prevents duplicate atexit shutdown hook registration on reinit.
- Categorized configuration reporting (errors, warnings, info).
- Interactive sidebar with dynamic status badges, System Diagnostics panel,
  and one-click Engine Reinitialization.
- Safe grouped navigation and view dispatch with error boundaries.
- Compatible with Python 3.10+ and Streamlit Cloud.

Run with:  streamlit run app.py
"""
import atexit
from dataclasses import dataclass
from datetime import datetime, timezone
import logging
import traceback
from typing import Any, List, Optional, Tuple

import streamlit as st

import config
from logging_config import setup_logging
from ui.common import apply_css, db_error_message, get_omni, project_picker
from ui.registry import GROUPS, HANDLERS

log = logging.getLogger("nexora.app")

# ---------------------------------------------------------------------------
# Page Configuration (Must be the first Streamlit command)
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="NEXORA CORE",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Track already-registered engine IDs so atexit doesn't accumulate duplicates
_REGISTERED_ENGINES: set[int] = set()


# ---------------------------------------------------------------------------
# Data Structures for State & Config Tracking
# ---------------------------------------------------------------------------
@dataclass
class ConfigReport:
    """Holds categorized configuration validation messages."""
    errors: List[str]
    warnings: List[str]
    infos: List[str]

    @property
    def has_errors(self) -> bool:
        return len(self.errors) > 0


@dataclass
class EngineState:
    """Tracks the lifecycle, instance, and errors of the Omni engine."""
    omni: Optional[Any] = None
    error: Optional[str] = None
    trace: Optional[str] = None
    started_at: Optional[str] = None


# ---------------------------------------------------------------------------
# Resource Cleanup & Teardown Helpers
# ---------------------------------------------------------------------------
def _safe_close_engine(omni: Any) -> None:
    """Attempt to cleanly close/shutdown/dispose the engine if supported."""
    if omni is None:
        return
    engine_id = id(omni)
    if engine_id in _REGISTERED_ENGINES:
        _REGISTERED_ENGINES.discard(engine_id)

    for method_name in ("close", "shutdown", "dispose"):
        method = getattr(omni, method_name, None)
        if callable(method):
            try:
                method()
                log.info("Engine resource cleaned up using %s()", method_name)
                return
            except Exception:
                log.exception("Failed during engine %s()", method_name)


def _register_atexit_once(omni: Any) -> None:
    """Register shutdown hook only once per engine instance."""
    engine_id = id(omni)
    if engine_id not in _REGISTERED_ENGINES:
        _REGISTERED_ENGINES.add(engine_id)
        atexit.register(_safe_close_engine, omni)


# ---------------------------------------------------------------------------
# Configuration Validation
# ---------------------------------------------------------------------------
def get_config_report() -> ConfigReport:
    """Run config validation safely and categorize notices."""
    errors: List[str] = []
    warnings: List[str] = []
    infos: List[str] = []
    try:
        notices: List[Tuple[str, str]] = config.validate_config()
        for level, message in notices:
            lvl = (level or "").lower().strip()
            if lvl == "error":
                errors.append(message)
            elif lvl == "warning":
                warnings.append(message)
            else:
                infos.append(message)
    except Exception as exc:
        log.exception("Configuration validation failed")
        errors.append(f"Config validation crashed: {exc}")
    return ConfigReport(errors=errors, warnings=warnings, infos=infos)


def show_config_status(report: ConfigReport) -> None:
    """Display every configuration notice in the sidebar."""
    for msg in report.errors:
        st.sidebar.error(msg)
    for msg in report.warnings:
        st.sidebar.warning(msg)
    for msg in report.infos:
        st.sidebar.info(msg)


# ---------------------------------------------------------------------------
# Engine Initialization (Cached Resource)
# ---------------------------------------------------------------------------
@st.cache_resource(show_spinner="Starting NEXORA CORE engine...")
def _init_engine_cached() -> EngineState:
    """Initialize the Omni engine once and capture diagnostics if it fails."""
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    try:
        omni = get_omni()
        _register_atexit_once(omni)
        log.info("NEXORA engine started successfully at %s", ts)
        return EngineState(omni=omni, started_at=ts)
    except Exception as exc:
        log.exception("NEXORA engine failed to start")
        return EngineState(
            omni=None,
            error=db_error_message(exc),
            trace=traceback.format_exc(),
            started_at=ts,
        )


def reinitialize_engine(state: EngineState) -> None:
    """Cleanly tear down the current engine, clear cache, and rerun."""
    _safe_close_engine(state.omni)
    _init_engine_cached.clear()
    st.rerun()


# ---------------------------------------------------------------------------
# Sidebar Status & Diagnostics UI
# ---------------------------------------------------------------------------
def sidebar_status(state: EngineState, report: ConfigReport) -> None:
    """Render dynamic engine status badge and expandable System Diagnostics."""
    st.sidebar.divider()
    if state.omni is not None:
        try:
            info = state.omni.status() or {}
            provider = info.get("provider", "unknown")
            fallback = info.get("fallback")
            image_provider = info.get("image_provider", "unknown")

            status_text = f"🟢 **Text:** `{provider}`"
            if fallback:
                status_text += f" *(fallback: `{fallback}`)*"
            status_text += f"\n\n🖼️ **Images:** `{image_provider}`"
            st.sidebar.markdown(status_text)
        except Exception as exc:
            log.warning("Could not fetch engine status: %s", exc)
            st.sidebar.warning("🟡 Engine running (status unavailable)")
    else:
        st.sidebar.error("🔴 Engine Offline")

    with st.sidebar.expander("🛠️ System Diagnostics", expanded=False):
        st.caption(f"**Engine Started:** {state.started_at or 'N/A'}")
        st.caption(
            f"**Config Notices:** "
            f"{len(report.errors)} errors · "
            f"{len(report.warnings)} warnings · "
            f"{len(report.infos)} info"
        )
        if state.error:
            st.error(f"Last Error: {state.error}")
            if state.trace:
                st.code(state.trace, language="python")

        if st.button("🔄 Reinitialize Engine", use_container_width=True, key="diag_reinit"):
            reinitialize_engine(state)


# ---------------------------------------------------------------------------
# Safe Navigation & Page Dispatch
# ---------------------------------------------------------------------------
def render_navigation() -> Optional[str]:
    """Render grouped navigation safely and return selected page name."""
    if not GROUPS:
        st.sidebar.warning("No navigation groups configured.")
        return None

    group_names = list(GROUPS.keys())
    group = st.sidebar.selectbox("Area", group_names, key="nav_group")
    pages = GROUPS.get(group, [])
    if not pages:
        st.sidebar.info(f"No pages available in '{group}'.")
        return None

    return st.sidebar.radio("Page", pages, key=f"nav_page_{group}")


def dispatch_page(page: Optional[str], omni: Any, pid: Any) -> None:
    """Safely invoke the selected page handler with an error boundary."""
    if not page:
        st.info("Select a page from the sidebar to begin.")
        return

    handler = HANDLERS.get(page)
    if handler is None:
        st.error(f"Page handler for '{page}' is not registered.")
        return

    try:
        handler(omni, pid)
    except Exception as exc:
        log.exception("Error while rendering page '%s'", page)
        st.error(f"An error occurred on **{page}**: {exc}")
        with st.expander("View Error Details"):
            st.code(traceback.format_exc(), language="python")


# ---------------------------------------------------------------------------
# Main Entry Point
# ---------------------------------------------------------------------------
def main() -> None:
    try:
        setup_logging()
    except Exception:
        logging.basicConfig(level=logging.INFO)
        log.exception("setup_logging() failed; falling back to basicConfig")

    try:
        apply_css()
    except Exception:
        log.exception("Failed to apply custom CSS")

    st.sidebar.title("🎬 NEXORA CORE")

    # 1. Validate & show configuration status
    report = get_config_report()
    show_config_status(report)

    # 2. Load cached engine state
    state = _init_engine_cached()

    if state.omni is None:
        st.error(f"NEXORA could not start: {state.error}")
        st.caption(
            "Check your Streamlit Cloud **Secrets** (API keys), database path, "
            "and required modules, then click **Retry Engine Startup**."
        )
        if st.button("🔄 Retry Engine Startup", type="primary", key="main_retry_engine"):
            reinitialize_engine(state)
        sidebar_status(state, report)
        st.stop()

    # 3. Project picker with error boundary
    try:
        pid = project_picker(state.omni)
    except Exception as exc:
        log.exception("Could not list projects")
        st.error(f"Could not load projects: {db_error_message(exc)}")
        if st.button("🔄 Retry Loading Projects", key="main_retry_projects"):
            st.rerun()
        sidebar_status(state, report)
        st.stop()

    # 4. Navigation & Diagnostics Sidebar
    page = render_navigation()
    sidebar_status(state, report)

    # 5. Dispatch active page safely
    dispatch_page(page, state.omni, pid)


# Streamlit executes the script top-to-bottom on every rerun.
main()
