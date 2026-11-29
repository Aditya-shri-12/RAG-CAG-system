"""Unit tests for fail-closed ACL evaluation."""

from veritasroute.domain.acl import is_user_authorized
from veritasroute.domain.models import UserContext


def test_acl_fails_closed_on_missing_user_or_metadata() -> None:
    ok, reason = is_user_authorized(None, [["public"]])
    assert not ok
    assert reason == "missing_user_context"

    ok, reason = is_user_authorized(UserContext(user_id=" ", acl_tokens={"public"}), [["public"]])
    assert not ok
    assert reason == "missing_user_context"

    ok, reason = is_user_authorized(UserContext(user_id="u1", acl_tokens={"public"}), [])
    assert not ok
    assert reason == "missing_source_acls"

    ok, reason = is_user_authorized(UserContext(user_id="u1", acl_tokens={"dept:hr"}), [[]])
    assert not ok
    assert reason == "empty_doc_acl_at_index_0"


def test_acl_public_and_multi_doc_intersection() -> None:
    ok, _ = is_user_authorized(UserContext(user_id="guest", acl_tokens=set()), [["public"]])
    assert ok

    sec_user = UserContext(user_id="sec", acl_tokens={"dept:sec"})
    ok, reason = is_user_authorized(sec_user, [["dept:sec"], ["dept:hr"]])
    assert not ok
    assert reason == "acl_denied_for_doc_index_1"

    exec_user = UserContext(user_id="exec", acl_tokens={"dept:sec", "dept:hr"})
    ok, _ = is_user_authorized(exec_user, [["dept:sec"], ["dept:hr"]])
    assert ok
