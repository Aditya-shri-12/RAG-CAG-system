"""Fail-closed Access Control List (ACL) evaluation for grounded caching."""

from veritasroute.domain.models import UserContext


def is_user_authorized(
    user_ctx: UserContext | None,
    required_acls_per_doc: list[list[str]],
) -> tuple[bool, str]:
    """Verify whether a user is permitted to view EVERY source document cited by an answer.

    Semantics:
    - Fail-closed: missing user context, empty user_id, missing doc ACL list, or any empty
      per-document ACL list rejects access immediately.
    - Within a single document, having ``"public"`` OR at least one matching token grants
      read access to that document.
    - Across multiple cited documents, the caller must be authorized for ALL of them.
    """
    if user_ctx is None or not user_ctx.user_id.strip():
        return False, "missing_user_context"

    if not required_acls_per_doc:
        return False, "missing_source_acls"

    caller_tokens = {tok.strip() for tok in user_ctx.acl_tokens if tok.strip()}

    for idx, doc_acls in enumerate(required_acls_per_doc):
        normalized_doc_acls = {tok.strip() for tok in doc_acls if tok.strip()}
        if not normalized_doc_acls:
            return False, f"empty_doc_acl_at_index_{idx}"

        if "public" in normalized_doc_acls:
            continue

        if not caller_tokens:
            return False, "caller_has_no_acl_tokens"

        if not (caller_tokens & normalized_doc_acls):
            return False, f"acl_denied_for_doc_index_{idx}"

    return True, "authorized"
