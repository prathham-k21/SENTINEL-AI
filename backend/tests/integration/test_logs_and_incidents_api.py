"""Integration tests for Milestone 2 log upload, retrieval, filtering, and incident APIs."""

import json
import uuid

from fastapi.testclient import TestClient


def test_upload_plain_text_log_and_inspect_entries_and_incidents(client: TestClient) -> None:
    """End-to-end upload -> parse -> persist -> anomaly detection -> incident retrieval."""
    log_content = "\n".join(
        [
            "2026-12-10 10:00:01 INFO auth-service Service ready",
            "2026-12-10 10:00:02 INFO payment-service Worker started",
            "2026-12-10 10:01:01 ERROR payment-service Database connection timeout",
            "2026-12-10 10:01:02 ERROR payment-service Database connection timeout",
            "2026-12-10 10:01:03 ERROR payment-service Database connection timeout",
            "2026-12-10 10:01:04 CRITICAL payment-service Connection pool exhausted",
        ]
    )

    upload_resp = client.post(
        "/api/v1/logs/upload",
        files={"file": ("payment.log", log_content.encode("utf-8"), "text/plain")},
    )
    assert upload_resp.status_code == 201
    upload_data = upload_resp.json()
    log_file_id = upload_data["log_file"]["id"]
    assert upload_data["log_file"]["original_filename"] == "payment.log"
    assert upload_data["log_file"]["total_entries"] == 6
    assert upload_data["log_file"]["processing_status"] == "completed"
    assert upload_data["processing_summary"]["parsed_entries"] == 6
    assert upload_data["processing_summary"]["skipped_records"] == 0
    assert upload_data["processing_summary"]["incidents_detected"] >= 1

    # List uploaded files
    list_resp = client.get("/api/v1/logs?limit=10&offset=0")
    assert list_resp.status_code == 200
    list_data = list_resp.json()
    assert list_data["pagination"]["total"] == 1
    assert list_data["total_entries_across_files"] == 6

    # Filter entries by service_name and log_level
    detail_resp = client.get(
        f"/api/v1/logs/{log_file_id}?service_name=payment-service&log_level=ERROR&limit=2&offset=0"
    )
    assert detail_resp.status_code == 200
    detail_data = detail_resp.json()
    assert detail_data["pagination"]["total"] == 3
    assert len(detail_data["entries"]) == 2
    assert all(e["log_level"] == "ERROR" for e in detail_data["entries"])
    assert "payment-service" in detail_data["available_services"]

    # Retrieve detected incidents and filter by severity and service
    inc_resp = client.get("/api/v1/incidents?severity=CRITICAL&source_service=payment-service")
    assert inc_resp.status_code == 200
    inc_data = inc_resp.json()
    assert inc_data["pagination"]["total"] >= 1
    incident_id = inc_data["items"][0]["id"]

    # Fetch single incident detail
    single_inc = client.get(f"/api/v1/incidents/{incident_id}")
    assert single_inc.status_code == 200
    assert single_inc.json()["source_service"] == "payment-service"


def test_incident_grouping_merges_across_repeated_uploads(client: TestClient) -> None:
    """Uploading another log with the same open service/category merges rather than duplicating."""
    payload = "\n".join(
        [
            "2026-12-10 11:00:01 ERROR checkout-api Connection timeout to upstream",
            "2026-12-10 11:00:02 ERROR checkout-api Connection timeout to upstream",
            "2026-12-10 11:00:03 ERROR checkout-api Connection timeout to upstream",
        ]
    ).encode("utf-8")

    first = client.post(
        "/api/v1/logs/upload",
        files={"file": ("run1.txt", payload, "text/plain")},
    )
    assert first.status_code == 201
    assert first.json()["processing_summary"]["incidents_detected"] >= 1

    second = client.post(
        "/api/v1/logs/upload",
        files={"file": ("run2.txt", payload, "text/plain")},
    )
    assert second.status_code == 201
    assert second.json()["processing_summary"]["incidents_detected"] == 0
    assert second.json()["processing_summary"]["incidents_updated"] >= 1


def test_upload_json_and_malformed_jsonl_reporting(client: TestClient) -> None:
    """JSON and mixed-validity JSONL uploads report skipped malformed lines explicitly."""
    json_bytes = json.dumps(
        [{"timestamp": "2026-12-10T12:00:00Z", "level": "INFO", "service": "web", "message": "OK"}]
    ).encode("utf-8")
    resp_json = client.post(
        "/api/v1/logs/upload",
        files={"file": ("ok.json", json_bytes, "application/json")},
    )
    assert resp_json.status_code == 201
    assert resp_json.json()["processing_summary"]["parsed_entries"] == 1

    jsonl_bytes = (
        '{"timestamp": "2026-12-10T12:00:01Z", "level": "INFO", "message": "Valid"}\n'
        "{broken json line\n"
    ).encode("utf-8")
    resp_jsonl = client.post(
        "/api/v1/logs/upload",
        files={"file": ("mixed.jsonl", jsonl_bytes, "application/x-ndjson")},
    )
    assert resp_jsonl.status_code == 201
    body = resp_jsonl.json()
    assert body["log_file"]["processing_status"] == "completed_with_errors"
    assert body["processing_summary"]["parsed_entries"] == 1
    assert body["processing_summary"]["skipped_records"] == 1
    assert len(body["processing_summary"]["parsing_errors"]) == 1


def test_unsupported_file_empty_file_and_404_handling(client: TestClient) -> None:
    """Unsupported extensions, disallowed MIME types, empty files, and missing IDs fail cleanly."""
    bad_ext = client.post(
        "/api/v1/logs/upload",
        files={"file": ("exploit.sh", b"echo hi", "text/plain")},
    )
    assert bad_ext.status_code == 400
    assert bad_ext.json()["error"]["code"] == "INVALID_FILE"

    bad_mime = client.post(
        "/api/v1/logs/upload",
        files={"file": ("fake.log", b"abc", "application/x-sh")},
    )
    assert bad_mime.status_code == 400

    empty_file = client.post(
        "/api/v1/logs/upload",
        files={"file": ("empty.log", b"", "text/plain")},
    )
    assert empty_file.status_code == 400

    missing_id = str(uuid.uuid4())
    assert client.get(f"/api/v1/logs/{missing_id}").status_code == 404
    assert client.get(f"/api/v1/incidents/{missing_id}").status_code == 404
