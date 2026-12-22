"""AI recommendation orchestrator with retries, backoff, failover, and risk derivation."""

from dataclasses import dataclass
import json
import sqlite3
import time
from typing import Any, Callable, Mapping, Optional

from app.ai.base import AIRequest, AIResponse, LLMProvider
from app.ai.errors import ErrorCategory, ProviderError, redact_secret
from app.ai.prompt import build_prompt
from app.ai.registry import create_provider
from app.ai.schema import (
    RECOMMENDATION_JSON_SCHEMA,
    RECOMMENDATION_SCHEMA_NAME,
    validate_recommendation,
)
from app.ai.settings_service import ensure_default_providers, resolve_api_key
from app.audit.service import (
    AI_FAILURE,
    AI_RECOMMENDATION_GENERATED,
    AuditService,
    utc_now_iso,
)
from app.config import ConfigError

STATUS_AI_PROCESSING = "AI Processing"
STATUS_AWAITING_REVIEW = "Awaiting Review"
STATUS_AI_UNAVAILABLE = "AI Unavailable"

MAX_BACKOFF_SECONDS = 10.0

_ERROR_TO_STATUS = {
    ErrorCategory.RATE_LIMIT: "rate_limited",
    ErrorCategory.DAILY_QUOTA: "quota_exhausted",
    ErrorCategory.AUTH: "auth_error",
    ErrorCategory.INVALID_MODEL: "invalid_model",
}


def derive_risk_level(risk_score: int, medium_min: int = 40, high_min: int = 70) -> str:
    """Derive risk level strictly from the numeric score using configured thresholds (FR-23)."""
    if risk_score < medium_min:
        return "Low"
    if risk_score < high_min:
        return "Medium"
    return "High"


@dataclass(frozen=True)
class CaseProcessingResult:
    """Outcome summary returned after attempting AI assessment on a single case."""

    case_id: str
    status: str
    provider_name: Optional[str] = None
    model_name: Optional[str] = None
    risk_score: Optional[int] = None
    risk_level: Optional[str] = None
    attempts: int = 0
    used_backup: bool = False
    error_category: Optional[str] = None
    error_message: Optional[str] = None


def _update_provider_success(
    conn: sqlite3.Connection,
    provider_name: str,
    rate_limits: Mapping[str, str],
) -> None:
    now = utc_now_iso()
    rate_limits_json = json.dumps(dict(rate_limits), sort_keys=True) if rate_limits else None
    conn.execute(
        """
        UPDATE ai_provider_configs
        SET last_status = 'ok', last_error_category = NULL, last_error_message = NULL,
            last_error_at = NULL, last_rate_limits_json = COALESCE(?, last_rate_limits_json),
            last_checked_at = ?
        WHERE provider_name = ?
        """,
        (rate_limits_json, now, provider_name),
    )


def _update_provider_failure(
    conn: sqlite3.Connection,
    provider_name: str,
    category: ErrorCategory,
    message: str,
) -> None:
    now = utc_now_iso()
    status = _ERROR_TO_STATUS.get(category, "unavailable")
    conn.execute(
        """
        UPDATE ai_provider_configs
        SET last_status = ?, last_error_category = ?, last_error_message = ?,
            last_error_at = ?, last_checked_at = ?
        WHERE provider_name = ?
        """,
        (status, category.value, message[:240], now, now, provider_name),
    )


class AIService:
    """Coordinates prompt building, retries, provider failover, validation, and storage."""

    def __init__(
        self,
        config: Mapping[str, Any],
        provider_factory: Optional[Callable[..., LLMProvider]] = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._config = config
        self._provider_factory = provider_factory or create_provider
        self._sleep_fn = sleep_fn
        self._max_retries = int(config.get("AI_MAX_RETRIES", 2))
        self._timeout_seconds = int(config.get("AI_TIMEOUT_SECONDS", 30))
        self._backoff_seconds = float(config.get("AI_BACKOFF_SECONDS", 1.0))
        self._temperature = float(config.get("AI_TEMPERATURE", 0.1))
        self._reasoning_effort = str(config.get("AI_REASONING_EFFORT", "low"))
        self._max_completion_tokens = int(config.get("AI_MAX_COMPLETION_TOKENS", 1024))
        self._prompt_version = str(config.get("PROMPT_VERSION", "v1"))
        self._medium_min = int(config.get("RISK_MEDIUM_MIN", 40))
        self._high_min = int(config.get("RISK_HIGH_MIN", 70))

    def _load_role_provider(
        self, conn: sqlite3.Connection, role: str
    ) -> tuple[Optional[LLMProvider], Optional[str], Optional[ProviderError]]:
        row = conn.execute(
            """
            SELECT provider_name, model_name, is_enabled
            FROM ai_provider_configs
            WHERE role = ?
            LIMIT 1
            """,
            (role,),
        ).fetchone()
        if row is None or not row["is_enabled"]:
            return None, None, None

        provider_name = row["provider_name"]
        model_name = row["model_name"]
        try:
            api_key = resolve_api_key(conn, self._config, provider_name)
        except ConfigError as exc:
            err = ProviderError(ErrorCategory.AUTH, provider_name, str(exc))
            return None, None, err

        if not api_key:
            err = ProviderError(
                ErrorCategory.AUTH,
                provider_name,
                f"No API key configured for provider '{provider_name}'.",
            )
            return None, None, err

        provider = self._provider_factory(
            provider_name, api_key=api_key, model_name=model_name
        )
        return provider, api_key, None

    def _run_with_retries(
        self,
        provider: LLMProvider,
        api_key: str,
        request: AIRequest,
    ) -> tuple[Optional[AIResponse], Optional[dict[str, Any]], Optional[ProviderError], int]:
        attempts = 0
        last_error: Optional[ProviderError] = None

        for attempt in range(self._max_retries + 1):
            attempts += 1
            try:
                response = provider.generate(request)
            except ProviderError as exc:
                safe_msg = redact_secret(exc.message, api_key)
                last_error = ProviderError(
                    exc.category,
                    provider.provider_name,
                    safe_msg,
                    retry_after=exc.retry_after,
                    status_code=exc.status_code,
                )
                if not last_error.is_retryable:
                    # Do NOT retry daily quota exhaustion, auth errors, or invalid models.
                    return None, None, last_error, attempts
                if attempt < self._max_retries:
                    delay = (
                        last_error.retry_after
                        if last_error.retry_after is not None
                        else self._backoff_seconds * (2 ** attempt)
                    )
                    self._sleep_fn(min(max(delay, 0.0), MAX_BACKOFF_SECONDS))
                continue

            try:
                validated = validate_recommendation(response.raw_text)
            except ValueError as exc:
                last_error = ProviderError(
                    ErrorCategory.INVALID_RESPONSE,
                    provider.provider_name,
                    f"Schema validation failed: {exc}",
                )
                continue

            return response, validated, None, attempts

        return None, None, last_error, attempts

    def _persist_success(
        self,
        conn: sqlite3.Connection,
        case_id: str,
        actor_id: Optional[int],
        response: AIResponse,
        validated: dict[str, Any],
        used_backup: bool,
        attempts: int,
    ) -> CaseProcessingResult:
        derived_level = derive_risk_level(
            validated["risk_score"], self._medium_min, self._high_min
        )
        conn.execute(
            """
            INSERT INTO recommendations (
                case_id, provider_name, model_name, prompt_version, generated_at,
                summary, risk_score, risk_level, recommended_action,
                reasons_for, reasons_against, missing_information, confidence, raw_response
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                case_id,
                response.provider_name,
                response.model_name,
                self._prompt_version,
                utc_now_iso(),
                validated["summary"],
                validated["risk_score"],
                derived_level,
                validated["recommended_action"],
                json.dumps(validated["reasons_for"]),
                json.dumps(validated["reasons_against"]),
                json.dumps(validated["missing_information"]),
                validated["confidence"],
                response.raw_text,
            ),
        )
        conn.execute(
            "UPDATE cases SET status = ? WHERE case_id = ?",
            (STATUS_AWAITING_REVIEW, case_id),
        )
        _update_provider_success(conn, response.provider_name, response.rate_limits)
        AuditService.log(
            conn,
            actor_id=actor_id,
            action_type=AI_RECOMMENDATION_GENERATED,
            case_id=case_id,
            details={
                "provider": response.provider_name,
                "model": response.model_name,
                "prompt_version": self._prompt_version,
                "risk_score": validated["risk_score"],
                "risk_level": derived_level,
                "recommended_action": validated["recommended_action"],
                "used_backup": used_backup,
                "attempts": attempts,
            },
        )
        return CaseProcessingResult(
            case_id=case_id,
            status=STATUS_AWAITING_REVIEW,
            provider_name=response.provider_name,
            model_name=response.model_name,
            risk_score=validated["risk_score"],
            risk_level=derived_level,
            attempts=attempts,
            used_backup=used_backup,
        )

    def _persist_failure(
        self,
        conn: sqlite3.Connection,
        case_id: str,
        actor_id: Optional[int],
        error: ProviderError,
        attempts: int,
        used_backup: bool,
    ) -> CaseProcessingResult:
        _update_provider_failure(conn, error.provider_name, error.category, error.message)
        conn.execute(
            "UPDATE cases SET status = ? WHERE case_id = ?",
            (STATUS_AI_UNAVAILABLE, case_id),
        )
        AuditService.log(
            conn,
            actor_id=actor_id,
            action_type=AI_FAILURE,
            case_id=case_id,
            details={
                "provider": error.provider_name,
                "category": error.category.value,
                "reason": error.message[:240],
                "used_backup": used_backup,
                "attempts": attempts,
            },
        )
        return CaseProcessingResult(
            case_id=case_id,
            status=STATUS_AI_UNAVAILABLE,
            provider_name=error.provider_name,
            attempts=attempts,
            used_backup=used_backup,
            error_category=error.category.value,
            error_message=error.message[:240],
        )

    def process_case(
        self,
        conn: sqlite3.Connection,
        case_id: str,
        actor_id: Optional[int] = None,
    ) -> CaseProcessingResult:
        """Assess one case with primary provider, bounded retries, and safe backup failover."""
        ensure_default_providers(conn, self._config)
        case_row = conn.execute(
            "SELECT * FROM cases WHERE case_id = ?", (case_id,)
        ).fetchone()
        if case_row is None:
            raise ValueError(f"Case not found: {case_id}")

        conn.execute(
            "UPDATE cases SET status = ? WHERE case_id = ?",
            (STATUS_AI_PROCESSING, case_id),
        )

        prompt_text = build_prompt(dict(case_row), version=self._prompt_version)
        request = AIRequest(
            prompt=prompt_text,
            temperature=self._temperature,
            timeout_seconds=self._timeout_seconds,
            json_schema=RECOMMENDATION_JSON_SCHEMA,
            schema_name=RECOMMENDATION_SCHEMA_NAME,
            max_completion_tokens=self._max_completion_tokens,
            reasoning_effort=self._reasoning_effort,
        )

        total_attempts = 0
        primary, primary_key, primary_cfg_err = self._load_role_provider(conn, "primary")

        if primary_cfg_err is not None:
            # Missing/bad credentials: report to Admin instead of silently failing over.
            return self._persist_failure(conn, case_id, actor_id, primary_cfg_err, 0, False)

        if primary is not None and primary_key is not None:
            resp, validated, primary_err, attempts = self._run_with_retries(
                primary, primary_key, request
            )
            total_attempts += attempts
            if resp is not None and validated is not None:
                return self._persist_success(
                    conn, case_id, actor_id, resp, validated, False, total_attempts
                )

            assert primary_err is not None
            _update_provider_failure(
                conn, primary.provider_name, primary_err.category, primary_err.message
            )

            # Only failover for temporary rate limits, daily quota exhaustion, network/outage/timeout.
            if not primary_err.allows_failover:
                return self._persist_failure(
                    conn, case_id, actor_id, primary_err, total_attempts, False
                )

            backup, backup_key, backup_cfg_err = self._load_role_provider(conn, "backup")
            if backup is not None and backup_key is not None and backup_cfg_err is None:
                b_resp, b_validated, backup_err, b_attempts = self._run_with_retries(
                    backup, backup_key, request
                )
                total_attempts += b_attempts
                if b_resp is not None and b_validated is not None:
                    return self._persist_success(
                        conn, case_id, actor_id, b_resp, b_validated, True, total_attempts
                    )
                if backup_err is not None:
                    return self._persist_failure(
                        conn, case_id, actor_id, backup_err, total_attempts, True
                    )

            return self._persist_failure(
                conn, case_id, actor_id, primary_err, total_attempts, False
            )

        no_provider_err = ProviderError(
            ErrorCategory.AUTH,
            "groq",
            "No primary AI provider is enabled.",
        )
        return self._persist_failure(conn, case_id, actor_id, no_provider_err, 0, False)
