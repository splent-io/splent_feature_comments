"""The inbox comes a page at a time, with a pager under it.

It drew every row there was in one table, however many had come in.
"""

import pytest

from splent_framework.db import db
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_comments.models import Comment
from splent_io.splent_feature_post.models import Post

pytestmark = pytest.mark.usefixtures("no_access_policies")

WORDS = ("Oldest", "Middle", "Newest")


def _three_rows_and_an_admin(test_client):
    with test_client.application.app_context():
        post = Post(title="Paged", slug="paged", status="published")
        db.session.add(post)
        db.session.flush()
        for word in WORDS:
            db.session.add(Comment(post_id=post.id, author_name=word, content="Hello"))
            db.session.commit()
        admin = UserRepository().create(
            email="pages-admin@example.com",
            password="analytical",
            active=True,
            role="admin",
        )
        admin_id = admin.id
    with test_client.session_transaction() as session:
        session["_user_id"] = str(admin_id)
        session["_fresh"] = True


def test_the_inbox_comes_a_page_at_a_time(test_client):
    _three_rows_and_an_admin(test_client)

    first = test_client.get("/admin/comments?per_page=2").get_data(as_text=True)
    second = test_client.get("/admin/comments?per_page=2&page=2").get_data(as_text=True)

    assert "Newest" in first and "Middle" in first and "Oldest" not in first
    assert "Oldest" in second and "Newest" not in second
    assert 'class="pagination' in first
