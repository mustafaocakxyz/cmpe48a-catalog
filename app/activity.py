import json
import os
import urllib.request


def notify_activity(item: dict) -> bool:
    """Tell the Cloud Function that an item was created.

    The item is already saved. A failure here does not undo that save.
    With no function URL, local runs skip the call.
    """
    url = os.environ.get("FUNCTION_URL", "").strip()
    if not url:
        return False
    body = json.dumps(
        {"id": item["id"], "name": item["name"], "price_cents": item["price_cents"], "stock": item["stock"]}
    ).encode()
    headers = {"Content-Type": "application/json"}
    token = os.environ.get("FUNCTION_TOKEN", "").strip()
    if token:
        headers["X-Log-Token"] = token
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return 200 <= response.status < 300
    except Exception:
        return False
