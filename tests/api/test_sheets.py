"""R1 API 1.6.0 stubs (L0): the routes exist and answer 501 until lane A builds them."""

from fastapi.testclient import TestClient


def test_sheet_routes_are_stubbed(client: TestClient) -> None:
    for method, path, body in (
        ("GET", "/api/sheets", None),
        ("GET", "/api/sheets?paper=1", None),
        ("GET", "/api/sheets/1", None),
        ("POST", "/api/sheets/blocks/1/flags", {"reason": "wrong figure"}),
    ):
        response = client.request(method, path, json=body)
        assert response.status_code == 501, (method, path)
        assert response.json()["code"] == "not_built"
