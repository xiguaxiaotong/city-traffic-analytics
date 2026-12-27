from datetime import datetime, timezone, timedelta

_BJ_TZ = timezone(timedelta(hours=8))
_START_DATE = datetime(2026, 9, 1).date()
_END_DATE = datetime(2026, 9, 14).date()
_VEHICLE_TYPES = {"car", "bus", "taxi", "truck", "bike"}
_DIRECTIONS = {"inbound", "outbound"}
_LANES = {"1", "2", "3"}


def _parse_event_time(value):
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    try:
        if text.endswith("Z") or text.endswith("z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _norm(value):
    if value is None:
        return ""
    return str(value).strip()


def flow_by_day_hour(rows: list[dict]) -> dict[str, int]:
    result: dict[str, int] = {}
    if not rows:
        return result

    seen_record_ids: set[str] = set()
    seen_tuples: set[tuple] = set()

    for row in rows:
        if not isinstance(row, dict):
            continue

        # R1
        dt = _parse_event_time(row.get("event_time"))
        if dt is None:
            continue

        # R2
        bj_dt = dt.astimezone(_BJ_TZ)
        bj_date = bj_dt.date()
        if bj_date < _START_DATE or bj_date > _END_DATE:
            continue

        # R3
        vehicle_type_raw = row.get("vehicle_type")
        vehicle_type = _norm(vehicle_type_raw).lower()
        if vehicle_type not in _VEHICLE_TYPES:
            continue

        direction = _norm(row.get("direction")).lower()
        if direction not in _DIRECTIONS:
            continue

        lane_no = _norm(row.get("lane_no"))
        if lane_no not in _LANES:
            continue

        # R4
        segment_id = _norm(row.get("segment_id"))
        if not segment_id:
            continue

        # R5
        detector_id = _norm(row.get("detector_id"))
        if detector_id.lower().startswith("sim-"):
            continue

        # R6 / R7
        record_id = _norm(row.get("record_id"))
        if record_id:
            if record_id in seen_record_ids:
                continue
            seen_record_ids.add(record_id)
        else:
            key = (
                segment_id,
                detector_id,
                vehicle_type_raw,
                row.get("lane_no"),
                row.get("event_time"),
            )
            if key in seen_tuples:
                continue
            seen_tuples.add(key)

        bucket = f"{bj_date.isoformat()}|{bj_dt.hour:02d}"
        result[bucket] = result.get(bucket, 0) + 1

    return result
