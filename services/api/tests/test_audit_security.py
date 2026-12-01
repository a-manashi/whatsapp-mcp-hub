from sqlalchemy import delete

from packages.backend.common.config import get_settings
from packages.backend.database.models import AuditLog, AuthSession, RefreshToken, User
from packages.backend.database.session import build_database_url, create_session_factory
from packages.backend.use_cases.audit import write_audit
from fastapi.testclient import TestClient
from sqlalchemy import select
from uuid import UUID, uuid4

from services.api.app.main import create_app


def test_audit_metadata_is_allowlisted_and_secrets_are_excluded() -> None:
    settings = get_settings()
    factory = create_session_factory(
        build_database_url(
            "127.0.0.1",
            settings.database_port,
            settings.database_name,
            settings.database_user,
            settings.database_password,
        )
    )
    with factory() as session:
        session.execute(delete(AuditLog).where(AuditLog.action == "security.test"))
        record = write_audit(
            session,
            action="security.test",
            target_type="test",
            target_id="test-target",
            metadata={
                "status": "safe",
                "role": "MEMBER",
                "password": "must-not-store",
                "access_token": "must-not-store",
                "refresh_token": "must-not-store",
                "cookie": "must-not-store",
            },
        )
        session.commit()
        assert record.metadata_json == {"status": "safe", "role": "MEMBER"}


def test_mandatory_audit_events_exist_after_real_http_operations() -> None:
    client = TestClient(create_app())
    email = f"audit-{uuid4().hex}@example.com"
    settings = get_settings()
    factory = create_session_factory(
        build_database_url(
            "127.0.0.1",
            settings.database_port,
            settings.database_name,
            settings.database_user,
            settings.database_password,
        )
    )
    with factory() as session:
        prior_failure_ids = set(
            session.scalars(
                select(AuditLog.id).where(AuditLog.action == "auth.login.failure")
            ).all()
        )

    register = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123",
            "first_name": "Audit",
            "last_name": "User",
        },
    )
    assert register.status_code == 201
    actor_id = UUID(register.json()["id"])

    failed_login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "WrongPassword123"},
    )
    assert failed_login.status_code == 401

    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123"},
    )
    assert login.status_code == 200
    access = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {access}"}
    auth_session_id = UUID(client.get("/api/v1/auth/sessions", headers=headers).json()[0]["id"])

    organization = client.post(
        "/api/v1/organizations",
        json={"name": "Audit Org", "slug": f"audit-{uuid4().hex[:8]}"},
        headers=headers,
    )
    assert organization.status_code == 201
    organization_id = UUID(organization.json()["id"])

    update = client.patch(
        f"/api/v1/organizations/{organization_id}",
        json={"name": "Audit Org Updated"},
        headers=headers,
    )
    assert update.status_code == 200

    suspension = client.patch(
        f"/api/v1/organizations/{organization_id}",
        json={"status": "suspended"},
        headers=headers,
    )
    assert suspension.status_code == 200

    csrf = client.cookies.get("whatsapp_csrf")
    logout = client.post(
        "/api/v1/auth/logout",
        headers={
            "Authorization": f"Bearer {access}",
            "Origin": "http://127.0.0.1:5173",
            "X-CSRF-Token": csrf or "",
        },
    )
    assert logout.status_code == 200

    with factory() as session:
        actor_records = session.scalars(
            select(AuditLog).where(AuditLog.actor_user_id == actor_id)
        ).all()
        new_failures = [
            record
            for record in session.scalars(
                select(AuditLog).where(AuditLog.action == "auth.login.failure")
            ).all()
            if record.id not in prior_failure_ids
        ]
        organization_records = session.scalars(
            select(AuditLog).where(AuditLog.organization_id == organization_id)
        ).all()

        registration = next(r for r in actor_records if r.action == "auth.registration")
        login_success = next(r for r in actor_records if r.action == "auth.login.success")
        logout_event = next(r for r in actor_records if r.action == "auth.logout")
        failed_login = new_failures[0]
        assert len(new_failures) == 1
        assert registration.target_type == "user"
        assert registration.target_id == str(actor_id)
        assert registration.organization_id is None
        assert registration.metadata_json == {"status": "registered"}
        assert login_success.target_type == "auth_session"
        assert login_success.target_id == str(auth_session_id)
        assert login_success.metadata_json == {"status": "success"}
        assert failed_login.target_type == "user"
        assert failed_login.target_id is None
        assert failed_login.actor_user_id is None
        assert failed_login.metadata_json == {"status": "failure"}
        assert logout_event.target_type == "auth_session"
        assert logout_event.target_id == str(auth_session_id)
        assert logout_event.metadata_json == {
            "session_id": str(auth_session_id),
            "status": "revoked",
        }

        for action in (
            "organization.created",
            "organization.updated",
            "organization.suspended",
        ):
            event = next(r for r in organization_records if r.action == action)
            assert event.actor_user_id == actor_id
            assert event.organization_id == organization_id
            assert event.target_type == "organization"
            assert event.target_id == str(organization_id)

        records_to_check = [registration, login_success, failed_login, logout_event]
        records_to_check.extend(
            r
            for r in organization_records
            if r.action
            in {
                "organization.created",
                "organization.updated",
                "organization.suspended",
            }
        )
        secret_keys = {"password", "otp", "access_token", "refresh_token", "secret"}
        for record in records_to_check:
            assert record.created_at is not None
            assert not (secret_keys & set(record.metadata_json))


def test_membership_and_ownership_audit_events_exist() -> None:
    client = TestClient(create_app())
    owner_email = f"audit-owner-{uuid4().hex}@example.com"
    member_email = f"audit-member-{uuid4().hex}@example.com"

    for email in (owner_email, member_email):
        registered = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": "StrongPassword123",
                "first_name": "Audit",
                "last_name": "Member",
            },
        )
        assert registered.status_code == 201

    owner_login = client.post(
        "/api/v1/auth/login",
        json={"email": owner_email, "password": "StrongPassword123"},
    )
    assert owner_login.status_code == 200
    owner_headers = {"Authorization": f"Bearer {owner_login.json()['access_token']}"}

    organization = client.post(
        "/api/v1/organizations",
        json={"name": "Audit Members", "slug": f"audit-members-{uuid4().hex[:8]}"},
        headers=owner_headers,
    )
    assert organization.status_code == 201
    organization_id = UUID(organization.json()["id"])

    membership = client.post(
        f"/api/v1/organizations/{organization_id}/members",
        json={"email": member_email, "role": "MEMBER"},
        headers=owner_headers,
    )
    assert membership.status_code == 201
    membership_id = UUID(membership.json()["id"])

    second_email = f"audit-remove-{uuid4().hex}@example.com"
    second_registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": second_email,
            "password": "StrongPassword123",
            "first_name": "Audit",
            "last_name": "Removal",
        },
    )
    assert second_registered.status_code == 201
    second_membership = client.post(
        f"/api/v1/organizations/{organization_id}/members",
        json={"email": second_email, "role": "MEMBER"},
        headers=owner_headers,
    )
    assert second_membership.status_code == 201
    second_membership_id = UUID(second_membership.json()["id"])

    removal = client.delete(
        f"/api/v1/organizations/{organization_id}/members/{second_membership_id}",
        headers=owner_headers,
    )
    assert removal.status_code == 204

    role_change = client.patch(
        f"/api/v1/organizations/{organization_id}/members/{membership_id}",
        json={"role": "ADMIN"},
        headers=owner_headers,
    )
    assert role_change.status_code == 200

    transfer = client.post(
        f"/api/v1/organizations/{organization_id}/transfer-ownership",
        json={"target_membership_id": str(membership_id)},
        headers=owner_headers,
    )
    assert transfer.status_code == 200

    actor_id = UUID(owner_login.json()["user"]["id"])
    settings = get_settings()
    factory = create_session_factory(
        build_database_url(
            "127.0.0.1",
            settings.database_port,
            settings.database_name,
            settings.database_user,
            settings.database_password,
        )
    )
    with factory() as session:
        events = session.scalars(
            select(AuditLog).where(
                AuditLog.actor_user_id == actor_id,
                AuditLog.organization_id == organization_id,
                AuditLog.action.in_(
                    [
                        "organization.membership.created",
                        "organization.membership.role_changed",
                        "organization.membership.removed",
                        "organization.ownership.transferred",
                    ]
                ),
            )
        ).all()
        actions = [event.action for event in events]
        assert actions.count("organization.membership.created") == 2
        assert actions.count("organization.membership.role_changed") == 1
        assert actions.count("organization.membership.removed") == 1
        assert actions.count("organization.ownership.transferred") == 1
        expected_targets = {
            "organization.membership.created": {str(membership_id), str(second_membership_id)},
            "organization.membership.role_changed": {str(membership_id)},
            "organization.membership.removed": {str(second_membership_id)},
            "organization.ownership.transferred": {str(membership_id)},
        }
        for action, target_ids in expected_targets.items():
            action_events = [event for event in events if event.action == action]
            assert {event.target_id for event in action_events} == target_ids
            assert all(event.target_type == "organization_membership" for event in action_events)
            assert all(event.created_at is not None for event in action_events)
            assert all(
                not (
                    {"password", "otp", "access_token", "refresh_token", "secret"}
                    & set(event.metadata_json)
                )
                for event in action_events
            )
        for event in events:
            if event.action == "organization.membership.created":
                assert event.metadata_json == {
                    "membership_id": event.target_id,
                    "role": "MEMBER",
                }
            elif event.action == "organization.membership.role_changed":
                assert event.metadata_json == {
                    "membership_id": event.target_id,
                    "role": "ADMIN",
                }
            elif event.action == "organization.membership.removed":
                assert event.metadata_json == {
                    "membership_id": event.target_id,
                    "status": "removed",
                }
            elif event.action == "organization.ownership.transferred":
                assert event.metadata_json == {
                    "membership_id": event.target_id,
                    "role": "OWNER",
                }


def test_refresh_reuse_audit_event_exists_after_real_http_replay() -> None:
    client = TestClient(create_app())
    email = f"audit-refresh-{uuid4().hex}@example.com"
    settings = get_settings()
    factory = create_session_factory(
        build_database_url(
            "127.0.0.1",
            settings.database_port,
            settings.database_name,
            settings.database_user,
            settings.database_password,
        )
    )
    with factory() as session:
        prior_reuse_ids = set(
            session.scalars(
                select(AuditLog.id).where(AuditLog.action == "auth.refresh.reuse")
            ).all()
        )
    registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123",
            "first_name": "Refresh",
            "last_name": "Audit",
        },
    )
    assert registered.status_code == 201
    actor_id = UUID(registered.json()["id"])
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123"},
    )
    assert login.status_code == 200
    session_id = UUID(
        client.get(
            "/api/v1/auth/sessions",
            headers={"Authorization": f"Bearer {login.json()['access_token']}"},
        ).json()[0]["id"]
    )
    original_refresh = client.cookies.get("whatsapp_refresh")
    csrf = client.cookies.get("whatsapp_csrf")
    assert original_refresh is not None
    assert csrf is not None

    headers = {"Origin": "http://127.0.0.1:5173", "X-CSRF-Token": csrf}
    rotated = client.post("/api/v1/auth/refresh", headers=headers)
    assert rotated.status_code == 200
    replay = client.post(
        "/api/v1/auth/refresh",
        headers=headers,
        cookies={"whatsapp_refresh": original_refresh, "whatsapp_csrf": csrf},
    )
    assert replay.status_code == 401

    with factory() as session:
        records = session.scalars(
            select(AuditLog).where(
                AuditLog.action == "auth.refresh.reuse",
                AuditLog.source_ip == "testclient",
            )
        ).all()
        new_records = [record for record in records if record.id not in prior_reuse_ids]
        assert len(new_records) == 1
        event = new_records[0]
        user = session.get(User, actor_id)
        auth_session = session.get(AuthSession, session_id)
        assert user is not None
        assert auth_session is not None and auth_session.revoked_at is not None
        tokens = session.scalars(
            select(RefreshToken).where(RefreshToken.session_id == session_id)
        ).all()
        assert tokens and all(token.revoked_at is not None for token in tokens)
        assert event.actor_user_id == actor_id
        assert event.organization_id is None
        assert event.target_type == "refresh_token"
        assert event.target_id is not None
        assert event.metadata_json == {
            "session_id": str(session_id),
            "status": "family_revoked",
        }
        assert event.created_at is not None


def test_http_session_deletion_commits_revocation_and_audit_together() -> None:
    client = TestClient(create_app())
    email = f"audit-session-delete-{uuid4().hex}@example.com"
    registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123",
            "first_name": "Session",
            "last_name": "Audit",
        },
    )
    assert registered.status_code == 201
    actor_id = UUID(registered.json()["id"])
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123"},
    )
    assert login.status_code == 200
    access = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {access}"}
    sessions = client.get("/api/v1/auth/sessions", headers=headers)
    assert sessions.status_code == 200
    session_id = UUID(sessions.json()[0]["id"])

    deletion = client.delete(f"/api/v1/auth/sessions/{session_id}", headers=headers)
    assert deletion.status_code == 204
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401

    settings = get_settings()
    factory = create_session_factory(
        build_database_url(
            "127.0.0.1",
            settings.database_port,
            settings.database_name,
            settings.database_user,
            settings.database_password,
        )
    )
    with factory() as session:
        auth_session = session.get(AuthSession, session_id)
        assert auth_session is not None
        assert auth_session.revoked_at is not None
        tokens = session.scalars(
            select(RefreshToken).where(RefreshToken.session_id == session_id)
        ).all()
        assert tokens
        assert all(token.revoked_at is not None for token in tokens)
        records = session.scalars(
            select(AuditLog).where(
                AuditLog.action == "auth.session.revoked",
                AuditLog.target_id == str(session_id),
            )
        ).all()
        assert len(records) == 1
        event = records[0]
        assert event.actor_user_id == actor_id
        assert event.organization_id is None
        assert event.target_type == "auth_session"
        assert event.target_id == str(session_id)
        assert event.metadata_json == {
            "session_id": str(session_id),
            "status": "revoked",
        }
        assert event.created_at is not None
