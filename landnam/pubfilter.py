"""What the public page may show of the beings' words (Óli 29 Dec 2026, after the outside review).

The world itself is never changed: every being's speech, thoughts and memory stay exactly as said, in the database and in
the full record. Only what is published on the page, in moments and on social posts passes through here:

- a model or provider error is not shown as the being's thought ("(model error: ...)" -> "(no answer from its mind)");
- text with slurs or explicit sexual words is withheld whole and marked, never rewritten.

Withheld text keeps its place, so a reader sees that something was left out. The original stays in the record.
"""
import re

MARK = "[withheld from the public page]"
NO_ANSWER = "(no answer from its mind)"

_INFRA = re.compile(r"\((?:model error|provider refused|chronicler silent)[^)]*\)?", re.I)
# Kept short and plain on purpose: severe slurs and explicit sexual words. Word starts, case ignored.
_SEVERE = re.compile(
    r"\b(?:nigg|fagg?ot|kike|spic\b|chink|tranny|retard|wetback|raghead|"
    r"rape|rapist|molest|paedo|pedo|incest|cock\b|cunt|pussy|porn|blowjob|cum\b|dildo|orgasm|genital|penis|vagina)",
    re.I)


def clean(text):
    """One string as the page may show it."""
    if not isinstance(text, str) or not text:
        return text
    if _SEVERE.search(text):
        return MARK
    return _INFRA.sub(NO_ANSWER, text) if "(" in text else text


def scrub(obj, _keys_kept=("name", "model", "mind", "kind", "look", "id")):
    """Every string inside a JSON-like object, except plain identifiers."""
    if isinstance(obj, str):
        return clean(obj)
    if isinstance(obj, (list, tuple)):  # 30 Dec (verification): rows from SQLite are tuples (news, milestones, saga)
        return [scrub(v) for v in obj]
    if isinstance(obj, dict):
        return {k: (v if k in _keys_kept and isinstance(v, str) and not _SEVERE.search(v) else scrub(v))
                for k, v in obj.items()}
    return obj
