from app.auth.passwords import hash_password, verify_password
from app.auth.tokens import SESSION_PREFIX, hash_token, new_token


def test_hash_is_argon2_and_never_the_password():
    h = hash_password("my secret pw")
    assert h.startswith("$argon2")
    assert "my secret pw" not in h


def test_verify_accepts_only_the_right_password():
    h = hash_password("my secret pw")
    assert verify_password(h, "my secret pw")
    assert not verify_password(h, "my secret pW")
    assert not verify_password(h, "")


def test_verify_refuses_missing_or_broken_hashes():
    assert not verify_password(None, "anything")
    assert not verify_password("not-a-hash", "anything")


def test_tokens_are_random_and_only_their_hash_is_kept():
    raw1, h1 = new_token(SESSION_PREFIX)
    raw2, h2 = new_token(SESSION_PREFIX)
    assert raw1 != raw2 and h1 != h2
    assert raw1.startswith(SESSION_PREFIX) and len(raw1) > 40
    assert h1 == hash_token(raw1) and raw1 not in h1
