"""Conversational dashboard editing (6C).

request -> (one AI call) structured change proposal -> every change resolved against the document and validated with
the existing engine -> preview of changed widgets (BI engine, no AI) -> proposal. NOTHING is saved here: the editor
loads the proposed document as a draft (undo/redo, version check and Save/publish rules are the Phase 5 ones).
"""

import json
import uuid
from typing import Any

from app.ai.dashboard_editor import DashboardEditor, summarise
from app.ai.edit_schemas import EditProposal, EditRequest
from app.ai.exceptions import AIError
from app.ai.prompts import EDIT_SYSTEM
from app.ai.services.ai_service import AIService
from app.ai.services.analytics_service import sum_usage
from app.ai.services.conversation_service import ConversationService
from app.ai.services.dashboard_ai_service import (
    REFUSAL,
    clip,
    context_info,
    data_message,
)
from app.ai.spec import DashboardEditSpec
from app.ai.spec_resolver import SpecResolver
from app.ai.types import ChatMessage
from app.ai.workbook_context import WorkbookContextBuilder, asks_for_secrets
from app.modules.bi_engine.services.context import BIContext
from app.modules.dashboard_engine.schemas.api import WidgetResult
from app.modules.dashboard_engine.schemas.builder import (
    DocumentSave,
    EvaluateRequest,
    EvalWidget,
)
from app.modules.dashboard_engine.schemas.config import KPISource
from app.modules.dashboard_engine.services.dashboard_service import DashboardService
from app.modules.dashboard_engine.services.results_service import (
    DashboardResultsService,
)


class DashboardEditService:
    def __init__(
        self, ctx: BIContext, ai: AIService, context_builder: WorkbookContextBuilder,
        conversations: ConversationService, dashboards: DashboardService, results: DashboardResultsService,
    ) -> None:
        self.ctx, self.ai, self.context_builder, self.conversations = ctx, ai, context_builder, conversations
        self.dashboards, self.results = dashboards, results

    def _kpi_worksheet(self, kpi_id: uuid.UUID) -> uuid.UUID | None:
        kpi = self.ctx.bi.get_kpi(kpi_id)
        return kpi.worksheet_id if kpi else None

    def _worksheets_used(self, doc: DocumentSave) -> list[uuid.UUID]:
        ids: list[uuid.UUID] = []
        for page in doc.pages:
            for w in page.widgets:
                src = w.body.source_definition
                ws = w.body.source_worksheet_id or (self._kpi_worksheet(src.kpi_id) if isinstance(src, KPISource) else None)
                if ws and ws not in ids:
                    ids.append(ws)
        return ids[:6]

    def _preview(self, project_id: uuid.UUID, doc: DocumentSave, changed: list[uuid.UUID]) -> list[WidgetResult]:
        evals = [
            EvalWidget(id=w.id, page_id=p.id, body=w.body)
            for p in doc.pages for w in p.widgets if w.id in set(changed)
        ]
        return list(self.results.evaluate(EvaluateRequest(project_id=project_id, widgets=evals))) if evals else []

    def edit(self, req: EditRequest) -> EditProposal:
        project_id = self.dashboards.project_id_of(req.dashboard_id)
        conv = self.conversations.start_or_get(
            project_id, "editing", req.conversation_id, dashboard_id=req.dashboard_id, title=req.instruction[:60]
        )
        self.conversations.add(conv, "user", "edit_request", req.instruction)
        if asks_for_secrets(req.instruction):
            msg = self.conversations.add(conv, "assistant", "refusal", REFUSAL)
            return EditProposal(status="refused", message=REFUSAL, conversation_id=conv.id, message_id=msg.id)

        wc = self.context_builder.build(  # also rejects worksheets that are not part of this project
            project_id, data_source_id=None, worksheet_ids=self._worksheets_used(req.document) or None,
            request_text=req.instruction, include_sensitive_names=False,
        )
        summary = summarise(req.document, wc, self._kpi_worksheet)
        history = self.conversations.history_for_model(conv)[:-1]
        messages = [
            ChatMessage("system", EDIT_SYSTEM), *history,
            data_message(wc, req.instruction, "DASHBOARD (current structure, refs only):\n" + json.dumps(summary) + "\n\n"),
        ]
        try:
            spec = self.ai.generate_structured(messages, DashboardEditSpec, request_type="dashboard_editing")
        except AIError as exc:
            self.conversations.add(conv, "assistant", "error", exc.message, status="error", meta={"code": exc.code})
            raise
        call = self.ai.last_call
        usage_id = call.usage_id if call else None
        base: dict[str, Any] = {
            "context": context_info(wc), "conversation_id": conv.id, "usage": sum_usage([call] if call else []),
            "assumptions": [clip(a) for a in spec.assumptions], "unsupported": [clip(u) for u in spec.unsupported],
        }

        def finish(status: str, text: str, mtype: str, meta: dict[str, Any] | None = None, **extra: Any) -> EditProposal:
            msg = self.conversations.add(conv, "assistant", mtype, text, meta=meta, usage_id=usage_id)
            return EditProposal(status=status, message=text, message_id=msg.id, **{**base, **extra})  # type: ignore[arg-type]

        if spec.clarification_required or not spec.changes:
            if spec.clarification_required or not spec.unsupported:
                if usage_id is not None:
                    self.ai.usage.retag(usage_id, "clarification")
                qs = [clip(q) for q in spec.clarification_questions if q.strip()] or ["What exactly should change?"]
                return finish("needs_clarification", "I need one more detail before I change anything.",
                              "clarification", {"questions": qs}, clarification_questions=qs)
            return finish("unsupported", "NexaBI cannot make that change from here.", "unsupported")

        editor = DashboardEditor(self.dashboards.validator, SpecResolver(self.ctx, self.dashboards.validator, project_id), project_id)
        proposed, report, changed = editor.apply(req.document, wc, spec.changes)
        applied = [c for c in report if c.status == "applied"]
        meta = {"changes": [{"action": c.action, "status": c.status, "code": c.code} for c in report]}
        if not applied:
            reasons = "; ".join(c.reason or "" for c in report[:3])
            return finish("unsupported", f"None of the requested changes could be applied. {reasons}".strip(),
                          "unsupported", meta, changes=report)
        preview = self._preview(project_id, proposed, changed)
        failed = [r for r in preview if r.status in ("error", "unavailable")]
        warnings = [f"Preview of '{r.title}' could not be calculated: {r.message or 'see widget'}." for r in failed]
        status = "ready" if len(applied) == len(report) and not failed else "partial"
        text = (f"{len(applied)} change(s) proposed" + (f", {len(report) - len(applied)} could not be applied" if len(applied) != len(report) else "")
                + ". Review the preview, then accept to load them into the editor.")
        return finish(status, text, "edit_proposal", meta, changes=report, document=proposed,
                      changed_widget_ids=changed, preview=preview, warnings=warnings)
