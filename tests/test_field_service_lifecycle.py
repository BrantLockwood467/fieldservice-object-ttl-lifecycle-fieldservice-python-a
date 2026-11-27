from datetime import datetime, timezone

from src.field_service_lifecycle import (
    DispatchStatus,
    TechnicianFollowUp,
    WorkOrderPhoto,
    retention_decision,
)


def test_completed_follow_up_anchors_photo_retention_to_latest_record():
    photo = WorkOrderPhoto("WO-7", "work-orders/WO-7/front.jpg", datetime(2026, 2, 1, tzinfo=timezone.utc))
    dispatch = DispatchStatus("WO-7", "completed", datetime(2026, 2, 4, tzinfo=timezone.utc))
    follow_up = TechnicianFollowUp("WO-7", datetime(2026, 2, 3, tzinfo=timezone.utc), True)

    result = retention_decision(photo, dispatch, follow_up)

    assert result.delete_after == datetime(2026, 2, 4, tzinfo=timezone.utc)
    assert "complete" in result.reason
