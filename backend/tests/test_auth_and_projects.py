from fastapi.testclient import TestClient

from tests.conftest import register_and_get_headers


def test_unauthenticated_requests_are_rejected(client: TestClient) -> None:
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/projects").status_code == 401
    assert client.post("/api/v1/projects", json={"name": "Blocked"}).status_code == 401


def test_register_login_logout_flow(client: TestClient) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "Owner@Example.com", "full_name": "Alex PM", "password": "Password123!"},
    )
    assert reg.status_code == 201
    assert reg.json()["user"]["email"] == "owner@example.com"

    dup = client.post(
        "/api/v1/auth/register",
        json={"email": "owner@example.com", "full_name": "Alex PM", "password": "Password123!"},
    )
    assert dup.status_code == 409

    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401

    good_login = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": "Password123!"},
    )
    assert good_login.status_code == 200
    token = good_login.json()["access_token"]

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["full_name"] == "Alex PM"


def test_project_crud_and_authorization_isolation(client: TestClient) -> None:
    owner_headers = register_and_get_headers(client, email="alice@example.com", full_name="Alice")
    other_headers = register_and_get_headers(client, email="bob@example.com", full_name="Bob")

    created = client.post(
        "/api/v1/projects",
        headers=owner_headers,
        json={
            "name": "Q4 Sprint Operations",
            "description": "Weekly delivery metrics",
            "reporting_context": "project_management",
        },
    )
    assert created.status_code == 201
    project_id = created.json()["id"]

    # Owner sees project; other user does not
    assert len(client.get("/api/v1/projects", headers=owner_headers).json()) == 1
    assert len(client.get("/api/v1/projects", headers=other_headers).json()) == 0

    # Other user cannot read or mutate project
    assert client.get(f"/api/v1/projects/{project_id}", headers=other_headers).status_code == 403
    assert (
        client.patch(
            f"/api/v1/projects/{project_id}",
            headers=other_headers,
            json={"name": "Hijacked"},
        ).status_code
        == 403
    )

    # Owner can rename and archive
    updated = client.patch(
        f"/api/v1/projects/{project_id}",
        headers=owner_headers,
        json={"name": "Q4 Delivery Updated", "is_archived": True},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Q4 Delivery Updated"
    assert updated.json()["is_archived"] is True
    assert len(client.get("/api/v1/projects", headers=owner_headers).json()) == 0
    assert (
        len(client.get("/api/v1/projects?include_archived=true", headers=owner_headers).json()) == 1
    )
