import json
import os
import re
from datetime import datetime
from typing import Any, TYPE_CHECKING

from app.db.runtime_store import RuntimeStore
from app.models.schemas import SourceChunk

if TYPE_CHECKING:
    from app.services.retriever import CodeRetriever


SYSTEM_PROMPT = """You are a production incident root-cause analyst for CodeAssist Runtime Mode.
Use only the supplied incident context, runtime telemetry summary, and retrieved code snippets.
Return concise JSON with these keys:
root_cause, confidence, evidence, recommended_runtime_action, relevant_files, suggested_code_fix_summary.
Confidence must be a number from 0 to 1. Recommend safe runtime actions only.
When code context is present, identify the most relevant files, functions, classes, or modules and explain how they relate to the runtime symptoms."""


class RootCauseAnalyzer:
    def __init__(
        self,
        store: RuntimeStore | None = None,
        retriever: "CodeRetriever | None" = None,
    ) -> None:
        self.store = store or RuntimeStore()
        self.retriever = retriever
        self._openai_key = os.getenv("OPENAI_API_KEY")
        self._model_name = os.getenv("OPENAI_CHAT_MODEL", "gpt-4o-mini")
        self._model = self._build_model()

    def analyze(self, incident_id: str) -> dict[str, Any] | None:
        incident = self.store.get_incident_for_rca(incident_id)
        if not incident:
            return None

        project_id = str(incident["project_id"])
        service_id = incident.get("service_id")
        logs = self.store.get_recent_logs_for_service(project_id=project_id, service_id=service_id)
        metrics = self.store.get_recent_metrics_for_service(project_id=project_id, service_id=service_id)
        snapshots = self.store.get_recent_snapshots_for_service(project_id=project_id, service_id=service_id)
        mappings = self.store.get_service_repo_mappings(project_id=project_id, service_id=service_id)

        log_summary = summarize_logs(logs)
        snapshot_summary = summarize_snapshots(snapshots)
        code_chunks = self._retrieve_code_context(incident, log_summary, mappings)
        evidence = build_evidence(log_summary, metrics, snapshot_summary, code_chunks)

        if self._model is None:
            report = fallback_report(incident, evidence, code_chunks)
            model_name = "fallback:no-openai-key"
        else:
            report = self._ask_llm(incident, evidence, code_chunks)
            model_name = self._model_name

        report_id = self.store.upsert_root_cause_report(
            project_id=project_id,
            incident_id=incident_id,
            root_cause=str(report["root_cause"]),
            confidence=float(report["confidence"]),
            evidence=list(report["evidence"]),
            recommended_runtime_action=str(report["recommended_runtime_action"]),
            relevant_files=list(report["relevant_files"]),
            suggested_code_fix_summary=str(report["suggested_code_fix_summary"]),
            model=model_name,
        )
        try:
            self._evaluate_auto_correction(incident, report)
        except Exception as exc:
            print(f"Auto-correction policy evaluation failed for incident {incident_id}: {exc}")
        return {"report_id": report_id, **report}

    def _build_model(self):
        if not self._openai_key:
            return None
        try:
            from langchain_openai import ChatOpenAI
        except ImportError:
            return None
        return ChatOpenAI(model=self._model_name, temperature=0)

    def _retrieve_code_context(
        self,
        incident: dict[str, Any],
        log_summary: list[dict[str, Any]],
        mappings: list[dict[str, Any]],
    ) -> list[SourceChunk]:
        if not mappings:
            return []

        query = build_code_query(incident, log_summary)
        retriever = self.retriever or self._build_retriever()
        if retriever is None:
            return []
        chunks: list[SourceChunk] = []
        seen: set[tuple[str, int, int]] = set()

        for mapping in mappings:
            repo_id = str(mapping["repo_id"])
            try:
                hits = retriever.retrieve(repo_id=repo_id, question=query, top_k=4)
            except Exception:
                hits = []
            for hit in hits:
                key = (hit.file_path, hit.start_line, hit.end_line)
                if key in seen:
                    continue
                seen.add(key)
                chunks.append(hit)
                if len(chunks) >= 8:
                    return chunks
        return chunks

    def _build_retriever(self):
        try:
            from app.services.retriever import CodeRetriever
        except ImportError:
            return None
        return CodeRetriever()

    def _ask_llm(
        self,
        incident: dict[str, Any],
        evidence: list[dict[str, Any]],
        code_chunks: list[SourceChunk],
    ) -> dict[str, Any]:
        context = {
            "incident": serialize_for_json(incident),
            "evidence": evidence,
            "code_context": [format_chunk_for_prompt(chunk) for chunk in code_chunks],
        }
        try:
            response = self._model.invoke(
                [
                    ("system", SYSTEM_PROMPT),
                    (
                        "human",
                        "Analyze this incident and return only JSON:\n"
                        f"{json.dumps(context, default=str)[:16000]}",
                    ),
                ]
            )
            return normalize_report(json.loads(str(response.content)), evidence, code_chunks)
        except Exception:
            return fallback_report(incident, evidence, code_chunks)

    def _evaluate_auto_correction(self, incident: dict[str, Any], report: dict[str, Any]) -> None:
        project_id = str(incident["project_id"])
        service_id = incident.get("service_id")
        action_type = recommended_action_type(str(report.get("recommended_runtime_action") or ""))
        policy_payload = {
            "incident_id": incident.get("id"),
            "service_id": service_id,
            "recommended_action": report.get("recommended_runtime_action"),
            "recommended_action_type": action_type,
            "confidence": report.get("confidence"),
        }

        if action_type != "restart_container":
            self.store.log_auto_correction_decision(
                project_id=project_id,
                service_id=service_id,
                agent_id=incident.get("agent_id"),
                action_id=None,
                decision="skipped",
                reason="AI did not recommend restart_container.",
                payload=policy_payload,
            )
            return

        policy = self.store.get_auto_correction_policy(project_id)
        target = self.store.get_latest_remediation_target(project_id=project_id, service_id=service_id)
        service_name = incident.get("service_name") or incident.get("container_name") or service_id
        policy_payload["policy"] = model_to_dict(policy)
        policy_payload["target"] = serialize_for_json(target)

        allowed, reason = policy_allows_auto_restart(
            policy=model_to_dict(policy),
            confidence=float(report.get("confidence") or 0.0),
            service_id=str(service_id or ""),
            service_name=str(service_name or ""),
            target=target,
        )
        if not allowed:
            self.store.log_auto_correction_decision(
                project_id=project_id,
                service_id=service_id,
                agent_id=target.get("agent_id") if target else incident.get("agent_id"),
                action_id=None,
                decision="approval_required",
                reason=reason,
                payload=policy_payload,
            )
            return

        try:
            action = self.store.create_remediation_action(
                project_id=project_id,
                agent_id=str(target["agent_id"]),
                service_id=str(service_id),
                container_id=str(target["container_id"]),
                action_type="restart_container",
                requested_by="auto-correction",
            )
            self.store.log_auto_correction_decision(
                project_id=project_id,
                service_id=service_id,
                agent_id=target.get("agent_id"),
                action_id=action.id,
                decision="queued",
                reason="Policy allowed low-risk restart_container; action queued for agent execution.",
                payload=policy_payload,
            )
        except Exception as exc:
            self.store.log_auto_correction_decision(
                project_id=project_id,
                service_id=service_id,
                agent_id=target.get("agent_id") if target else incident.get("agent_id"),
                action_id=None,
                decision="skipped",
                reason=f"Could not queue auto-correction: {exc}",
                payload=policy_payload,
            )


def summarize_logs(logs: list[dict[str, Any]], limit: int = 20) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    order = 0
    for row in logs:
        message = str(row.get("message") or "").strip()
        if not message:
            continue
        normalized = normalize_log_message(message)
        if normalized not in grouped:
            grouped[normalized] = {
                "message": truncate(message, 500),
                "count": 0,
                "first_seen_at": row.get("log_timestamp"),
                "last_seen_at": row.get("log_timestamp"),
                "level": row.get("level"),
                "container_id": row.get("container_id"),
                "_order": order,
            }
            order += 1
        grouped[normalized]["count"] += 1
        grouped[normalized]["first_seen_at"] = row.get("log_timestamp") or grouped[normalized]["first_seen_at"]

    values = sorted(grouped.values(), key=lambda item: (item["count"], -item["_order"]), reverse=True)
    for value in values:
        value.pop("_order", None)
        value["first_seen_at"] = stringify_time(value["first_seen_at"])
        value["last_seen_at"] = stringify_time(value["last_seen_at"])
    return values[:limit]


def summarize_snapshots(snapshots: list[dict[str, Any]], limit: int = 10) -> list[dict[str, Any]]:
    return [
        {
            "container_id": row.get("container_id"),
            "container_name": row.get("container_name"),
            "image": row.get("image"),
            "state": row.get("state"),
            "status": row.get("status"),
            "health_status": row.get("health_status"),
            "restart_count": row.get("restart_count"),
            "captured_at": stringify_time(row.get("captured_at")),
        }
        for row in snapshots[:limit]
    ]


def build_evidence(
    log_summary: list[dict[str, Any]],
    metrics: dict[str, Any],
    snapshots: list[dict[str, Any]],
    code_chunks: list[SourceChunk],
) -> list[dict[str, Any]]:
    evidence = [
        {"type": "runtime_logs", "summary": log_summary},
        {"type": "runtime_metrics", "summary": serialize_for_json(metrics)},
        {"type": "container_snapshots", "summary": snapshots},
    ]
    if code_chunks:
        evidence.append({"type": "code_context", "summary": [file_reference(chunk) for chunk in code_chunks]})
    return evidence


def build_code_query(incident: dict[str, Any], log_summary: list[dict[str, Any]]) -> str:
    terms = [
        str(incident.get("service_name") or ""),
        str(incident.get("container_name") or ""),
        str(incident.get("title") or ""),
        str(incident.get("summary") or ""),
    ]
    for item in log_summary[:8]:
        message = str(item.get("message") or "")
        terms.append(message)
        terms.extend(extract_stack_filenames(message))
    return "\n".join(term for term in terms if term)[:3000]


def fallback_report(
    incident: dict[str, Any],
    evidence: list[dict[str, Any]],
    code_chunks: list[SourceChunk],
) -> dict[str, Any]:
    service_name = incident.get("service_name") or incident.get("container_name") or "the affected service"
    title = incident.get("title") or "runtime incident"
    return normalize_report(
        {
            "root_cause": f"LLM analysis is unavailable. Based on telemetry, {service_name} is likely affected by: {title}.",
            "confidence": 0.25,
            "evidence": evidence,
            "recommended_runtime_action": (
                "Inspect the summarized logs and recent container snapshots. If the service is unhealthy, "
                "restart only after confirming it is safe for the environment."
            ),
            "relevant_files": [file_reference(chunk) for chunk in code_chunks],
            "suggested_code_fix_summary": (
                "Configure OPENAI_API_KEY for deeper source-aware RCA. Use the cited files, functions, and repeated "
                "log patterns as the first code inspection targets."
            ),
        },
        evidence,
        code_chunks,
    )


def normalize_report(
    raw: dict[str, Any],
    evidence: list[dict[str, Any]],
    code_chunks: list[SourceChunk],
) -> dict[str, Any]:
    confidence = raw.get("confidence", 0.3)
    try:
        confidence_value = max(0.0, min(1.0, float(confidence)))
    except (TypeError, ValueError):
        confidence_value = 0.3

    relevant_files = raw.get("relevant_files") or [file_reference(chunk) for chunk in code_chunks]
    if not isinstance(relevant_files, list):
        relevant_files = []

    report_evidence = raw.get("evidence") if isinstance(raw.get("evidence"), list) else evidence
    return {
        "root_cause": str(raw.get("root_cause") or "Root cause could not be determined from the available telemetry."),
        "confidence": confidence_value,
        "evidence": report_evidence,
        "recommended_runtime_action": str(raw.get("recommended_runtime_action") or "Review telemetry before taking action."),
        "relevant_files": relevant_files,
        "suggested_code_fix_summary": str(raw.get("suggested_code_fix_summary") or "No code fix is suggested yet."),
    }


def recommended_action_type(value: str) -> str | None:
    normalized = value.lower()
    if "restart_container" in normalized or ("restart" in normalized and "container" in normalized):
        return "restart_container"
    return None


def policy_allows_auto_restart(
    *,
    policy: dict[str, Any],
    confidence: float,
    service_id: str,
    service_name: str,
    target: dict | None,
) -> tuple[bool, str]:
    if not policy.get("restart_unhealthy_container_enabled", False):
        return False, "Auto-correction is disabled by policy."
    if policy.get("require_human_approval", True):
        return False, "Policy requires human approval."
    if confidence < float(policy.get("min_confidence", 0.8)):
        return False, "AI confidence is below policy minimum."
    if int(policy.get("max_runs_per_hour", 1)) <= 0:
        return False, "Policy max_runs_per_hour is zero."
    if not target or not target.get("agent_id") or not target.get("container_id"):
        return False, "No discovered container target is available."

    allowed_services = [str(value) for value in policy.get("allowed_services", []) if str(value).strip()]
    if allowed_services and service_id not in allowed_services and service_name not in allowed_services:
        return False, "Service is not in the policy allowed_services list."

    return True, "Policy allows low-risk restart_container."


def model_to_dict(value: Any) -> dict[str, Any]:
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if hasattr(value, "dict"):
        return value.dict()
    return dict(value)


def normalize_log_message(message: str) -> str:
    value = re.sub(r"\b[0-9a-f]{8,}\b", "<hex>", message, flags=re.IGNORECASE)
    value = re.sub(r"\b\d+\b", "<num>", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip().lower()


def extract_stack_filenames(message: str) -> list[str]:
    return re.findall(r"[\w./\\-]+\.(?:py|js|ts|tsx|jsx|java|go|rs|c|cpp|cs)", message)


def format_chunk_for_prompt(chunk: SourceChunk) -> dict[str, Any]:
    return {
        **file_reference(chunk),
        "content": truncate(chunk.content, 1200),
    }


def file_reference(chunk: SourceChunk) -> dict[str, Any]:
    return {
        "file_path": chunk.file_path,
        "start_line": chunk.start_line,
        "end_line": chunk.end_line,
        "language": chunk.language,
        "score": chunk.score,
    }


def serialize_for_json(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: serialize_for_json(item) for key, item in value.items()}
    if isinstance(value, list):
        return [serialize_for_json(item) for item in value]
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def stringify_time(value: Any) -> str | None:
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value) if value is not None else None


def truncate(value: str, limit: int) -> str:
    return value if len(value) <= limit else f"{value[:limit]}..."
