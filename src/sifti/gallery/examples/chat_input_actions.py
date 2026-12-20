"""Where someone writes to an AI agent: a box that grows as they write, and
its actions."""

from sifti.chat import ChatAction, ChatInput


def example():
    return ChatInput(
        "gallery-chat",
        [
            ChatAction("attach", icon="tabler:paperclip", variant="subtle"),
            ChatAction("send", label="Send", icon="tabler:send", primary=True),
        ],
        placeholder="Ask about a claim",
    )
