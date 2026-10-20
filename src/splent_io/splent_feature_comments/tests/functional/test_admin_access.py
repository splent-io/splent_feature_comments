"""Only the panel's accounts moderate the comments.

The moderation screens only asked for a login, so any registered account
could read every comment with its author's email, approve the ones held
back and delete the rest, and the sidebar offered the link to everyone.
Staff and admins get in, a plain account gets 403 and an anonymous visitor
is sent to log in. Leaving a comment stays public.
"""

import re

import pytest
from flask_login import login_user

from splent_framework.db import db
from splent_io.splent_feature_auth.models import User
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_comments.models import Comment
from splent_io.splent_feature_post.models import Post

# Every admin route of the feature and what a panel account gets back. The
# id in a rule is replaced with a real comment, held for moderation.
# test_every_admin_route_is_listed keeps the list complete, so a new route
# cannot skip these checks.
ADMIN_ENDPOINTS = [
    ("GET", "/admin/comments", 200),
    ("POST", "/admin/comments/<int:comment_id>/approve", 302),
    ("POST", "/admin/comments/<int:comment_id>/delete", 302),
]


def _ids(endpoint):
    method, rule, _ = endpoint
    return f"{method} {rule}"


def _account(test_client, email, role):
    with test_client.application.app_context():
        user = UserRepository().create(
            email=email, password="analytical", active=True, role=role
        )
        return user.id


def _sign_in(test_client, role):
    user_id = _account(test_client, f"{role}-comments@example.com", role)
    with test_client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


def _held_comment(test_client):
    with test_client.application.app_context():
        post = Post(title="Commented", slug="commented", status="published")
        db.session.add(post)
        db.session.flush()
        comment = Comment(
            post_id=post.id,
            author_name="Visitor",
            author_email="visitor@example.com",
            content="Held for moderation",
            approved=False,
        )
        db.session.add(comment)
        db.session.commit()
        return comment.id


def _call(test_client, method, rule):
    url = re.sub(r"<[^>]+>", str(_held_comment(test_client)), rule)
    if method == "POST":
        return test_client.post(url)
    return test_client.get(url)


@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_anonymous_is_sent_to_log_in(test_client, endpoint):
    method, rule, _ = endpoint
    response = _call(test_client, method, rule)
    assert response.status_code == 302
    assert "login" in response.headers["Location"]


@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_a_plain_account_is_refused(test_client, endpoint):
    method, rule, _ = endpoint
    _sign_in(test_client, "user")
    assert _call(test_client, method, rule).status_code == 403
    with test_client.application.app_context():
        # The comment is still there and still held back.
        assert [c.approved for c in Comment.query.all()] == [False]


@pytest.mark.parametrize("role", ["staff", "admin"])
@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_a_panel_account_gets_in(test_client, endpoint, role):
    method, rule, expected = endpoint
    _sign_in(test_client, role)
    response = _call(test_client, method, rule)
    assert response.status_code == expected
    if expected == 302:
        assert "login" not in response.headers["Location"]


def test_every_admin_route_is_listed(test_app):
    served = {
        (method, rule.rule)
        for rule in test_app.url_map.iter_rules()
        if rule.endpoint.startswith("comments.") and rule.rule.startswith("/admin")
        for method in rule.methods - {"HEAD", "OPTIONS"}
    }
    assert served == {(method, rule) for method, rule, _ in ADMIN_ENDPOINTS}


@pytest.mark.parametrize(
    "role, shown", [("user", False), ("staff", True), ("admin", True)]
)
def test_the_sidebar_link_is_only_for_the_panel(test_client, role, shown):
    from splent_io.splent_feature_comments.hooks import comments_sidebar_link

    user_id = _account(test_client, f"sidebar-{role}-comments@example.com", role)
    with test_client.application.test_request_context():
        login_user(db.session.get(User, user_id))
        assert ("/admin/comments" in comments_sidebar_link()) is shown
