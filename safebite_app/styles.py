"""Loads the SafeBite stylesheet (styles.css) into the Streamlit page."""

from __future__ import annotations

import base64
import re
from pathlib import Path

import streamlit as st

_HERE = Path(__file__).resolve().parent
_CSS_PATH = _HERE / "styles.css"
_GOOGLE_ICON_PATH = _HERE.parent / "assets" / "google-g.svg"
_WORDMARK_PATH = _HERE.parent / "assets" / "safebite-wordmark.png"


@st.cache_data(show_spinner=False)
def _stylesheet(css_mtime_ns: int) -> str:
    """Return the stylesheet plus the Google icon variable.

    ``css_mtime_ns`` is only a cache key: editing styles.css busts the cache, so style tweaks
    show up on the next rerun without restarting the app.
    """
    icon = base64.b64encode(_GOOGLE_ICON_PATH.read_bytes()).decode("ascii")
    icon_var = f':root {{ --sb-google-icon: url("data:image/svg+xml;base64,{icon}"); }}'
    css = re.sub(r"/\*.*?\*/", "", _CSS_PATH.read_text(encoding="utf-8"), flags=re.DOTALL)
    return re.sub(r"\s+", " ", f"{icon_var}\n{css}").strip()


@st.cache_data(show_spinner=False)
def wordmark_html(width: int) -> str:
    """Return the SafeBite wordmark as an ``<img>``, at most ``width`` pixels wide.

    Don't use ``st.image`` for it: Streamlit rounds image corners by the theme's ``baseRadius``,
    which cuts the leg off the last "R" so the tagline reads "DETECTOP".
    """
    image = base64.b64encode(_WORDMARK_PATH.read_bytes()).decode("ascii")
    return (
        f'<img src="data:image/png;base64,{image}" alt="SafeBite" '
        f'style="display:block;width:min({width}px,100%);height:auto;border-radius:0">'
    )


def inject_styles() -> None:
    """Add the SafeBite stylesheet to the page. Call once, right after ``set_page_config``.

    Uses ``st.markdown`` rather than ``st.html``: in Streamlit 1.67 ``st.html`` sends style-only
    content to an event container that never reaches the page. The empty wrapper this leaves is
    hidden by a rule at the top of styles.css.
    """
    st.markdown(f"<style>{_stylesheet(_CSS_PATH.stat().st_mtime_ns)}</style>", unsafe_allow_html=True)
