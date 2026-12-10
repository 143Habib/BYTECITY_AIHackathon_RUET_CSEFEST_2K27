from fastapi.testclient import TestClient

from app.main import app


def test_demo_page_served():
    r = TestClient(app).get("/demo")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert "/decide" in r.text and "Night Watch" in r.text
