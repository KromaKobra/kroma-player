"""How much slower than a desk a time limit should expect this machine to be.

The limits in the ``speed`` tests were set on a desktop. GitHub's shared
runners take three to four times as long over the same work, and vary from one
run to the next, so under CI every limit is stretched by this much. Enough to
absorb the machine, and still low enough to catch code that has become several
times slower.

Mark a test ``speed`` when its result depends on how fast the machine is. The
release workflow leaves those out: see ``pytest.ini``.
"""
from __future__ import annotations

import os

#: GitHub Actions, like most CI services, sets ``CI`` in every job.
SLOWER_MACHINE = 3.0 if os.environ.get("CI") else 1.0
