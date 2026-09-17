from datetime import timedelta

import mongomock

from app.auth import (
    create_session,
    get_admin_for_session,
    hash_password,
    hash_session_token,
    revoke_session,
    utc_now,
    verify_password,
)


def make_database():
    return mongomock.MongoClient().get_database("test_ai_voice_agent")


def make_admin(database):
    result = database.admin_users.insert_one(
        {
            "email": "owner@example.com",
            "password_hash": hash_password("correct horse battery staple"),
            "business_id": "demo-business",
            "role": "admin",
            "active": True,
        }
    )
    return database.admin_users.find_one({"_id": result.inserted_id})


def test_argon2id_password_verification():
    password_hash = hash_password("correct horse battery staple")

    assert password_hash.startswith("$argon2id$")
    assert verify_password("correct horse battery staple", password_hash)
    assert not verify_password("wrong password", password_hash)


def test_session_is_persisted_as_opaque_hash_and_resolves_admin():
    database = make_database()
    admin = make_admin(database)

    token = create_session(database, admin)
    session = database.sessions.find_one({"token_hash": hash_session_token(token)})

    assert token
    assert "." not in token
    assert session["token_hash"] == hash_session_token(token)
    assert session["token_hash"] != token
    assert get_admin_for_session(database, token)["email"] == admin["email"]


def test_logout_revokes_session():
    database = make_database()
    admin = make_admin(database)
    token = create_session(database, admin)

    revoke_session(database, token)

    assert database.sessions.find_one({"token_hash": hash_session_token(token)})["revoked_at"] is not None
    assert get_admin_for_session(database, token) is None


def test_expired_session_is_rejected():
    database = make_database()
    admin = make_admin(database)
    token = "expired-demo-token"
    database.sessions.insert_one(
        {
            "admin_user_id": admin["_id"],
            "token_hash": hash_session_token(token),
            "created_at": utc_now() - timedelta(hours=2),
            "expires_at": utc_now() - timedelta(hours=1),
            "revoked_at": None,
        }
    )

    assert get_admin_for_session(database, token) is None
