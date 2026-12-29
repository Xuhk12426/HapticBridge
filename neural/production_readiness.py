"""Fail closed for the retired gain-mask production campaign.
Research/smoke runs remain available. Re-enable only through a reviewed new
campaign backed by unseen mixed-source tactile evidence, not timing alone.
"""
def require_qualified_production_route():
    raise ValueError(
        'Production training blocked: legacy gain-mask campaign has no qualified '
        'mixed-source learning strategy; complete independent teacher and causal '
        'student qualification before implementing the production campaign handoff.')
