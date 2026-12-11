"""The live gate resolves its ledger paths through the shared constants.

``PAPER_LEDGER_PATH`` (pumpgrok.ledger.paths) is the one paper ledger. The
gate module must bind that constant itself (precondition 9's stop-state read
resolves through it), so the gate and the CLI report can never disagree on
which file holds the paper history.

The paper window (preconditions 3 and 4) is moving off this constant onto
``SERVE_LEDGER_PATH`` - the live-serve paper ledger - with the bot-02-risk
change ``gate-serve-ledger``: the serve ledger is the desk's actual paper
record, while the operator ledger's rows are operator actions, not trading
evidence (Wave 0 finding, 2026-12-11). The pin for that read - swapping the
gate module's ``SERVE_LEDGER_PATH`` binding redirects ``_paper_window`` -
lives with the change, in
``tests/live/test_gate_paper_window_serve_ledger.py``. The former
``_paper_window``-reads-``PAPER_LEDGER_PATH`` test was removed here so this
file never pins the superseded basis.
"""

from __future__ import annotations

from pumpgrok.execution.live import live_gate
from pumpgrok.ledger.paths import PAPER_LEDGER_PATH


def test_gate_module_uses_the_shared_paper_ledger_constant() -> None:
    assert live_gate.PAPER_LEDGER_PATH is PAPER_LEDGER_PATH
