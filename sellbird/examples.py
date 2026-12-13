"""Template sample text: a value that is still the example is not real data.

The panel's "Your company" screen shows such a field as "Falta" (missing), and the
mirror of this pattern lives in ``CO_EXAMPLE_RE`` in ``web/app.js``.
"""

import re

EXAMPLE_RE = re.compile(
    r"\[[^\]]+\]|example\.(com|org)|Example Street|yourcompany|^Your (Company|Product)$"
    r"|^Describe what your product|^Starting at \$X|^Benefit \d$", re.I)


def is_example(value) -> bool:
    return bool(EXAMPLE_RE.search(str(value or "").strip()))


def real(value) -> str:
    """The value, or an empty string when it is only the template's sample."""
    text = " ".join(str(value or "").split())
    return "" if is_example(text) else text
