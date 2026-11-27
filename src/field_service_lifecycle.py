"""Field-service retention decision and Infrai provisioning client."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any


BASE_URL = "https://api.infrai.cc"
BUCKET = "field-service-objects"
RETENTION_DAYS = 30


@dataclass(frozen=True)
class WorkOrderPhoto:
    work_order_id: str
    photo_key: str
    captured_at: datetime


@dataclass(frozen=True)
class DispatchStatus:
    work_order_id: str
    status: str
    updated_at: datetime


@dataclass(frozen=True)
class TechnicianFollowUp:
    work_order_id: str
    due_at: datetime
    completed: bool


@dataclass(frozen=True)
class RetentionDecision:
    work_order_id: str
    delete_after: datetime
    reason: str


def retention_decision(
    photo: WorkOrderPhoto,
    dispatch: DispatchStatus,
    follow_up: TechnicianFollowUp,
) -> RetentionDecision:
    """Keep the object until follow-up is complete, then apply the TTL."""
    if photo.work_order_id != dispatch.work_order_id or photo.work_order_id != follow_up.work_order_id:
        raise ValueError("all field-service records must share a work order")
    anchor = max(photo.captured_at, dispatch.updated_at, follow_up.due_at)
    reason = "follow-up complete; retain the latest work-order context for the TTL"
    if not follow_up.completed:
        reason = "follow-up pending; retain the photo beyond the normal TTL anchor"
        anchor = follow_up.due_at
    return RetentionDecision(
        work_order_id=photo.work_order_id,
        delete_after=anchor.replace(tzinfo=timezone.utc) if anchor.tzinfo is None else anchor,
        reason=reason,
    )


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"Infrai request rejected ({code})")
        self.code = code
        self.detail = detail
        self.status = status


class InfraiClient:
    def __init__(self, key: str, base_url: str = BASE_URL):
        self.key = key
        self.base_url = base_url.rstrip("/")

    def call(self, method: str, path: str, body: dict[str, Any]) -> dict[str, Any]:
        payload = json.dumps(body).encode("utf-8")
        for attempt in range(4):
            request = urllib.request.Request(
                self.base_url + path,
                data=payload,
                method=method,
                headers={
                    "Authorization": f"Bearer {self.key}",
                    "Content-Type": "application/json",
                },
            )
            try:
                with urllib.request.urlopen(request, timeout=20) as response:
                    status = response.status
                    raw = response.read()
                    retry_after = None
            except urllib.error.HTTPError as error:
                status = error.code
                raw = error.read()
                retry_after = error.headers.get("Retry-After")
            except urllib.error.URLError as error:
                raise RuntimeError(f"transport error: {error.reason}") from error
            envelope = json.loads(raw.decode("utf-8"))
            if status == 429 and attempt < 3:
                delay = float(retry_after) if retry_after and retry_after.isdigit() else 2**attempt
                time.sleep(delay)
                continue
            if not envelope.get("ok"):
                error = envelope.get("error", {})
                raise InfraiError(error.get("code", "REQUEST_REJECTED"), error, status)
            if status >= 500:
                raise RuntimeError(f"Infrai server response: {status}")
            return envelope
        raise RuntimeError("request retry limit reached")

    def provision(self) -> dict[str, Any]:
        self.call("POST", "/v1/storage/bucket/create", {"name": BUCKET})
        # canonical capability: storage.bucket.set_lifecycle
        self.call(
            "POST",
            f"/v1/storage/bucket/set_lifecycle/{BUCKET}",
            {
                "rules": [
                    {
                        "prefix": "work-orders/",
                        "action": "expire",
                    }
                ]
            },
        )
        cron = self.call(
            "POST",
            "/v1/cron/create",
            {"cron_expr": "0 3 * * *", "task": f"{self.base_url}/internal/field-service-sweep"},
        )
        return {"bucket": BUCKET, "cron": cron.get("data", {})}


def main() -> None:
    sample = WorkOrderPhoto("WO-1042", "work-orders/WO-1042/site.jpg", datetime(2026, 1, 2, tzinfo=timezone.utc))
    dispatch = DispatchStatus("WO-1042", "completed", datetime(2026, 1, 3, tzinfo=timezone.utc))
    follow_up = TechnicianFollowUp("WO-1042", datetime(2026, 1, 5, tzinfo=timezone.utc), True)
    decision = retention_decision(sample, dispatch, follow_up)
    print(json.dumps(asdict(decision), default=lambda value: value.isoformat()))
    key = os.environ.get("INFRAI_API_KEY")
    if key:
        print(json.dumps(InfraiClient(key).provision()))


if __name__ == "__main__":
    main()
