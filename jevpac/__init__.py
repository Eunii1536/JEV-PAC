"""JEV-PAC: deterministic-first anticipatory commerce agent.

The public entry point is :class:`jevpac.agent.Agent`, which implements the
starter-kit evaluator lifecycle exactly:

    agent = Agent(tools)
    agent.start(request_id)
    agent.observe(word)   # -> None / {"filters": ...} / {"commit": product_id}
    agent.finish()        # -> product_id or None
"""
from .agent import Agent

__all__ = ["Agent"]
__version__ = "1.0.0"
