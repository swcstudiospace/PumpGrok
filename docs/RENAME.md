# PumpGrok is now PumpDesk

The project formerly presented as **PumpGrok** is now **PumpDesk**. The desk
began as a Grok Bot build; it now runs on several AI agent hosts (Grok Bot,
Claude Code, Cursor, Grok Build and Muse, with a generated DotAgents adapter
and a draft Cue page; see [hosts/README.md](hosts/README.md)), so the name no
longer names a single host. This note records exactly what changed, what did
not, and what fork operators should know.

## What changed

- Display name: PumpGrok -> PumpDesk in the README header, `plugin.json`,
  the host plugin manifests (`.claude-plugin/`, `.cursor-plugin/`,
  `.grok-plugin/`), the marketplace manifests, and `SETUP.md`.
- Repository description and topics on GitHub now describe a trading desk
  for AI agents, not a single-host bot.
- A `pumpdesk` console command now exists alongside `pumpgrok`; both invoke
  the same operator CLI entry point (`pumpgrok.cli:main`, see
  `[project.scripts]` in `pyproject.toml`).
- The pre-rename placeholder organisation (`your-org`) is gone. The
  manifests and `SETUP.md` carry the real repository URL, and
  `scripts/check.sh` now fails on any `your-org` it finds.
- On 2026-12-21 the GitHub repository itself was renamed from
  `swcstudiospace/PumpGrok` to `swcstudiospace/PumpDesk`. Its address is now
  <https://github.com/swcstudiospace/PumpDesk>.

## What did not change

- The Python package is still `pumpgrok` (`src/pumpgrok/`), and every
  `PUMPGROK_*` environment variable keeps its name. Renaming the package
  would touch well over a thousand files and risk the running paper desk;
  it is deliberately out of scope for this rename.
- The plugin machine names (`"name": "pumpgrok"` in the manifests) are
  unchanged, so existing host installs keep loading. File paths such as
  `rules/pumpgrok-team.mdc` keep their names too.
- The desk constitution, the ten seats, the 35 skills, the ticket
  lifecycle, and the safety posture are untouched: the desk process holds
  no key, only a human-approved ticket may be sent, and live trading stays
  refused in this release (`pumpgrok run --mode live` exits 3).
- The licence is unchanged: AGPL-3.0.

## Repository URL

GitHub redirects the old address, so links to
`github.com/swcstudiospace/PumpGrok`, existing clones and remotes, issue and
pull-request links, stars and forks all keep working. Two things look
different after the rename:

- New links should use <https://github.com/swcstudiospace/PumpDesk>.
- A tarball download of `main` now unpacks to a folder named
  `PumpDesk-main` (it was `PumpGrok-main`). Scripts that download the
  archive and rename the folder need the new name.

Redirects stop working if someone creates a new repository under the old
name, so update saved remotes when convenient:

```bash
git remote set-url origin https://github.com/swcstudiospace/PumpDesk.git
```

## For forks

- Pull `main` as usual; the rename waves land as ordinary pull requests.
- If your fork customised the manifests or `SETUP.md`, expect merge
  conflicts only in display strings and clone URLs.
- If you script against the CLI, both `pumpgrok` and `pumpdesk` work;
  prefer `pumpdesk` in new scripts.
