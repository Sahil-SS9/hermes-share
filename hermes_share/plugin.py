"""The Hermes Python plugin SDK declarations: two slash commands, no tools, no hooks."""

from __future__ import annotations

from hermes_sdk import CommandContext, Plugin

from .commands import Runtime, handle_share, handle_unshare

plugin = Plugin()


@plugin.command(
    "share",
    "Share sessions as a redacted, revocable secret GitHub gist, and import them back",
    args_hint="[<id|title> ...] | --last N | confirm | cancel | list | import <gist|file>",
)
def share(ctx: CommandContext, raw_args: str) -> str:
    return handle_share(
        raw_args,
        rt=Runtime(ctx.services),
        session_id=ctx.session_id,
        session_key=ctx.session_key,
        platform=ctx.platform,
    )


@plugin.command(
    "unshare", "Delete a shared session gist (/unshare last for the newest)", args_hint="[gist-id|last]"
)
def unshare(ctx: CommandContext, raw_args: str) -> str:
    return handle_unshare(
        raw_args,
        rt=Runtime(ctx.services),
        session_id=ctx.session_id,
        session_key=ctx.session_key,
        platform=ctx.platform,
    )
