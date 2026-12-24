"""NEXORA CORE: UI Navigation Groups & Page Handler Registry (Cloud Ready)."""
from typing import Any, Callable, Dict, List
import streamlit as st

PageHandler = Callable[[Any, Any], None]


def _render_overview(omni: Any, pid: Any) -> None:
    st.subheader("Overview")
    st.write(f"Active Project: `{pid}`")
    try:
        status = omni.status() if omni is not None else {}
        st.json(status)
    except Exception as exc:
        st.warning(f"Status unavailable: {exc}")


def _render_script_studio(omni: Any, pid: Any) -> None:
    st.subheader("Script & Scene Studio")
    st.text_area("Draft Prompt", height=160, placeholder="Enter scene or script notes...")
    st.caption(f"Project ID: `{pid}`")


def _render_visual_engine(omni: Any, pid: Any) -> None:
    st.subheader("Visual & Panel Engine")
    st.info("Connect your image generation pipeline here to render panels.")
    st.caption(f"Project ID: `{pid}`")


def _render_diagnostics(omni: Any, pid: Any) -> None:
    st.subheader("Workspace Diagnostics")
    st.write({"project_id": pid, "engine_attached": omni is not None})


GROUPS: Dict[str, List[str]] = {
    "Studio": ["Overview", "Script Studio", "Visual Engine"],
    "System": ["Diagnostics"],
}

HANDLERS: Dict[str, PageHandler] = {
    "Overview": _render_overview,
    "Script Studio": _render_script_studio,
    "Visual Engine": _render_visual_engine,
    "Diagnostics": _render_diagnostics,
}
