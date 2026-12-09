"""Small visual pieces shared by the pages (their look is in style.css).

Job ads and LLM answers are external text, so everything is escaped before it goes into HTML.
"""

from html import escape
from pathlib import Path

import streamlit as st

STYLE = Path(__file__).with_name("style.css")


def load_style() -> None:
    st.html(STYLE)


def hero(title: str, subtitle: str = "") -> None:
    st.html(f'<div class="hero"><h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>')


def card(key: str):
    """A rounded card. `key` must be unique on the page."""
    return st.container(key=f"card-{key}")


def job_header(eyebrow: str, title: str, company: str, score: float) -> None:
    st.html(f'<div class="job"><div><div class="eyebrow">{escape(eyebrow)}</div><h3>{escape(title)}</h3>'
            f'<div class="company">{escape(company)}</div></div>'
            f'<div class="ring" style="--score:{score:.0f}" title="Pontuação"><b>{score:.0f}</b></div></div>')


def tiles(items: list[tuple[str, str]]) -> None:
    """Big numbers: [(number, label), ...]"""
    st.html('<div class="tiles">' + "".join(
        f'<div class="tile"><b>{escape(str(number))}</b><span>{escape(label)}</span></div>'
        for number, label in items) + "</div>")


def statement(text: str) -> None:
    st.html(f'<div class="statement">{escape(text)}</div>')


def note(text: str) -> None:
    st.html(f'<div class="note">{escape(text)}</div>')


def bubble(text: str, mine: bool = False) -> None:
    st.html(f'<div class="bubble {"me" if mine else "them"}">{escape(text)}</div>')
