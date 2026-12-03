"""The app's AI surfaces (stream g2-genie). Each one reads, never writes, and never changes routing.

- `genie`: the "Ask about this" panel. The Genie Conversation API on one space, as the signed-in user.

Mock mode serves recorded fixtures for each surface and says so. Live mode never falls back to mock.
"""
