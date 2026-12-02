from fastapi.testclient import TestClient

from src.app.main import app


def test_outreach_card_ui_is_served_at_ui_and_root():
    client = TestClient(app)

    for path in ("/ui", "/"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/html")
        assert "Outreach companies" in response.text
        assert 'id="theme-toggle"' in response.text
        assert 'data-filter="package"' in response.text
        assert 'data-role-filter="sde"' in response.text
        assert "window.OUTREACH_DATA_URL" in response.text
        assert "fetch(DATA_URL" in response.text
