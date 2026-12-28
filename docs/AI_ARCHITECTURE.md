# AI architecture (Phase 6)

This document describes what is **implemented**. AI is optional: with `AI_ENABLED=false` or no key every other
feature works and AI endpoints answer `503 ai_disabled` / `ai_not_configured`.

## 1. AI architecture
`backend/app/ai` is the only code that talks to a model. Request flow for every feature:

`route (api/v1/ai.py)` → feature service (`dashboard_ai_service`, `analytics_service`, `edit_service`) →
`AIService.generate_structured` (preflight, retries, usage row) → `AIProvider` (DeepSeek over `httpx`) →
Pydantic validation → alias resolution (`spec_resolver`, `analytics_runner`, `dashboard_editor`) → existing
engines (`WidgetValidator`, `DashboardResultsService`, `CalculationService`, `KPIService`) → typed API result.

The model is treated as an **untrusted external system**: its output is parsed, validated, resolved to real ids by
the server, validated again by the same rules a human edit goes through, and never executed.
Request types recorded per call: `dashboard_generation`, `question_answering`, `analytical_insight`,
`dashboard_editing`, `clarification` (a call that ended in a clarification question is re-tagged).

## 2. DeepSeek integration
OpenAI-compatible `POST {AI_BASE_URL}/chat/completions`, JSON mode for structured calls, no SDK. Errors are
normalised to fixed messages (auth, balance, rate limit, timeout, invalid JSON, too large, ...). One usage row per
attempt (`ai_usage`: tokens, estimated cost, rate snapshot, duration; never prompts/responses). There is **no
automatic fallback** to another model or provider; a failed request fails visibly.

## 3. Dashboard generation workflow (6A)
`POST /ai/dashboard/generate` (one model call) → `DashboardDraft` + engine preview. `POST /ai/dashboard/validate`
re-checks a (possibly edited) draft with no AI. `POST /ai/dashboard/apply` creates a **new draft dashboard**
(never published, never overwriting). New KPIs are created through `KPIService` only on apply; an identical
existing KPI is reused, a name clash with a different definition is saved as "<name> (AI)". Invalid widgets are
listed individually and are never substituted; saving a partly valid draft needs an explicit choice.
Ambiguous requests return clarification questions; a follow-up in the same conversation continues it.

## 4. Conversational BI workflow (6B)
`POST /ai/chat`: question → closed-set intent (`single_metric`, `grouped`, `ranking`, `distribution`,
`time_series`, `comparison`, `kpi_explanation`, `unsupported`, `clarification`) → `ResolvedIntent` with real ids →
BI engine → `VerifiedAnswer` (value/rows, definition, filters, counts, excluded-record note). Missing values are
excluded and counted, never zero. Follow-ups pass the previous resolved intent back as aliases and are recomputed.
A second call asks for plain-language wording; `grounding.py` rejects any number not in the verified result (or the
question) and any causal wording ("because", "driven by", ...); on violation or failure a deterministic template is
used. `AI_EXPLAIN_RESULTS=false` skips that call.

## 5. AI insights workflow (6B)
`POST /ai/insights`: facts (totals, top/bottom groups, trend) are computed by the engine; the model may only word
them. Ungrounded or causal items are dropped (reported as `dropped_ai_items`); the data-quality section is purely
deterministic. Interpretations and recommendations are labelled as AI wording, not facts.

## 6. Dashboard editing workflow (6C)
`POST /ai/dashboard/edit` with the editor's **current draft document** and an instruction. The model sees pages
`P1..` and widgets `D1..` (type, title, aliases of fields) and returns changes from a closed action set:
`add_widget`, `remove_widget`, `change_visualization`, `rename_widget`, `set_sorting`, `set_limit`, `add_filter`,
`add_page`, `rename_page`, `remove_page`. Everything else (e.g. `move_widget`, SQL, code) is rejected as
`unsupported_action`. Each change is applied to a trial copy and re-validated (`WidgetBody` + `WidgetValidator`);
rejected changes are listed with a code and reason, the rest form a **proposal**: a full `DocumentSave`, the changed
widget ids, an engine preview and `destructive` flags (removals also remove their scoped filters). Nothing is saved
by the endpoint. In the builder, *Edit with AI* shows changes and preview; **Accept** loads the proposed document into
the editor draft as one history step (Undo restores it), **Reject** discards it. Save (`PUT .../document` with
`base_version`), 409 conflicts and publish validation are the unchanged Phase 5 flow. Edits cannot create KPIs
(reject `new_kpi_not_allowed`), convert KPI ↔ chart (`incompatible_type`), or reference worksheets outside the
dashboard's project (422 before any model call).

## 7. Structured response schemas
`ai/spec.py` (dashboard + edit specs: `Loose` models that ignore unknown keys but cap sizes), `analytics_spec.py`
(intent, explanation, insights), and the API schemas `dashboard_schemas.py`, `analytics_schemas.py`,
`edit_schemas.py`. Validation errors expose only field locations/types. Oversized answers
(`AI_MAX_RESPONSE_CHARS`) are discarded (`ai_response_too_large`).

## 8. BI engine integration
The model never calculates. It names a worksheet, columns, aggregation and filters by alias; the engine
(`bi_engine`, `dashboard_engine`) produces every figure with counts and warnings. Previews are the same
`WidgetResult` objects the dashboard uses.

## 9. Privacy boundaries
Sent: column names, types, roles, aggregation availability, counts (withheld for possibly-personal names),
saved-KPI names, widget/page titles of the dashboard being edited, and — only for the optional explanation step —
group labels and result numbers. **Never sent:** workbook rows, sample values, file names, ids, keys.
Names/titles that look like instructions are withheld; possibly-sensitive column names are withheld unless the
person opts in per request. Requests to reveal the system prompt or keys are refused locally with no model call.
Names are not anonymised, and this is a heuristic, not a guarantee. Stored conversations (`ai_conversations`,
`ai_messages`, migration 0008) contain wording and compact alias meta only.

## 10. API usage and cost controls
Preflight order: enabled → provider implemented → key → size → daily limit → price known → monthly budget.
Limits are estimates and best-effort (per-process reservations). Calls per request are bounded: generation 1,
editing 1, chat ≤ 2 (intent + optional wording), plus `AI_MAX_RETRIES` on transient errors. Conversation history
sent to the model is capped by `AI_MAX_CONVERSATION_MESSAGES`.

## 11. Environment configuration
`AI_ENABLED, AI_PROVIDER, AI_MODEL, AI_BASE_URL, DEEPSEEK_API_KEY, AI_REQUEST_TIMEOUT_SECONDS, AI_MAX_OUTPUT_TOKENS,
AI_MONTHLY_BUDGET_USD, AI_MAX_REQUESTS_PER_DAY, AI_MAX_REQUEST_TOKENS, AI_MAX_RETRIES, AI_RETRY_BACKOFF_SECONDS,
AI_MAX_CONTEXT_TOKENS, AI_MAX_CONVERSATION_MESSAGES, AI_MAX_RESPONSE_CHARS, AI_EXPLAIN_RESULTS` (see `.env.example`).
The key lives only in the backend environment.

## 12. Test execution
- Backend: `cd backend && .venv/bin/python -m pytest -q -p no:logging` and `.venv/bin/ruff check app tests tests_live`.
  All AI tests use scripted providers/mocked transports; none can reach the network.
- AI suites: `test_ai_dashboard.py` (6A), `test_ai_chat.py` (6B), `test_ai_edit.py` (6C editing),
  `test_ai_reliability.py` (13 reliability cases across all services), `test_ai_eval.py` (evaluation, mocked).
- Frontend (`apps/web`): `npx vitest run`, `npm run lint`, `npm run format:check`, `npx tsc -b`, `npm run build`.
- Browser journeys (real backend + local fake DeepSeek, no internet): `bash e2e/start_stack.sh`, then
  `python3 e2e/phase6_ai_settings.py`, `phase6_ai_builder.py`, `phase6_chat_insights.py`, `phase6_ai_edit.py`
  (and the Phase 5 journeys `phase5_journey.py`, `phase5_leave_guard.py`).

## 13. Evaluation and live API testing
`backend/tests/ai_eval/` holds a synthetic dataset (sales, distribution, inventory, finance, HR, customer: 36 cases
with hand-computed expected values) and the scorer. The **mocked** suite uses an oracle model, so it measures
NexaBI's pipeline (mapping, validation, engine, verification, clarification/unsupported handling), not DeepSeek's
accuracy; its token/cost figures are the scripted provider's fixed numbers. Latest mocked result is in
`docs/ai-evaluation-mock.json`. To measure the real model (paid, explicit only):
`cd backend && DEEPSEEK_API_KEY=... RUN_LIVE_AI_TESTS=1 EVAL_REPORT_LIVE=/tmp/live-eval.json .venv/bin/python -m pytest tests_live -m live -v -s`.
Metrics: generation success, valid structured output, field-mapping, aggregation, clarification and
analytical-answer accuracy, unsupported rejection, provider error rate, average tokens, cost per task, response time.

## 14. Known limitations
- No live DeepSeek call has been made during development; real-model accuracy, latency and cost are unmeasured
  until the live suites are run with a key.
- Only DeepSeek; no streaming; budget accounting is per process; prices are a hand-maintained snapshot.
- Editing supports the listed actions only (no moving/resizing, no editing filters, no new KPIs, no widget
  reconfiguration beyond type/title/sort/limit). A proposal is based on the draft at request time.
- Stored conversations do not restore calculated figures; the UI says so.
- With `AI_EXPLAIN_RESULTS=true`, group labels and result numbers of the verified answer leave the server.
- Name-based withholding (injection / personal-looking names) is heuristic.
- The shell has no mobile sidebar drawer (pre-existing); mobile views were checked with the sidebar collapsed.
