from datetime import datetime, timezone, timedelta

def flow_by_day_hour(rows: list[dict]) -> dict[str, int]:
    if not rows:
        return {}

    valid_vehicle_types = {"car", "bus", "taxi", "truck", "bike"}
    valid_directions = {"inbound", "outbound"}
    valid_lanes = {"1", "2", "3"}

    start_date = datetime(2026, 9, 1, tzinfo=timezone(timedelta(hours=8))).date()
    end_date = datetime(2026, 9, 14, tzinfo=timezone(timedelta(hours=8))).date()

    seen_record_ids = set()
    seen_tuples = set()
    result: dict[str, int] = {}

    for row in rows:
        event_time_raw = row.get("event_time")
        if not isinstance(event_time_raw, str):
            continue
        try:
            event_time = datetime.fromisoformat(event_time_raw.replace("Z", "+00:00"))
        except (ValueError, TypeError):
            continue
        if event_time.tzinfo is None:
            continue

        beijing_time = event_time.astimezone(timezone(timedelta(hours=8)))
        beijing_date = beijing_time.date()
        if beijing_date < start_date or beijing_date > end_date:
            continue

        vehicle_type_raw = row.get("vehicle_type")
        direction_raw = row.get("direction")
        lane_no_raw = row.get("lane_no")

        vehicle_type_norm = vehicle_type_raw.strip().lower() if isinstance(vehicle_type_raw, str) else ""
        direction_norm = direction_raw.strip().lower() if isinstance(direction_raw, str) else ""
        lane_no_norm = lane_no_raw.strip() if isinstance(lane_no_raw, str) else ""

        if vehicle_type_norm not in valid_vehicle_types:
            continue
        if direction_norm not in valid_directions:
            continue
        if lane_no_norm not in valid_lanes:
            continue

        segment_id = row.get("segment_id")
        if not isinstance(segment_id, str) or segment_id.strip() == "":
            continue

        detector_id = row.get("detector_id")
        if isinstance(detector_id, str) and detector_id.strip().lower().startswith("sim-"):
            continue

        record_id = row.get("record_id")
        record_id_str = record_id.strip() if isinstance(record_id, str) else ""

        if record_id_str:
            if record_id_str in seen_record_ids:
                continue
            seen_record_ids.add(record_id_str)
        else:
            key_tuple = (
                segment_id,
                detector_id,
                vehicle_type_raw,
                lane_no_raw,
                event_time_raw,
            )
            if key_tuple in seen_tuples:
                continue
            seen_tuples.add(key_tuple)

        bucket = f"{beijing_date.isoformat()}|{beijing_time.hour:02d}"
        result[bucket] = result.get(bucket, 0) + 1

    return result
