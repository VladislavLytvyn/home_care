"""Integration tests for user registration and profile endpoints."""
import pytest

REGISTER_URL = "/api/v1/users/register/"
ME_URL = "/api/v1/users/me/"
TOKEN_URL = "/api/v1/auth/token/"


@pytest.mark.django_db
class TestRegister:
    _valid_payload = {
        "username": "newuser",
        "email": "new@example.com",
        "first_name": "Jane",
        "last_name": "Smith",
        "role": "caregiver",
        "password": "Str0ngPass!99",
        "password_confirm": "Str0ngPass!99",
    }

    def test_register_caregiver_returns_201(self, api_client):
        resp = api_client.post(REGISTER_URL, self._valid_payload, format="json")
        assert resp.status_code == 201
        assert resp.data["role"] == "caregiver"

    def test_register_patient_returns_201(self, api_client):
        data = {**self._valid_payload, "username": "newpatient", "role": "patient"}
        resp = api_client.post(REGISTER_URL, data, format="json")
        assert resp.status_code == 201
        assert resp.data["role"] == "patient"

    def test_password_not_returned_in_response(self, api_client):
        resp = api_client.post(REGISTER_URL, self._valid_payload, format="json")
        assert "password" not in resp.data

    def test_duplicate_username_is_rejected(self, api_client, caregiver):
        data = {**self._valid_payload, "username": caregiver.username}
        resp = api_client.post(REGISTER_URL, data, format="json")
        assert resp.status_code == 400

    def test_password_mismatch_returns_400(self, api_client):
        data = {**self._valid_payload, "password_confirm": "WrongPass!99"}
        resp = api_client.post(REGISTER_URL, data, format="json")
        assert resp.status_code == 400
        assert "password" in resp.data

    def test_weak_password_is_rejected(self, api_client):
        data = {**self._valid_payload, "password": "123", "password_confirm": "123"}
        resp = api_client.post(REGISTER_URL, data, format="json")
        assert resp.status_code == 400


@pytest.mark.django_db
class TestMe:
    def test_me_requires_auth(self, api_client):
        resp = api_client.get(ME_URL)
        assert resp.status_code == 401

    def test_me_returns_own_profile(self, auth_client, caregiver):
        resp = auth_client.get(ME_URL)
        assert resp.status_code == 200
        assert resp.data["username"] == caregiver.username
        assert resp.data["role"] == "caregiver"

    def test_me_patch_updates_profile(self, auth_client, caregiver):
        resp = auth_client.patch(ME_URL, {"first_name": "Updated"}, format="json")
        assert resp.status_code == 200
        caregiver.refresh_from_db()
        assert caregiver.first_name == "Updated"

    def test_me_does_not_expose_password(self, auth_client):
        resp = auth_client.get(ME_URL)
        assert "password" not in resp.data


@pytest.mark.django_db
class TestJwtAuth:
    def test_obtain_token_with_valid_credentials(self, api_client, caregiver):
        resp = api_client.post(
            TOKEN_URL,
            {"username": "caregiver1", "password": "testpass123"},
            format="json",
        )
        assert resp.status_code == 200
        assert "access" in resp.data
        assert "refresh" in resp.data

    def test_obtain_token_with_wrong_password_returns_401(self, api_client, caregiver):
        resp = api_client.post(
            TOKEN_URL,
            {"username": "caregiver1", "password": "wrongpassword"},
            format="json",
        )
        assert resp.status_code == 401
