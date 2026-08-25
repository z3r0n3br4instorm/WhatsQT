"""
Shared helpers for WhatsQT widgets and services.
"""

import re

# E.164 caps a real phone number at 15 digits. WhatsApp's newer @lid addressing
# and group ids are longer than that, so an over-long all-digit id is never
# something worth showing to a human.
_MAX_PHONE_DIGITS = 15


def safe_extract_user(val) -> str:
    """
    Reduces any WhatsApp id representation (string, serialized id or wid dict)
    down to its bare user part, e.g. '947xxxxxxxx@c.us' -> '947xxxxxxxx'.
    """
    if not val:
        return ""
    if isinstance(val, dict):
        return str(val.get("user") or val.get("_serialized") or "")
    val_str = str(val)
    if "@" in val_str:
        return val_str.split("@")[0]
    return val_str


def is_opaque_id(val) -> bool:
    """
    True when a value is an internal WhatsApp identifier rather than something a
    person would recognise: an @lid address, a group id, or a bare digit string
    too long to be a phone number.

    These are the "random long numbers" that must never reach the UI.
    """
    if not val:
        return False
    raw = str(val).strip()
    if raw.endswith("@lid") or raw.endswith("@g.us") or ":lid" in raw:
        return True
    user = safe_extract_user(raw).split(":")[0]
    return user.isdigit() and len(user) > _MAX_PHONE_DIGITS


def format_phone(val) -> str:
    """'94771234567' -> '+94771234567'. Empty string when there is no number."""
    digits = re.sub(r"\D", "", str(val or ""))
    if not digits or len(digits) > _MAX_PHONE_DIGITS:
        return ""
    return "+" + digits


def clean_name(val) -> str:
    """
    Returns val only if it is a genuinely usable display name. WhatsApp models
    hand back objects and placeholders for unresolved contacts, so anything that
    is not a real string is treated as absent.
    """
    if not isinstance(val, str):
        return ""
    name = val.strip()
    if name.lower() in ("", "unknown", "null", "none"):
        return ""
    # A name that is really just an internal id is no better than no name.
    return "" if is_opaque_id(name) else name


def person_label(name=None, jid=None, phone=None, fallback="Unknown contact") -> str:
    """
    Best human label for a person or chat: saved name, else phone number, else
    an honest placeholder.

    Never returns a raw @lid, group id or other opaque identifier - showing one
    is worse than admitting the contact could not be resolved.
    """
    resolved = clean_name(name)
    # Callers upstream sometimes pass the id through as the name. A 15-digit lid
    # is indistinguishable from a phone number by length, so compare it against
    # the id itself: a "name" that is just the address is not a name.
    if resolved and jid and resolved == safe_extract_user(jid):
        resolved = ""
    if resolved:
        return resolved

    number = format_phone(phone)
    if number:
        return number

    if jid and not is_opaque_id(jid):
        user = safe_extract_user(jid)
        if user:
            return format_phone(user) or user

    return fallback


def display_name(chat) -> str:
    """Best human label for a chat dict."""
    if not isinstance(chat, dict):
        return "Contact"

    is_group = bool(chat.get("isGroup")) or str(chat.get("id") or "").endswith("@g.us")
    return person_label(
        chat.get("name"),
        chat.get("id"),
        None if is_group else chat.get("phoneNumber"),
        fallback="Unknown group" if is_group else "Unknown contact",
    )


def sender_label(msg, fallback="Unknown contact") -> str:
    """
    Best human label for whoever sent a message, from the fields the server
    provides. Used for group author lines, quotes and notifications.
    """
    if not isinstance(msg, dict):
        return fallback
    return person_label(
        msg.get("authorName"),
        msg.get("author") or msg.get("from"),
        msg.get("authorPhone") or msg.get("senderPhone"),
        fallback=fallback,
    )
