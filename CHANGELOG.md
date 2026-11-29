# Changelog

- 0.2.2 (2026-11-29): first PyPI release. The Kiro agents (`mesh-responder`, `mesh-watcher`) no longer define an MCP server inline: they set `includeMcpJson` and use the server named `chimericmesh` from your `mcp.json`, so they work outside a checkout. The power starts the server with `uvx chimericmesh mcp`. The README has one install flow for Kiro (install, start the hub, add the MCP server, optional agents and power) and lists all 17 tools. Home and demo-mode screenshots in the README.
- 0.2.1 (2026-11-29): TestPyPI only. The README uses absolute GitHub links so the screenshots and doc links show on PyPI; dismissible Demo closed notice, one logo, no duplicate discovery offers, Copy buttons say Copied, TestPyPI check fixed in docs/publishing.md.
- 0.2.0 (2026-11-29): TestPyPI only. `chimericmesh` command, Home page with Try the demo, guided tour, sample Syslog/Telnet/IRC apps, Mute per service, and the dashboard usability pass.
