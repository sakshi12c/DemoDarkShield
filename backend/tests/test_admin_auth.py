import jwt
from fastapi import FastAPI, Depends
from fastapi.testclient import TestClient
from auth import require_admin, hash_password, verify_password


def make_client():
    app = FastAPI()
    @app.get("/api/admin/protected")
    async def protected(admin=Depends(require_admin)):
        return {"email": admin["email"], "role": admin["role"]}
    return TestClient(app)


def test_password_is_hashed_and_verifies():
    hashed = hash_password("a-strong-password")
    assert hashed != "a-strong-password"
    assert verify_password("a-strong-password", hashed)
    assert not verify_password("wrong-password", hashed)


def test_admin_route_requires_token(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-secret-with-at-least-32-characters")
    response = make_client().get("/api/admin/protected")
    assert response.status_code == 401


def test_admin_route_accepts_admin_role(monkeypatch):
    secret = "test-secret-with-at-least-32-characters"
    monkeypatch.setenv("JWT_SECRET", secret)
    token = jwt.encode({"sub": "admin@example.com", "role": "admin"}, secret, algorithm="HS256")
    response = make_client().get("/api/admin/protected", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["role"] == "admin"


def test_admin_route_rejects_non_admin_role(monkeypatch):
    secret = "test-secret-with-at-least-32-characters"
    monkeypatch.setenv("JWT_SECRET", secret)
    token = jwt.encode({"sub": "guest@example.com", "role": "user"}, secret, algorithm="HS256")
    response = make_client().get("/api/admin/protected", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403
