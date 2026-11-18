from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.inventory_completion import require_price_list_branch_scope


def test_branch_scoped_staff_cannot_create_or_edit_organization_wide_price_lists():
    membership = SimpleNamespace(branch_scope="branch-a", _active_branch_id=None)
    with pytest.raises(HTTPException) as denied:
        require_price_list_branch_scope(membership, None)
    assert denied.value.status_code == 403


def test_branch_scoped_staff_can_manage_only_their_assigned_branch_price_list():
    membership = SimpleNamespace(branch_scope="branch-a", _active_branch_id=None)
    require_price_list_branch_scope(membership, "branch-a")
    with pytest.raises(HTTPException) as denied:
        require_price_list_branch_scope(membership, "branch-b")
    assert denied.value.status_code == 404


def test_organization_wide_members_can_manage_global_price_lists():
    membership = SimpleNamespace(branch_scope="*", _active_branch_id=None)
    require_price_list_branch_scope(membership, None)
    require_price_list_branch_scope(membership, "branch-b")


def test_selected_branch_narrows_even_an_unrestricted_membership_for_price_list_writes():
    membership = SimpleNamespace(branch_scope="*", _active_branch_id="branch-a")
    with pytest.raises(HTTPException) as denied:
        require_price_list_branch_scope(membership, None)
    assert denied.value.status_code == 403
    require_price_list_branch_scope(membership, "branch-a")
    with pytest.raises(HTTPException) as other:
        require_price_list_branch_scope(membership, "branch-b")
    assert other.value.status_code == 404
