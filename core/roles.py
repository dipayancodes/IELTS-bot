"""Role blueprint: names, colours, hoisting and (strict) permissions."""
from __future__ import annotations

from dataclasses import dataclass

import discord

DIVIDERS = True  # create "━━ STAFF ━━" style separator roles (no permissions)


def perms(*names: str) -> discord.Permissions:
    valid = discord.Permissions.VALID_FLAGS
    return discord.Permissions(**{n: True for n in names if n in valid})


# Everything an ordinary verified member is allowed to do. Nothing more.
BASE = (
    "view_channel", "send_messages", "send_messages_in_threads", "embed_links",
    "attach_files", "add_reactions", "read_message_history", "use_application_commands",
    "connect", "speak", "stream", "use_voice_activation", "request_to_speak", "change_nickname",
)

_EMOJI = ("use_external_emojis", "use_external_stickers")
_VOICE_MOD = ("mute_members", "move_members", "priority_speaker")

CM = ("manage_channels", "manage_roles", "manage_guild", "manage_messages", "manage_threads",
      "manage_nicknames", "kick_members", "ban_members", "moderate_members", "view_audit_log",
      "manage_events", "create_events", "manage_webhooks", "mention_everyone",
      "create_instant_invite", "view_guild_insights", "manage_expressions", "create_expressions",
      "deafen_members", *_VOICE_MOD, *_EMOJI)
AD = ("manage_messages", "manage_threads", "mention_everyone", "manage_events", "create_events",
      *_VOICE_MOD, "use_external_emojis")
HEAD_MOD = ("kick_members", "ban_members", "moderate_members", "manage_messages", "manage_threads",
            "manage_nicknames", "deafen_members", "view_audit_log", "mention_everyone", *_VOICE_MOD)
SR_MOD = ("kick_members", "ban_members", "moderate_members", "manage_messages", "manage_threads",
          "manage_nicknames", "deafen_members", "view_audit_log", "mute_members", "move_members")
MOD = ("kick_members", "moderate_members", "manage_messages", "manage_threads",
       "manage_nicknames", "mute_members", "move_members")
TRIAL_MOD = ("moderate_members", "manage_messages")
HEAD_T = ("manage_messages", "manage_threads", "mention_everyone", "create_events", "manage_events",
          *_VOICE_MOD)
SR_INS = ("manage_messages", "manage_threads", "create_events", *_VOICE_MOD)
INS = ("manage_threads", *_VOICE_MOD)
TRAINEE = ("mute_members", "create_public_threads")
CONTENT_LEAD = ("manage_messages", "manage_threads", "manage_webhooks", *_EMOJI)
EVENTS_MGR = ("manage_events", "create_events", "mention_everyone", "manage_messages",
              "manage_threads", *_VOICE_MOD)
EVENTS_HOST = ("create_events", *_VOICE_MOD)

ADMIN_BOTS = (*BASE, "manage_channels", "manage_roles", "manage_messages", "manage_threads",
              "manage_nicknames", "kick_members", "ban_members", "moderate_members",
              "view_audit_log", "manage_webhooks", "manage_events", "mention_everyone",
              "create_instant_invite", "manage_expressions", "deafen_members", *_VOICE_MOD, *_EMOJI)
MOD_BOTS = (*BASE, "manage_messages", "manage_threads", "manage_nicknames", "manage_roles",
            "kick_members", "ban_members", "moderate_members", "view_audit_log", *_EMOJI)
UTIL_BOTS = (*BASE, *_EMOJI)

# (section title, [(role name, colour, hoisted, permissions)])
SECTIONS: list[tuple[str, list[tuple]]] = [
    ("STAFF", [
        ("Administrator",       0xE74C3C, True, ("administrator",)),
        ("Community Manager",   0xFF7A45, True, CM),
        ("Academic Director",   0xFFB020, True, AD),
        ("Head Moderator",      0x2563EB, True, HEAD_MOD),
        ("Senior Moderator",    0x3B82F6, True, SR_MOD),
        ("Moderator",           0x60A5FA, True, MOD),
        ("Trial Moderator",     0x93C5FD, True, TRIAL_MOD),
        ("Head Teacher",        0x15803D, True, HEAD_T),
        ("Senior Instructor",   0x22C55E, True, SR_INS),
        ("Instructor",          0x4ADE80, True, INS),
        ("Trainee Instructor",  0x86EFAC, True, TRAINEE),
        ("Writing Examiner",    0x0D9488, True, ("manage_threads", "use_external_emojis")),
        ("Speaking Examiner",   0x14B8A6, True, _VOICE_MOD),
        ("Listening Specialist", 0x2DD4BF, True, ("manage_threads",)),
        ("Reading Specialist",  0x5EEAD4, True, ("manage_threads",)),
        ("Mentor",              0xF59E0B, True, ("create_public_threads",)),
        ("Helper",              0xFACC15, True, ("create_public_threads", "manage_threads")),
        ("Trial Helper",        0xFDE68A, True, ("create_public_threads",)),
        ("Support Team",        0xFB923C, True, ("create_public_threads", "create_private_threads",
                                                 "manage_threads", "manage_messages")),
        ("Content Lead",        0x7C3AED, True, CONTENT_LEAD),
        ("Content Creator",     0xA78BFA, True, _EMOJI),
        ("Graphic Designer",    0xC084FC, True, (*_EMOJI, "create_expressions")),
        ("Video Editor",        0xD8B4FE, True, _EMOJI),
        ("Events Manager",      0xDB2777, True, EVENTS_MGR),
        ("Events Host",         0xF472B6, True, EVENTS_HOST),
        ("Marketing Manager",   0x0891B2, True, ("create_instant_invite", "view_guild_insights", "manage_webhooks")),
        ("Social Media Manager", 0x22D3EE, True, ("create_instant_invite", "manage_webhooks")),
        ("Partnership Manager", 0x67E8F9, True, ("create_instant_invite",)),
        ("Developer",           0x475569, True, ("manage_webhooks", "view_audit_log", "use_external_emojis")),
        ("Bot Manager",         0x94A3B8, True, ("manage_webhooks", "view_audit_log")),
    ]),
    ("STAFF ACCESS GROUPS", [(n, 0, False, ()) for n in
        ("Staff", "Teaching Staff", "Moderation Team", "Content Team", "Events Team")]),
    ("BOTS", [
        ("Admin Bots",      0x5865F2, True, ADMIN_BOTS),
        ("Moderation Bots", 0x4752C4, True, MOD_BOTS),
        ("Utility Bots",    0x7983F5, True, UTIL_BOTS),
    ]),
    ("RECOGNITION", [
        ("Premium Member",      0xF1C40F, True,  _EMOJI),
        ("Server Booster",      0xF47FFF, True,  _EMOJI),
        ("Partner Representative", 0x57F287, False, ()),
        ("Top Contributor",     0xE67E22, False, ()),
        ("Student of the Week", 0x2ECC71, False, ()),
        ("Event Winner",        0xE91E63, False, ()),
        ("Band 9 Achiever",     0xFFD700, False, ()),
        ("Band 8+ Achiever",    0xC9D1D9, False, ()),
        ("Band 7+ Achiever",    0xCD7F32, False, ()),
        ("Band 6+ Achiever",    0x8B5E3C, False, ()),
    ]),
    ("MEMBER RANKS", [
        ("Distinguished Scholar", 0xF59E0B, False, ()),
        ("Advanced Scholar",    0xA855F7, False, ()),
        ("Scholar",             0x818CF8, False, ()),
        ("Dedicated Learner",   0x38BDF8, False, ()),
        ("Active Learner",      0x34D399, False, ()),
        ("Learner",             0x6EE7B7, False, ()),
        ("Newcomer",            0x9CA3AF, False, ()),
    ]),
    ("MEMBER", [("Member", 0, False, BASE)]),
    ("TARGET BAND", [(n, 0, False, ()) for n in
        ("Target Band 5-5.5", "Target Band 6-6.5", "Target Band 7-7.5", "Target Band 8+")]),
    ("TEST TYPE", [(n, 0, False, ()) for n in ("Academic", "General Training", "Not Sure Yet")]),
    ("EXAM TIMING", [(n, 0, False, ()) for n in
        ("Test Within 1 Month", "Test Within 3 Months", "Test Within 6 Months", "No Date Yet", "Test Completed")]),
    ("SKILL FOCUS", [(n, 0, False, ()) for n in
        ("Focus: Listening", "Focus: Reading", "Focus: Writing", "Focus: Speaking")]),
    ("ENGLISH LEVEL", [(n, 0, False, ()) for n in
        ("Beginner (A1-A2)", "Intermediate (B1-B2)", "Advanced (C1-C2)")]),
    ("PURPOSE", [(n, 0, False, ()) for n in ("Study Abroad", "Immigration", "Career", "Scholarship")]),
    ("REGION", [(n, 0, False, ()) for n in
        ("South Asia", "East Asia", "Southeast Asia", "Middle East", "Africa", "Europe", "Americas", "Oceania")]),
    ("NOTIFICATIONS", [(n, 0, False, ()) for n in
        ("Announcements Ping", "Class Alerts", "Daily Practice", "Mock Tests", "Events",
         "Giveaways", "IELTS News", "Study Buddy Requests")]),
    ("RESTRICTIONS", [
        ("Unverified",   0x6B7280, False, ()),   # sees only the welcome area
        ("Muted",        0x4B5563, False, ()),
        ("Restricted",   0x9A3412, False, ()),   # no media or links
        ("Under Review", 0xB45309, False, ()),   # temporary quarantine
    ]),
]


@dataclass(frozen=True)
class RoleSpec:
    name: str
    color: int
    hoist: bool
    permissions: discord.Permissions
    divider: bool = False


def divider_name(title: str) -> str:
    return f"━━ {title} ━━"


def all_specs() -> list[RoleSpec]:
    """Every role in display order (top of the role list first)."""
    out: list[RoleSpec] = []
    for title, roles in SECTIONS:
        if DIVIDERS:
            out.append(RoleSpec(divider_name(title), 0, False, discord.Permissions.none(), True))
        out += [RoleSpec(n, c, h, perms(*p)) for n, c, h, p in roles]
    return out
