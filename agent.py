"""Submission entry point for the AgentX anticipatory-commerce challenge.

The evaluator loads this file and looks for a class named ``Agent``.  All of the
implementation lives in the :mod:`jevpac` package so it can be unit-tested and
reused; this module is only the stable public surface.

    python evaluate.py --agent agent.py
"""
from jevpac.agent import Agent

__all__ = ["Agent"]
