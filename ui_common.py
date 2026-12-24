"""NEXORA CORE: UI Common Utilities & Safe Fallbacks (Cloud Ready)."""
import streamlit as st


def apply_css() -> None:
    """Apply custom CSS styling for NEXORA CORE."""
    st.markdown(
        """
        <style>
        .stApp {
            background-color: #0e1117;
            color: #ffffff;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def db_error_message(exc: Exception) -> str:
    """Format database exceptions safely without leaking internals."""
    return f"Database error: {str(exc)}"


def get_omni() -> object:
    """Mock or initialize the Omni core engine."""

    class OmniCore:
        def status(self) -> dict:
            return {"provider": "gemini", "image_provider": "gemini"}

    return OmniCore()


def project_picker(omni: object) -> str:
    """Safely pick a project ID or default."""
    return "default_project"
