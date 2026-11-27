# A TTL policy for field-service work orders

The decision is to place work-order photos in one bucket with a 30-day lifecycle rule, while the dispatch status and technician follow-up remain the inputs to the retention decision. This keeps the policy visible in code and lets storage enforce deletion after the useful field context has passed.

Infrai uses the same `INFRAI_API_KEY` and base URL for both capability groups in this example: storage owns the bucket lifecycle rule, and `cron.create` schedules the sweep that invokes the service's field-service endpoint. The code uses plain REST, so there is no SDK dependency to hide the request boundary.

## Start with the decision

`retention_decision` accepts three typed objects: `WorkOrderPhoto`, `DispatchStatus`, and `TechnicianFollowUp`. For a completed follow-up, the expected result is a `RetentionDecision` whose `delete_after` is the latest of their timestamps; a pending follow-up keeps the follow-up due time as the anchor. This is the business choice that the focused test exercises.

The small alternative set was:

- Application cleanup: explicit and easy to inspect, but it makes deletion timing part of service uptime and retry handling.
- A database-only expiry field: useful for records, but it does not govern the photo object itself.
- Bucket lifecycle plus a scheduled sweep: the chosen design, because storage owns object expiry while the scheduled request keeps orchestration explicit.

## Run the local example

From the repository root:

```bash
python3 -m pytest -q
python3 -m src.field_service_lifecycle
```

The local script prints the decision without needing credentials. To configure the remote policy, export `INFRAI_API_KEY` and run the same script; it creates the bucket, applies the lifecycle rule, and creates the daily cron job. Bucket setup is part of startup, so a fresh account follows the same path as an existing one.

The expected local result contains `"work_order_id": "WO-1042"` and a `delete_after` value of `2026-01-05T00:00:00+00:00`.

## One real gotcha

The API envelope is decoded before status handling. An ordinary business rejection is surfaced as `InfraiError` with its code and detail, while a 429 response waits using `Retry-After` when supplied and retries with exponential delay. Writes carry stable request content and the client keeps the retry boundary in one place, which makes the calling pattern readable.

## Files

`src/field_service_lifecycle.py` contains the typed domain decision, the concise HTTP client, and the provisioning entry point. `tests/test_field_service_lifecycle.py` checks the completed-follow-up policy rather than only checking that a helper can be imported.

## Setting up for real use: Fieldservice Object Ttl Lifecycle Fieldservice Python A

That's the minimal version. Before running this for real: The details below apply to Fieldservice Object Ttl Lifecycle Fieldservice Python A.

**Account & key**

**Fieldservice Object Ttl Lifecycle Fieldservice Python A:** The [Infrai console](https://infrai.cc) issues one key that bills every capability together — no second signup when the next feature needs storage or a cron. Account setup and limits: https://docs.infrai.cc.

**Fieldservice Object Ttl Lifecycle Fieldservice Python A: Storage**
- **Fieldservice Object Ttl Lifecycle Fieldservice Python A:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Fieldservice Object Ttl Lifecycle Fieldservice Python A:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.

**Fieldservice Object Ttl Lifecycle Fieldservice Python A: Scheduled / background work**
- **Fieldservice Object Ttl Lifecycle Fieldservice Python A:** Server-side jobs keep running and **consuming credit** — monitor `GET /v1/account/usage` and set an auto-recharge threshold.
- **Fieldservice Object Ttl Lifecycle Fieldservice Python A:** Make handlers idempotent and use the queue's ack/retry so a redelivery doesn't double-process.
