# PumpGrok is now PumpDesk

The project formerly presented as **PumpGrok** is now **PumpDesk**. The desk
began as a Grok Bot build; it now runs on several AI agent hosts (Grok Bot,
Claude Code, Cursor, Grok Build, and Muse), so the name no longer names a
single host. This note records exactly what changed, what did not, and what
fork operators should know.

## What changed

- Display name: PumpGrok -> PumpDesk in the README header, `plugin.json`,
  the host plugin manifests (`.claude-plugin/`, `.cursor-plugin/`,
  `.grok-plugin/`), the marketplace manifests, and `SETUP.md`.
- Repository description and topics on GitHub now describe a trading desk
  for AI agents, not a single-host bot.
- A `pumpdesk` console command now exists alongside `pumpgrok`; both invoke
  the same operator CLI entry point (`pumpgrok.cli:main`).
- The marketplace manifests and `SETUP.md` still carry the pre-rename
  placeholder organisation (`your-org`) in their clone URLs. Replacing
  those URLs is atomically coupled to shrinking the
  `PLACEHOLDER_ALLOWLIST` in `scripts/check.sh` - the linter requires the
  placeholder hit set and the allowlist to match exactly - and that unit
  crosses two owning seats, so it lands as a separate follow-up change
  rather than inside the display rename.

## What did not change

- The Python package is still `pumpgrok` (`src/pumpgrok/`), and every
  `PUMPGROK_*` environment variable keeps its name. Renaming the package
  would touch well over a thousand files and risk the running paper desk;
  it is deliberately out of scope for this rename.
- The plugin machine names (`"name": "pumpgrok"` in the manifests) are
  unchanged, so existing host installs keep loading.
- The desk constitution, the ten seats, the 35 skills, the ticket
  lifecycle, and the safety posture are untouched: the helpers never sign
  or send, only a human-approved ticket may be sent, and live trading
  remains refused by design.
- The licence is unchanged: AGPL-3.0.

## Repository URL

The GitHub repository still lives at `github.com/swcstudiospace/PumpGrok`
until the owner performs the repository rename as a separate, final step.
When that rename happens, GitHub redirects the old URL, clone URLs, and
issue/PR links to the new name automatically; no action is needed from
fork operators beyond an eventual `git remote set-url` tidy-up.

## For forks

- Pull `main` as usual; the rename waves land as ordinary pull requests.
- If your fork customised the manifests or `SETUP.md`, expect merge
  conflicts only in display strings and the clone URLs listed above.
- If you script against the CLI, both `pumpgrok` and `pumpdesk` work;
  prefer `pumpdesk` in new scripts.
