"""
Console looks: colors and bars, only on a real terminal (and never with NO_COLOR).
Logs and pipes get plain text.
"""

import os
import re
import sys
from platform import system

BOLD, DIM = '1', '2'
RED, GREEN, YELLOW, CYAN = '31', '32', '33', '36'

_ANSI = re.compile(r'\x1b\[[0-9;]*m')
_enabled = None


def enabled() -> bool:
    "True when the console understands colors"
    global _enabled
    if _enabled is None:
        out = sys.__stdout__
        _enabled = bool(out and hasattr(out, 'isatty') and out.isatty()) and not os.getenv('NO_COLOR')
        if _enabled and system() == 'Windows':
            os.system('')  # turns on ANSI sequences in the classic console
    return _enabled


def c(text: str, *codes: str) -> str:
    "Color `text` with ANSI `codes` when the console supports it"
    return f'\x1b[{";".join(codes)}m{text}\x1b[0m' if codes and enabled() else text


def strip(text: str) -> str:
    "Remove colors (for log files)"
    return _ANSI.sub('', text)


def bar(done: float, total: float, width: int = 24) -> str:
    "A progress bar with its percentage"
    frac = max(0.0, min(1.0, done / total)) if total else 0.0
    n = int(round(width * frac))
    if enabled():
        return c('█' * n, GREEN) + c('░' * (width - n), DIM) + f' {frac * 100:3.0f}%'
    return '[' + '#' * n + '-' * (width - n) + f'] {frac * 100:3.0f}%'


def tqdm_colour() -> dict:
    "Extra tqdm arguments: a green bar on a color console"
    return {'colour': 'green'} if enabled() else {}


_RULES = (
    (re.compile(r'^(\s*)(\[\+\])'), (CYAN, BOLD)),
    (re.compile(r'^(\s*)(\[[!~]\]|!)'), (YELLOW, BOLD)),
)


def colorize(text: str) -> str:
    """Color the markers of launcher messages: [+] steps in cyan, warnings in yellow,
    lines saying a mod FAILED in red"""
    if not enabled() or '\x1b[' in text:
        return text
    lead = len(text) - len(text.lstrip('\r\n'))
    head, body = text[:lead], text[lead:]
    if 'FAILED' in body or body.lstrip().startswith(('Error', 'Traceback')):
        return head + c(body, RED, BOLD)
    for rx, codes in _RULES:
        m = rx.match(body)
        if m:
            return head + m.group(1) + c(m.group(2), *codes) + body[m.end():]
    return text
