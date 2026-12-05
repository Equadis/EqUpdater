# Central update metadata through OctoBot: assessment (2026-12-04)

**Recommendation: not now.**

| | |
|---|---|
| Need | Addons are checked through git ref advertisements (no API quota). With the unchanged-tag check, a normal launch makes about one api.github.com request for the built-in mods instead of eight. |
| Feasible | Yes: a scheduled Worker reads each supported repository and publishes one JSON file. |
| Cost | Within the Workers Paid plan already held, at this volume. It needs its own GitHub token kept as a Worker secret, never in the launcher. |
| Security | The file would say which DLL to download. A compromised Worker could point users at another file, so the launcher would need the download-host allow list and release checksums enforced, ideally a signed file. |
| Compatibility | A new data source with its own staleness rules, and the direct lookup must stay for custom repositories and outages. |

Revisit if rate-limit reports continue after the release that contains the shared gate.
