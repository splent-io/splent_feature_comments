from splent_io.splent_feature_comments.repositories import CommentsRepository
from splent_io.splent_feature_comments.signals import comment_created
from splent_framework.services.BaseService import BaseService


class CommentsService(BaseService):
    def __init__(self):
        super().__init__(CommentsRepository())

    def approved_for(self, post_id):
        return self.repository.approved_for(post_id)

    def pending(self):
        return self.repository.pending()

    def all_comments(self):
        return self.newest_first().all()

    def newest_first(self):
        """The query of every comment, for a screen to page."""
        return self.repository.newest_first()

    def submit(self, **values):
        """Store a comment and tell whoever listens."""
        comment = self.create(**values)
        comment_created.send(None, comment=comment)
        return comment

    def approve(self, comment_id):
        """The comment, now published, or None when there is none."""
        return self.update(comment_id, approved=True)
