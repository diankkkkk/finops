# Local development tools

Not deployed. The bundle deploys everything the demo needs; these only help with UI work.

- `mock_server.py` serves the built `dist/` with canned `/data` responses on port 8096.
- `theme_preview_server.py` does the same on port 8097, for screenshots in both themes.

Build the frontend first (`npm run build`), then run either with `python3 dev/<file>`.
