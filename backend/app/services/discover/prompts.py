"""'Think about this' prompts for Discover (ADR-008).

Deterministic templates, no LLM. They quote the freshest real headline, paper and the
student's own note when those exist, and rotate daily so the nudge changes each day.
"""

from __future__ import annotations

import zlib
from datetime import date


def topic_label(parts: list[str]) -> str:
    return " and ".join(parts) if len(parts) > 1 else (parts[0] if parts else "this topic")


def make_prompts(
    parts: list[str],
    headline: str | None,
    paper: str | None,
    note_title: str | None,
    today: date,
) -> list[str]:
    label = topic_label(parts)
    fresh = []  # prompts built on something real that just happened
    if headline:
        fresh.append(f"Today's news: “{headline}”. What problem is this really solving, and who would pay for the solution?")
        fresh.append(f"Someone just reported “{headline}”. Would you bet for or against it a year from now? Write down why.")
    if paper:
        fresh.append(f"New research: “{paper}”. Read only the abstract. Which assumption would you test first?")

    personal = []
    if note_title:
        personal.append(f"Your note “{note_title}” connects to {label}. What would you add to it after today's reading?")
    if len(parts) > 1:
        personal.append(
            f"What does {parts[0]} make possible in {parts[1]} that wasn't possible five years ago, and what still can't it do?"
        )

    general = [
        f"If you had one weekend to build something with {label}, what is the smallest version that would still teach you something?",
        f"Find one reason {label} might not work the way people claim. Who loses if it does work?",
        f"Explain {label} to a friend in three sentences. The sentence that was hardest to write is where to start reading.",
    ]

    offset = today.toordinal() + zlib.crc32(label.casefold().encode())
    picked: list[str] = []
    if fresh:
        picked.append(fresh[offset % len(fresh)])
    rest = [p for p in fresh + personal + general if p not in picked]
    start = offset % len(rest)
    for prompt in rest[start:] + rest[:start]:
        if len(picked) == 3:
            break
        picked.append(prompt)
    return picked
