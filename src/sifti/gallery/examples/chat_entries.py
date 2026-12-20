"""Messages, each a card with its speaker's avatar and name on a tint of
their color, in a column that scrolls (and follows new ones)."""

from sifti.chat import ChatEntry, ChatHistory, ChatSpeaker


def example():
    analyst = ChatSpeaker(name="Rosa", color="#2a9d8f", align="right")
    assistant = ChatSpeaker(name="Assistant", color="#7c5cbf", subtitle="claims")
    return ChatHistory(
        "gallery-chat-history",
        [
            ChatEntry(
                "Which claims about the grain corridor are new this week?",
                speaker=analyst,
            ),
            ChatEntry(
                "Two: that it will **reopen by March**, and that inspections "
                "will move to Istanbul. Both come from wire services.",
                speaker=assistant,
            ),
        ],
        h=260,
        title="Conversation",
    )
