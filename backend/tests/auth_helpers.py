from app.auth import create_session


def login(db, user_id) -> dict:
    """Headers for a signed-in session of an existing user, without going through the password flow."""
    return {"Authorization": f"Bearer {create_session(db, user_id, 1)}"}
