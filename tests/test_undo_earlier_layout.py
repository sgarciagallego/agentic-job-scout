"""Tests for undo.py: the same moves and research for a role in the layout from before decision 0067."""

from __future__ import annotations

from . import test_undo, test_undo_research


class BackInTheEarlierLayout(test_undo.WhatAMoveBackUndoes):
    """The same moves with a role from before decision 0067, which nobody has moved to the new format."""

    EARLIER = True


class ResearchedAgainInTheEarlierLayout(test_undo_research.ResearchedAgain):
    """The same for its research, which goes under the headings its notes have."""

    EARLIER = True
