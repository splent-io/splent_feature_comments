"""A comment is taken only on a post the public can read and that is open.

The route answered any POST, and with auto-approve on it published comments
on drafts, on scheduled posts and on posts whose comments are closed. A post
the public cannot read now answers 404, as its permalink does, and a closed
one refuses the comment the way the form refuses the others, with a flash
and a redirect back. Being signed in changes none of it.

The form follows the same rule. The panel's preview of a draft or of a
scheduled post showed it, and sending it answered 404. It now shows only on
a post the public can read, and the preview says where it will be instead.
"""

from datetime import datetime, timedelta

import pytest
from flask import url_for

from splent_framework.db import db
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_comments.models import Comment
from splent_io.splent_feature_post import build_permalink
from splent_io.splent_feature_post.models import Post

FORM = {"author_name": "Ana", "content": "Hola"}

# Where the form was, so a refusal can be seen going back to it.
REFERRER = "http://localhost/2026/01/01/commented/"

VISITORS = ["anonymous", "user", "admin"]


@pytest.fixture(autouse=True)
def _auto_approve_without_captcha(test_app, monkeypatch):
    """Auto-approve on, so a comment that slips through goes live at once.

    A blank Turnstile secret keeps a captcha feature from vetoing the
    request first; these tests are about the post, not the captcha.
    """
    monkeypatch.setitem(test_app.config, "COMMENTS_AUTO_APPROVE", True)
    monkeypatch.setitem(test_app.config, "TURNSTILE_SECRET_KEY", "")


def _visit_as(test_client, visitor):
    if visitor == "anonymous":
        return
    with test_client.application.app_context():
        user = UserRepository().create(
            email=f"{visitor}-commenter@example.com",
            password="analytical",
            active=True,
            role=visitor,
        )
        user_id = user.id
    with test_client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


def _post(test_client, **fields):
    values = {
        "title": "Commented",
        "slug": "commented",
        "status": "published",
        "comment_status": "open",
        "published_at": datetime.utcnow() - timedelta(days=1),
    }
    values.update(fields)
    with test_client.application.app_context():
        post = Post(**values)
        db.session.add(post)
        db.session.commit()
        return post.id


def _comment(test_client, post_id):
    return test_client.post(
        f"/comments/{post_id}", data=FORM, headers={"Referer": REFERRER}
    )


def _stored(test_client):
    with test_client.application.app_context():
        return [(c.author_name, c.approved) for c in Comment.query.all()]


def _flash_categories(test_client):
    with test_client.session_transaction() as session:
        return [category for category, _message in session.get("_flashes", [])]


@pytest.mark.parametrize("visitor", VISITORS)
def test_a_missing_post_answers_404(test_client, visitor):
    _visit_as(test_client, visitor)
    assert _comment(test_client, 4242).status_code == 404
    assert _stored(test_client) == []


@pytest.mark.parametrize(
    "fields",
    [
        {"status": "draft"},
        {"published_at": datetime.utcnow() + timedelta(days=7)},
    ],
    ids=["draft", "scheduled"],
)
@pytest.mark.parametrize("visitor", VISITORS)
def test_a_post_the_public_cannot_read_answers_404(test_client, visitor, fields):
    _visit_as(test_client, visitor)
    post_id = _post(test_client, **fields)
    assert _comment(test_client, post_id).status_code == 404
    assert _stored(test_client) == []


@pytest.mark.parametrize("visitor", VISITORS)
def test_a_post_with_comments_closed_refuses_the_comment(test_client, visitor):
    _visit_as(test_client, visitor)
    post_id = _post(test_client, comment_status="closed")
    response = _comment(test_client, post_id)
    assert response.status_code == 302
    assert response.headers["Location"] == REFERRER
    assert _flash_categories(test_client) == ["danger"]
    assert _stored(test_client) == []


@pytest.mark.parametrize("visitor", VISITORS)
def test_an_open_public_post_takes_the_comment(test_client, visitor):
    _visit_as(test_client, visitor)
    post_id = _post(test_client)
    response = _comment(test_client, post_id)
    assert response.status_code == 302
    assert response.headers["Location"] == REFERRER
    assert _flash_categories(test_client) == ["success"]
    assert _stored(test_client) == [("Ana", True)]


NOT_PUBLIC = [
    {"status": "draft"},
    {"published_at": datetime.utcnow() + timedelta(days=7)},
]

# Where the form would be on a post the public cannot read yet.
FORM_LATER = 'data-comment-form="after-publication"'


def _form_action(post_id):
    return f'action="/comments/{post_id}"'


def _page(test_client, post_id, preview=False):
    app = test_client.application
    with app.test_request_context():
        post = db.session.get(Post, post_id)
        url = (
            url_for("post.admin_preview", post_id=post_id)
            if preview
            else build_permalink(app, post)
        )
    response = test_client.get(url)
    assert response.status_code == 200
    return response.get_data(as_text=True)


@pytest.mark.parametrize("fields", NOT_PUBLIC, ids=["draft", "scheduled"])
def test_the_preview_of_a_post_the_public_cannot_read_has_no_form(
    test_client, no_access_policies, fields
):
    _visit_as(test_client, "staff")
    post_id = _post(test_client, **fields)
    html = _page(test_client, post_id, preview=True)
    assert "comments-thread" in html
    assert 'class="comment-form"' not in html
    assert _form_action(post_id) not in html
    assert FORM_LATER in html


@pytest.mark.parametrize("visitor", VISITORS)
def test_an_open_public_post_shows_the_form(test_client, visitor):
    _visit_as(test_client, visitor)
    post_id = _post(test_client)
    html = _page(test_client, post_id)
    assert _form_action(post_id) in html
    assert FORM_LATER not in html


@pytest.mark.parametrize("visitor", VISITORS)
def test_a_closed_post_shows_no_form(test_client, visitor):
    _visit_as(test_client, visitor)
    post_id = _post(test_client, comment_status="closed")
    html = _page(test_client, post_id)
    assert "comments-thread" in html
    assert _form_action(post_id) not in html
    assert FORM_LATER not in html
