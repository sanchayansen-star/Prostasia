"""Kavach: the Zero Trust layer from KavachAI, embedded in Prostasia's control plane.

Cedar decides whether one call is inside an agent's envelope. Kavach adds what a single
stateless decision cannot see: who is really calling (signed requests), what the agent did
before (behavioural models and temporal rules), what is inside the call and what came back
(content threats), how trust should move, and proof an auditor can check without trusting
the database (signed attestations and checkpoints).
"""

from kavach.pipeline import Kavach, KavachDenied, Notes

__all__ = ["Kavach", "KavachDenied", "Notes"]
