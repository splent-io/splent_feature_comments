from flask import abort, flash, redirect, render_template, request, url_for
from flask_babel import gettext as _

from splent_io.splent_feature_comments import comments_bp
from splent_io.splent_feature_comments.models import Comment
from splent_io.splent_feature_comments.signals import comment_created
from splent_framework.db import db
from splent_framework.decorators.decorators import role_required
from splent_framework.guard import RATE_LIMITED, form_guard
from splent_framework.roles import PANEL_ROLES
from splent_framework.services.service_locator import service_proxy
from splent_framework.settings.settings_schema import get_config


comments_service = service_proxy("CommentsService")
post_service = service_proxy("PostService")

# Comments one address may post an hour (COMMENTS_MAX_PER_HOUR), and the veto
# of comment-submitting, the signal a captcha listens to.
comment_guard = form_guard(
    "comment",
    "splent_feature_comments",
    per_address=10,
    setting="COMMENTS_MAX_PER_HOUR",
)


# =====================================================================
# PUBLIC, submit a comment (rendered into the post via the hook)
# =====================================================================
@comments_bp.route("/comments/<int:post_id>", methods=["POST"])
def create(post_id):
    # The form only shows on a post the public can read and that still takes
    # comments, but the route is reachable without the form. A missing,
    # draft or scheduled post answers 404, as its permalink does, so a direct
    # POST cannot publish a comment where nobody can see the post.
    post = post_service.get_by_id(post_id)
    if not post_service.is_public(post):
        abort(404)
    if post.comment_status == "closed":
        flash(_("Comments are closed on this post."), "danger")
        return redirect(request.referrer or url_for("post.index"))

    refused = comment_guard.check(post_id=post_id)
    if refused:
        if refused.reason == RATE_LIMITED:
            flash(_("Too many comments from this address. Try again later."), "danger")
        else:
            flash(_("Spam check failed, please try again."), "danger")
        return redirect(request.referrer or url_for("post.index"))

    name = (request.form.get("author_name") or "").strip()
    content = (request.form.get("content") or "").strip()
    if not (name and content):
        flash(_("Name and comment are required."), "danger")
        return redirect(request.referrer or url_for("post.index"))

    # Whether a fresh comment goes live at once is an editorial decision, so
    # it is read at request time through the declarative settings (panel
    # value first, COMMENTS_AUTO_APPROVE second, off by default).
    auto_approve = get_config("comments").get("auto_approve", False)
    comment = Comment(
        post_id=post_id,
        author_name=name,
        author_email=(request.form.get("author_email") or "").strip(),
        content=content,
        approved=auto_approve,
    )
    db.session.add(comment)
    db.session.commit()
    comment_created.send(None, comment=comment)
    if auto_approve:
        flash(_("Your comment has been published."), "success")
    else:
        flash(_("Your comment was submitted and is awaiting moderation."), "success")
    return redirect(request.referrer or url_for("post.index"))


# =====================================================================
# ADMIN, moderation
# =====================================================================
@comments_bp.route("/admin/comments", methods=["GET"])
@role_required(*PANEL_ROLES)
def admin_index():
    page = comments_service.comments_page()
    return render_template("comments/admin/list.html", comments=page.items, page=page)


@comments_bp.route("/admin/comments/<int:comment_id>/approve", methods=["POST"])
@role_required(*PANEL_ROLES)
def admin_approve(comment_id):
    comment = Comment.query.get_or_404(comment_id)
    comment.approved = True
    db.session.commit()
    flash(_("Comment approved."), "success")
    return redirect(url_for("comments.admin_index"))


@comments_bp.route("/admin/comments/<int:comment_id>/delete", methods=["POST"])
@role_required(*PANEL_ROLES)
def admin_delete(comment_id):
    comment = Comment.query.get_or_404(comment_id)
    db.session.delete(comment)
    db.session.commit()
    flash(_("Comment removed."), "success")
    return redirect(url_for("comments.admin_index"))
