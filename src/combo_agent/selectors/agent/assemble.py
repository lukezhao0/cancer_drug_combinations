"""Turning the LLM's choices into a batch (target_design.md §8 step 8).

Status (M6 Step 3): only the issued-ID registry, which lives with the campaign tools
(`tools/campaign.py`, since `resolve` issues IDs too) and is re-exported here. Batch assembly
(safety-net slots, pick validation, the bo_ucb top-up) arrives with the LLM round.
"""

from __future__ import annotations

from combo_agent.tools.campaign import IssuedIds

__all__ = ["IssuedIds"]
