from fastapi.testclient import TestClient
from answerpatch import api


def test_health_and_source_question_maintenance_workflow(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "engine", api.AnswerPatch(tmp_path / "api.db"))
    monkeypatch.setattr(api, "v2_engine", api.AnswerPatchV2(tmp_path / "api.db"))
    client = TestClient(api.app)
    assert client.get("/health").json()["status"] == "ok"
    upload = client.post(
        "/sources",
        files={"file": ("handbook.txt", b"Support is available Monday to Friday.", "text/plain")},
    )
    assert upload.status_code == 200
    assert client.get("/sources").json()[0]["name"] == "handbook"
    answer = client.post("/ask", json={
        "question": "When is support available?", "source": "handbook"
    }).json()
    assert answer["answer_id"]
    assert answer["evidence"]
    assert client.get(f"/answers/{answer['answer_id']}").status_code == 200
    assert len(client.get(f"/answers/{answer['answer_id']}/versions").json()) == 1
    assert client.post("/sources/revise", json={
        "name": "handbook", "content": "Support is available Monday to Saturday."
    }).status_code == 200
    maintenance = client.post(f"/answers/{answer['answer_id']}/maintain").json()
    assert maintenance["status"] == "REVIEW_REQUIRED"
    assert client.get(f"/answers/{answer['answer_id']}/events").json()

def test_v2_claim_and_audit_api(tmp_path, monkeypatch):
    db_path = tmp_path / "v2-api.db"
    monkeypatch.setattr(api, "engine", api.AnswerPatch(db_path))
    monkeypatch.setattr(api, "v2_engine", api.AnswerPatchV2(db_path))
    client = TestClient(api.app)
    api.engine.add_source("policy", "Support is open weekdays.")
    answer = api.engine.create_answer("Hours?", "Support is open weekdays.", "policy")
    registered = client.post(f"/v2/answers/{answer}/claims")
    assert registered.status_code == 200
    assert registered.json()["claims"] == ["Support is open weekdays."]
    assert client.get("/v2/audit/verify").json()["valid"] is True
    assert client.get(f"/v2/audit/events?answer_id={answer}").json()
