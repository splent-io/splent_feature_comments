from splent_io.splent_feature_comments.models import Comment
from splent_framework.repositories.BaseRepository import BaseRepository


class CommentsRepository(BaseRepository):
    def __init__(self):
        super().__init__(Comment)

    def approved_for(self, post_id) -> list[Comment]:
        return (
            Comment.query.filter_by(post_id=post_id, approved=True)
            .order_by(Comment.created_at.asc())
            .all()
        )

    def pending(self) -> list[Comment]:
        return (
            Comment.query.filter_by(approved=False)
            .order_by(Comment.created_at.desc())
            .all()
        )

    def newest_first(self):
        """The query of all of them, for a page to take its part."""
        return Comment.query.order_by(Comment.created_at.desc(), Comment.id.desc())
