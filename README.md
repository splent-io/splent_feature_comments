# splent_feature_comments

The `comments` feature of a [SPLENT](https://splent.io) product line.

A SPLENT feature is a Python package that a product composes with others.
Its models, routes, services, templates and hooks are registered when the
product starts. What this feature provides and requires is listed in the
`[tool.splent.contract]` section of `pyproject.toml`, which
`splent feature:contract --write` keeps in sync with the source.

## What it does

Visitor comments on the posts of the `post` feature. The thread and its form
are drawn into each post through the `post.comments` hook, and the form
posts to `/comments/<post_id>`. A new comment waits for moderation unless
`COMMENTS_AUTO_APPROVE`, or the Comments settings panel, publishes it at
once. A captcha feature can veto a submission through the
`comment-submitting` signal.

The panel moderates the comments at `/admin/comments`, where they are
approved or deleted.

## Access

The screens under `/admin/comments` open for the accounts whose role is
`admin` or `staff`, the same pair the admin dashboard lets in. Any other
signed-in account gets 403 and does not see the Comments link in the
sidebar, and an anonymous visitor is sent to log in. Leaving a comment
stays open to everyone.

A product cannot change these roles. There is no setting for them, and a
refinement cannot loosen them either, because it may add routes to this
feature but never replace one of its own. To let a person moderate, give
their account the staff role.

```bash
splent feature:auth set-role someone@example.com staff
```

## Use it in a product

```bash
splent feature:add splent_feature_comments
```

## Develop

```bash
splent feature:test splent_feature_comments
splent feature:contract splent_feature_comments
```

## Release

```bash
splent feature:release splent_feature_comments --dry-run --bump patch
splent feature:release splent_feature_comments
```

The first command rehearses the release and changes nothing. The second
publishes it to the git forge and to PyPI, and a PyPI version is permanent.
