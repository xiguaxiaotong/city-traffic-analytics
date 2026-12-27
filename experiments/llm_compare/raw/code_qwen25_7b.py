from datetime import datetime, timedelta
from typing import List, Dict

def flow_by_day_hour(rows: List[dict]) -> Dict[str, int]:
    def parse_time(time_str: str) -> datetime:
        try:
            return datetime.fromisoformat(time_str.replace('Z', '+00:00'))
        except ValueError:
            return None

    def normalize_time(dt: datetime) -> datetime:
        return dt.astimezone(tz='Asia/Shanghai')

    def normalize_fields(row: dict) -> dict:
        event_time = parse_time(row['event_time'])
        if not event_time:
            return None
        if normalize_time(event_time).date() < datetime(2026, 9, 1).date() or normalize_time(event_time).date() > datetime(2026, 9, 14).date():
            return None
        vehicle_type = row['vehicle_type'].strip().lower()
        if vehicle_type not in {'car', 'bus', 'taxi', 'truck', 'bike'}:
            return None
        direction = row['direction'].strip().lower()
        if direction not in {'inbound', 'outbound'}:
            return None
        lane_no = int(row['lane_no'].strip())
        if lane_no not in {1, 2, 3}:
            return None
        return {
            'segment_id': row['segment_id'],
            'detector_id': row['detector_id'],
            'vehicle_type': row['vehicle_type'],
            'lane_no': row['lane_no'],
            'event_time': row['event_time']
        }

    def get_key(row: dict) -> str:
        return f"{normalize_time(parse_time(row['event_time'])).strftime('%Y-%m-%d')}|{normalize_time(parse_time(row['event_time'])).hour:02d}"

    valid_rows = []
    seen_record_ids = set()
    seen_keys = set()

    for row in rows:
        normalized_row = normalize_fields(row)
        if not normalized_row:
            continue
        record_id = normalized_row['record_id']
        if record_id and record_id in seen_record_ids:
            continue
        key = get_key(normalized_row)
        if key in seen_keys:
            continue
        seen_record_ids.add(record_id)
        seen_keys.add(key)
        valid_rows.append(normalized_row)

    result = {}
    for row in valid_rows:
        key = get_key(row)
        result[key] = result.get(key, 0) + 1

    return result
