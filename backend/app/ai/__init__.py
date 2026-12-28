"""AI foundation (Phase 6, milestone 1).

Boundaries, outermost to innermost:

* ``app.ai.providers``  – the only code that talks to an external AI service (HTTP, credentials).
* ``app.ai.services``   – limits, cost estimation, usage recording, validation of model output.
* ``app.ai.context``    – what *may* be shown to a model (schema metadata only, never values).
* NexaBI's workbook/BI engine is **not** imported by the providers or services: the AI layer never opens
  files and never bypasses the existing data services.

Nothing here is called by dashboard calculation code, and no dashboard feature depends on AI.
"""
