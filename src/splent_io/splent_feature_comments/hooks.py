from flask import render_template, request, url_for

from splent_framework.decorators.decorators import has_role
from splent_framework.hooks.template_hooks import register_template_hook
from splent_framework.services.service_locator import service_proxy
from splent_framework.settings.settings_schema import get_config
from splent_io.splent_feature_comments.routes import PANEL_ROLES


def post_comments(post):
    """Rendered into the post detail through the 'post.comments' hook.

    Receives the current post and renders the approved comments plus the
    submission form (with a Turnstile widget if cloudflare is installed).
    The form's moderation note follows the auto_approve setting, so the page
    never promises moderation a panel switch has turned off.

    The form shows only on a post the public can read, asked through the post
    feature's own check, because the route it posts to answers 404 for any
    other. The panel's preview of a draft or a scheduled post draws the
    thread without it.
    """
    comments = service_proxy("CommentsService").approved_for(post.id)
    return render_template(
        "comments/thread.html",
        post=post,
        comments=comments,
        cfg=get_config("comments"),
        post_is_public=service_proxy("PostService").is_public(post),
    )


def comments_sidebar_link():
    """Sidebar entry for the moderation screen, with the pending count.

    Drawn for the accounts the screen lets in. Asking with the endpoint the
    link opens makes it follow an access policy another feature registers.
    """
    if not has_role(*PANEL_ROLES, endpoint="comments.admin_index"):
        return ""
    active = (
        "active"
        if request.endpoint and request.endpoint.startswith("comments.admin")
        else ""
    )
    pending = 0
    try:
        pending = len(service_proxy("CommentsService").pending())
    except Exception:
        pass
    badge = f' <span class="badge bg-danger">{pending}</span>' if pending else ""
    return (
        f'<li class="sidebar-item {active}">'
        f'<a class="sidebar-link" href="{url_for("comments.admin_index")}">'
        '<i class="align-middle" data-feather="message-square"></i> '
        f'<span class="align-middle">Comments</span>{badge}</a></li>'
    )


register_template_hook("post.comments", post_comments)
register_template_hook("layout.authenticated_sidebar", comments_sidebar_link)
