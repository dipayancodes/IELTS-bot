"""Strict permission model: who can see and who can write where."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import discord

from .layout import Chan

M = ("Administrator", "Community Manager")
ACAD = M + ("Academic Director", "Teaching Staff", "Content Team")
EVT = M + ("Events Team",)
MODS = M + ("Moderation Team",)
STAFF = M + ("Staff",)
BOTS_AM = ("Admin Bots", "Moderation Bots")
BOTS_ALL = BOTS_AM + ("Utility Bots",)


@dataclass
class Pol:
    view: tuple | None = None          # None = every verified member can see it
    everyone: bool = False             # visible even to unverified people (welcome area)
    readonly: bool = False             # default for text/forum channels in the category
    writers: tuple = ACAD + BOTS_ALL   # who may post where members can't
    ro: frozenset = frozenset()        # read-only channels (when category is open)
    rw: frozenset = frozenset()        # open channels (when category is read-only)
    only: dict = field(default_factory=dict)   # channel key -> exact roles allowed to see it
    lock: tuple = ()                   # voice channel key prefixes members can't join
    connect: tuple = ()                # roles that may join locked voice channels


def S(*keys: str) -> frozenset:
    return frozenset(keys)


_BAND = lambda tb: (tb, *STAFF)  # noqa: E731

POLICIES: dict[str, Pol] = {
    # ── public ─────────────────────────────────────────────
    "welcome": Pol(everyone=True, readonly=True, writers=M + BOTS_AM),
    "announcements": Pol(readonly=True, writers=M + ("Academic Director", "Head Teacher", "Content Lead",
                                                      "Events Manager", "Head Moderator") + BOTS_AM),
    "server info": Pol(readonly=True, writers=M + BOTS_AM),
    "community": Pol(),
    "lounges": Pol(),
    "student showcase": Pol(ro=S("student-of-the-week", "graduates")),
    "ielts hub": Pol(readonly=True, rw=S("band-score-calculator")),
    "test types and registration": Pol(readonly=True),
    "listening": Pol(ro=S("listening-lessons", "section-1-forms", "section-2-maps",
                          "section-3-discussions", "section-4-lectures", "listening-tips")),
    "reading": Pol(ro=S("reading-lessons", "question-types", "true-false-not-given",
                        "matching-headings", "summary-completion", "reading-tips")),
    "writing": Pol(ro=S("writing-lessons", "task-1-academic", "charts-and-graphs", "maps-and-processes",
                        "task-1-general", "task-2-essays", "essay-ideas", "essay-structure",
                        "model-answers", "linking-words")),
    "speaking": Pol(ro=S("speaking-lessons", "part-1-questions", "part-2-cue-cards", "part-3-discussion",
                         "cue-card-of-the-day", "fluency-and-coherence", "lexical-resource")),
    "cambridge practice": Pol(ro=S("cambridge-guide", "answer-keys")),
    "daily practice": Pol(ro=S("daily-practice-hub", "daily-listening-task", "daily-reading-task",
                               "daily-writing-task", "daily-speaking-task", "daily-vocabulary", "streaks")),
    "vocabulary": Pol(ro=S("word-of-the-day")),
    "grammar": Pol(ro=S("grammar-lessons")),
    "english learning": Pol(ro=S("english-daily")),
    "classrooms": Pol(ro=S("class-timetable", "class-notes", "recordings", "homework-results")),
    "mock tests": Pol(ro=S("mock-test-schedule", "mock-test-instructions", "mock-test-resources",
                           "mock-test-results"),
                      writers=ACAD + ("Writing Examiner", "Speaking Examiner") + BOTS_ALL,
                      lock=("speaking-test-room",), connect=M + ("Teaching Staff", "Speaking Examiner")),
    "progress and tracking": Pol(),
    "resource library": Pol(readonly=True),
    "study rooms": Pol(),
    "study groups": Pol(only={
        "band-5-group": _BAND("Target Band 5-5.5"), "band-5-voice": _BAND("Target Band 5-5.5"),
        "band-6-group": _BAND("Target Band 6-6.5"), "band-6-voice": _BAND("Target Band 6-6.5"),
        "band-7-group": _BAND("Target Band 7-7.5"), "band-7-voice": _BAND("Target Band 7-7.5"),
        "band-8-group": _BAND("Target Band 8+"),    "band-8-voice": _BAND("Target Band 8+"),
    }),
    "after ielts": Pol(),
    "events and challenges": Pol(ro=S("weekly-challenge", "leaderboard", "giveaways", "event-calendar"),
                                 writers=EVT + BOTS_ALL),
    "levels and rewards": Pol(readonly=True, writers=EVT + BOTS_ALL),
    "support": Pol(ro=S("help-desk", "report-issue", "ban-appeals", "partnerships"),
                   writers=MODS + ("Support Team",) + BOTS_ALL),
    "join the team": Pol(readonly=True, writers=M + BOTS_ALL),
    "premium": Pol(view=("Premium Member", "Academic Director", "Teaching Staff") + M,
                   ro=S("premium-announcements")),
    # ── private ────────────────────────────────────────────
    "teachers": Pol(view=M + ("Academic Director", "Teaching Staff"), ro=S("teacher-announcements"),
                    writers=M + ("Academic Director", "Head Teacher")),
    "helpers and mentors": Pol(view=M + ("Academic Director", "Moderation Team", "Helper", "Trial Helper",
                                         "Mentor", "Support Team"),
                               ro=S("helper-announcements"), writers=MODS),
    "content team": Pol(view=M + ("Academic Director", "Content Team")),
    "events team": Pol(view=EVT),
    "marketing and growth": Pol(view=M + ("Marketing Manager", "Social Media Manager", "Partnership Manager")),
    "moderation": Pol(view=MODS + BOTS_AM, ro=S("mod-announcements"), writers=M + ("Head Moderator",),
                      only={k: M + ("Head Moderator", "Senior Moderator")
                            for k in ("punishment-discussion", "watchlist")}),
    "administration": Pol(view=M, ro=S("staff-announcements", "staff-polls", "policies"), writers=M,
                          only={k: STAFF for k in ("staff-announcements", "staff-polls", "policies", "staff-meeting")}),
    "development": Pol(view=M + ("Developer", "Bot Manager") + BOTS_ALL),
    "tickets": Pol(view=MODS + ("Support Team",) + BOTS_AM, readonly=True, writers=BOTS_AM),
    "logs": Pol(view=MODS + BOTS_AM, readonly=True, writers=BOTS_AM,
                only={"homework-log": MODS + ("Teaching Staff",) + BOTS_AM,
                      "mock-test-log": MODS + ("Teaching Staff",) + BOTS_AM,
                      "attendance-log": MODS + ("Teaching Staff",) + BOTS_AM,
                      "level-log": MODS + BOTS_ALL}),
    "archive": Pol(view=STAFF, readonly=True, writers=()),
}

# Read-only channels where the bot opens a thread under each post: members may reply inside those threads.
THREAD_REPLY = {"daily-writing-task", "daily-writing-prompt", "daily-speaking-task", "cue-card-of-the-day", "word-of-the-day",
                "daily-vocabulary", "daily-listening-task", "daily-listening", "daily-reading-task", "daily-passage",
                "vocabulary-quizzes", "grammar-quizzes", "daily-answers", "weekly-challenge", "english-games"}

_RO_DENY = dict(send_messages=False, send_messages_in_threads=False,
                create_public_threads=False, create_private_threads=False)
_MUTED = dict(_RO_DENY, add_reactions=False, speak=False, request_to_speak=False, send_voice_messages=False)
_WRITE = dict(send_messages=True, send_messages_in_threads=True, create_public_threads=True)
_BASE_ROLES = {"Member", "Muted", "Restricted", "Under Review", "Unverified"}


def required_roles() -> set[str]:
    names = set(_BASE_ROLES)
    for p in POLICIES.values():
        names |= set(p.view or ()) | set(p.writers) | set(p.connect)
        for v in p.only.values():
            names |= set(v)
    return names


def _set(o: discord.PermissionOverwrite, **kw: bool) -> None:
    o.update(**{k: v for k, v in kw.items() if k in discord.Permissions.VALID_FLAGS})


def is_readonly(pol: Pol, chan: Chan) -> bool:
    if chan.key in pol.ro:
        return True
    return pol.readonly and chan.key not in pol.rw


def overwrites_for(pol: Pol, everyone: Any, roles: dict[str, Any],
                   chan: Chan | None = None) -> dict[Any, discord.PermissionOverwrite]:
    """Permission overwrites for a category (chan=None) or a channel inside it."""
    ow: dict[Any, discord.PermissionOverwrite] = {}

    def o(target: Any) -> discord.PermissionOverwrite:
        return ow.setdefault(target, discord.PermissionOverwrite())

    # Punishment roles are enforced everywhere. Explicit allows for them are never granted
    # below, so these denies cannot be overridden by another role's allow.
    _set(o(roles["Muted"]), **_MUTED)
    _set(o(roles["Restricted"]), attach_files=False, embed_links=False)
    if not pol.everyone:
        for name in ("Unverified", "Under Review"):
            _set(o(roles[name]), view_channel=False)

    # Visibility
    view = pol.only.get(chan.key, pol.view) if chan else pol.view
    if pol.everyone:
        _set(o(everyone), view_channel=True, read_message_history=True)
    elif view is not None:
        _set(o(everyone), view_channel=False)
        for name in view:
            _set(o(roles[name]), view_channel=True, read_message_history=True)

    kind = chan.kind if chan else "text"
    readonly = is_readonly(pol, chan) if chan else pol.readonly

    # Read-only text / forum channels: only writers (and bots that can see the channel) post.
    if readonly and kind in ("text", "forum"):
        _set(o(everyone), **_RO_DENY)
        if chan and chan.key in THREAD_REPLY:
            _set(o(everyone), send_messages_in_threads=True)
        bots_in_view = tuple(n for n in (view or ()) if n in BOTS_ALL)
        for name in dict.fromkeys(pol.writers + bots_in_view):
            _set(o(roles[name]), **_WRITE)

    # Stage channels: members are the audience, writers are the speakers.
    if kind == "stage":
        _set(o(everyone), speak=False)
        for name in pol.writers:
            if name not in BOTS_ALL:
                _set(o(roles[name]), speak=True, mute_members=True, move_members=True)

    # Locked voice rooms (speaking tests): examiners move candidates in.
    if kind == "voice" and chan and any(chan.key.startswith(p) for p in pol.lock):
        _set(o(everyone), connect=False)
        for name in pol.connect:
            _set(o(roles[name]), connect=True, speak=True)

    return ow
