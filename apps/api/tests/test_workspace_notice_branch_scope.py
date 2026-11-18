from app.api.workspace_dashboard import _notice_matches_branch_scope


def test_unscoped_notice_remains_visible_to_every_branch_scope():
    assert _notice_matches_branch_scope({}, ["branch-a"]) is True
    assert _notice_matches_branch_scope({}, None) is True


def test_branch_targeted_notice_is_visible_only_to_matching_membership_scope():
    audience = {"branch_ids": ["branch-a"]}
    assert _notice_matches_branch_scope(audience, ["branch-a", "branch-b"]) is True
    assert _notice_matches_branch_scope(audience, ["branch-b"]) is False
    assert _notice_matches_branch_scope(audience, []) is False


def test_unrestricted_membership_can_receive_any_branch_targeted_notice():
    assert _notice_matches_branch_scope({"branch_ids": ["branch-a"]}, None) is True


def test_malformed_or_empty_branch_audience_fails_closed():
    assert _notice_matches_branch_scope({"branch_ids": []}, ["branch-a"]) is False
    assert _notice_matches_branch_scope({"branch_ids": "branch-a"}, ["branch-a"]) is False
    assert _notice_matches_branch_scope(["branch-a"], ["branch-a"]) is False
    assert _notice_matches_branch_scope(None, ["branch-a"]) is False
