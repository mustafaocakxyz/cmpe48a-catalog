import hmac
import json
import os
from datetime import datetime, timezone

from google.cloud import storage


def log_activity(request):
    """Save a short note that an item was created.

    Cloud Functions calls this once per HTTP request.
    """
    expected = os.environ.get("FUNCTION_TOKEN", "")
    provided = request.headers.get("X-Log-Token", "")
    if not expected or not hmac.compare_digest(provided, expected):
        return ("unauthorized", 401)

    data = request.get_json(silent=True) or {}
    record = {
        "item_id": data.get("id"),
        "name": data.get("name"),
        "at": datetime.now(timezone.utc).isoformat(),
    }
    stamp = record["at"].replace(":", "").replace("+", "")
    name = f"creates/{record['item_id']}-{stamp}.json"
    bucket = storage.Client().bucket(os.environ["BUCKET"])
    bucket.blob(name).upload_from_string(
        json.dumps(record),
        content_type="application/json",
    )
    return ({"stored": True, "object": name}, 200)
