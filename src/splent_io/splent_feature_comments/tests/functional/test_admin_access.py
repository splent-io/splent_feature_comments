"""Only the panel's accounts moderate the comments.

The moderation screens only asked for a login, so any registered account
could read every comment with its author's email, approve the ones held
back and delete the rest, and the sidebar offered the link to everyone.
Staff and admins get in, a plain account gets 403 and an anonymous visitor
is sent to log in, while leaving a comment and the thread's styles open
without an account. Another feature can decide for these screens with an
access policy, and the sidebar link follows it.

Every test here runs without the access policies other features register at
startup, so the product's own policies cannot open or close these screens
behind the test's back. They come back when each test ends.
"""

import re
from datetime import datetime, timedelta

import pytest
from flask import Flask
from flask_login import login_user

from splent_framework.db import db
from splent_framework.decorators.decorators import register_access_policy
from splent_io.splent_feature_auth.models import User
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_comments import comments_bp
from splent_io.splent_feature_comments.models import Comment
from splent_io.splent_feature_post.models import Post

pytestmark = pytest.mark.usefixtures("no_access_policies")

PACKAGE = "splent_io.splent_feature_comments"

# The start of every feature's package, a refiner's included.
FEATURE_PACKAGES = "splent_io.splent_feature_"

# A file the blueprint's assets route serves.
ASSET = {"subfolder": "css", "filename": "comments.css"}

# What a visitor leaves under a post, and the page the form was on.
VISITOR_FORM = {"author_name": "Ana", "content": "Left without an account"}
REFERRER = "http://localhost/2026/01/01/open-to-comments/"


def _untouched():
    """The comment is still there and still held back."""
    return [(c.content, c.approved) for c in Comment.query.all()] == [
        ("Held for moderation", False)
    ]


def _approved(comment_id):
    return db.session.get(Comment, comment_id).approved is True


def _deleted(comment_id):
    return db.session.get(Comment, comment_id) is None


def _taken_and_back_to_the_post(response):
    return response.headers["Location"] == REFERRER and [
        c.content for c in Comment.query.all()
    ] == [VISITOR_FORM["content"]]


# Every admin route of the feature, what a panel account gets back and, for
# a POST, what it must have changed. The id in a rule is replaced with a
# real comment, held for moderation. test_every_route_is_classified keeps
# the list complete, so a new route cannot skip these checks.
ADMIN_ENDPOINTS = [
    ("GET", "/admin/comments", 200, None),
    ("POST", "/admin/comments/<int:comment_id>/approve", 302, _approved),
    ("POST", "/admin/comments/<int:comment_id>/delete", 302, _deleted),
]

# Every other rule the feature serves, open to everyone, what a visitor
# without an account gets back and, for a POST, what it must have done. The
# id is replaced with a public post whose comments are open. The assets
# route is the framework's and serves the thread's styles to every visitor.
PUBLIC_ENDPOINTS = [
    ("POST", "/comments/<int:post_id>", 302, _taken_and_back_to_the_post),
    ("GET", "/comments/<subfolder>/<path:filename>", 200, None),
]


def _ids(endpoint):
    method, rule, *_ = endpoint
    return f"{method} {rule}"


def _in_package(module):
    return module == PACKAGE or module.startswith(PACKAGE + ".")


def _served(app):
    """(method, rule) for every rule this feature serves.

    A rule counts when its endpoint is on this feature's blueprint or its
    view lives in this feature's package. The endpoint brings in the assets
    route, whose view is the framework's BaseBlueprint, and the module
    brings in any rule the feature adds to the app outside the blueprint.
    A view from another feature's package is left out even on this
    blueprint. A refiner adds it through extends.routes, and its own suite
    classifies it.
    """
    served = set()
    for rule in app.url_map.iter_rules():
        module = getattr(app.view_functions[rule.endpoint], "__module__", "") or ""
        ours = rule.endpoint.startswith(comments_bp.name + ".") or _in_package(module)
        refined = module.startswith(FEATURE_PACKAGES) and not _in_package(module)
        if ours and not refined:
            for method in rule.methods - {"HEAD", "OPTIONS"}:
                served.add((method, rule.rule))
    return served


def _address(rule, **values):
    """The rule with each <converter:name> replaced by values[name]."""
    return re.sub(
        r"<(?:[^:>]+:)?([^>]+)>", lambda match: str(values[match.group(1)]), rule
    )


def _account(test_client, email, role):
    with test_client.application.app_context():
        user = UserRepository().create(
            email=email, password="analytical", active=True, role=role
        )
        return user.id


def _sign_in_as(test_client, user_id):
    with test_client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


def _sign_in(test_client, role):
    _sign_in_as(
        test_client, _account(test_client, f"{role}-comments@example.com", role)
    )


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
    """Send the request against a fresh comment and return it with its id."""
    comment_id = _held_comment(test_client)
    url = re.sub(r"<[^>]+>", str(comment_id), rule)
    if method == "POST":
        return test_client.post(url), comment_id
    return test_client.get(url), comment_id


def _public_call(test_client, method, rule):
    """Send the request for a post published yesterday, open to comments."""
    with test_client.application.app_context():
        post = Post(
            title="Open to comments",
            slug="open-to-comments",
            status="published",
            comment_status="open",
            published_at=datetime.utcnow() - timedelta(days=1),
        )
        db.session.add(post)
        db.session.commit()
        url = _address(rule, post_id=post.id, **ASSET)
    if method == "POST":
        return test_client.post(url, data=VISITOR_FORM, headers={"Referer": REFERRER})
    return test_client.open(url, method=method)


def _sidebar_link(test_client, user_id):
    from splent_io.splent_feature_comments.hooks import comments_sidebar_link

    with test_client.application.test_request_context():
        login_user(db.session.get(User, user_id))
        return comments_sidebar_link()


@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_anonymous_is_sent_to_log_in(test_client, endpoint):
    method, rule, *_ = endpoint
    response, _comment_id = _call(test_client, method, rule)
    assert response.status_code == 302
    assert "login" in response.headers["Location"]
    with test_client.application.app_context():
        assert _untouched()


@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_a_plain_account_is_refused(test_client, endpoint):
    method, rule, *_ = endpoint
    _sign_in(test_client, "user")
    response, _comment_id = _call(test_client, method, rule)
    assert response.status_code == 403
    with test_client.application.app_context():
        assert _untouched()


@pytest.mark.parametrize("role", ["staff", "admin"])
@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_a_panel_account_gets_in(test_client, endpoint, role):
    method, rule, expected, changed = endpoint
    _sign_in(test_client, role)
    response, comment_id = _call(test_client, method, rule)
    assert response.status_code == expected
    if expected == 302:
        assert "login" not in response.headers["Location"]
    with test_client.application.app_context():
        if changed is None:
            # A GET only reads.
            assert _untouched()
        else:
            assert changed(comment_id)


@pytest.mark.parametrize("endpoint", PUBLIC_ENDPOINTS, ids=_ids)
def test_a_public_route_opens_without_an_account(test_client, monkeypatch, endpoint):
    method, rule, expected, done = endpoint
    # A blank Turnstile secret keeps a captcha feature from vetoing a request
    # that carries no token. This test is about who may send it.
    monkeypatch.setitem(test_client.application.config, "TURNSTILE_SECRET_KEY", "")
    response = _public_call(test_client, method, rule)
    assert response.status_code == expected
    if expected == 302:
        assert "login" not in response.headers["Location"]
    if done is not None:
        with test_client.application.app_context():
            assert done(response)


def test_every_route_is_classified(test_app):
    """A new route of any kind fails here until it joins one of the two lists."""
    served = _served(test_app)
    gated = {(method, rule) for method, rule, *_ in ADMIN_ENDPOINTS}
    public = {(method, rule) for method, rule, *_ in PUBLIC_ENDPOINTS}
    assert all(rule.startswith("/admin") for _, rule in gated)
    assert not any(rule.startswith("/admin") for _, rule in public)
    assert sorted(served - gated - public) == [], "classify these routes"
    assert sorted((gated | public) - served) == [], "these routes are gone"


@pytest.mark.usefixtures("test_app")
def test_a_view_a_refiner_adds_is_left_to_its_own_suite():
    """A view from another feature's package on this blueprint is left out.

    The refiner's package starts as this one does, as a refiner's often
    does, so only this package and its modules count as the feature's own.
    The feature's views and the assets route stay in.
    """
    app = Flask(__name__)
    app.register_blueprint(comments_bp)

    def refined():
        return ""

    refined.__module__ = PACKAGE + "_refined.routes"
    app.add_url_rule("/admin/comments/refined", f"{comments_bp.name}.refined", refined)
    served = _served(app)
    assert ("GET", "/admin/comments/refined") not in served
    assert ("GET", "/admin/comments") in served
    assert ("GET", "/comments/<subfolder>/<path:filename>") in served


@pytest.mark.parametrize(
    "role, shown", [("user", False), ("staff", True), ("admin", True)]
)
def test_the_sidebar_link_is_only_for_the_panel(test_client, role, shown):
    user_id = _account(test_client, f"sidebar-{role}-comments@example.com", role)
    assert ("/admin/comments" in _sidebar_link(test_client, user_id)) is shown


def test_an_access_policy_decides_for_the_screens_and_the_link(
    test_client, no_access_policies
):
    moderator_id = _account(test_client, "moderator-comments@example.com", "user")
    staff_id = _account(test_client, "staff-kept-out-comments@example.com", "staff")

    def moderators(user, endpoint, view_args):
        if user.id == moderator_id:
            return True
        if user.id == staff_id:
            return False
        return None

    # Registered inside no_access_policies, so it goes when the test ends and
    # the policies other features registered at startup come back.
    register_access_policy("comments.admin", moderators)

    # A plain account the policy lets in sees the link and opens the screen.
    assert "/admin/comments" in _sidebar_link(test_client, moderator_id)
    _sign_in_as(test_client, moderator_id)
    assert test_client.get("/admin/comments").status_code == 200

    # A staff account the policy refuses gets no link, and 403.
    assert _sidebar_link(test_client, staff_id) == ""
    _sign_in_as(test_client, staff_id)
    assert test_client.get("/admin/comments").status_code == 403
