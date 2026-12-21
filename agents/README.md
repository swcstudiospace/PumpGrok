# Agents

Ten specialist seats that form the **PumpDesk** trading desk.

| File       | Name   | Job                          | Writes to Exchange |
|------------|--------|------------------------------|--------------------|
| chief.md   | CHIEF  | Desk Orchestrator            | No                 |
| scout.md   | SCOUT  | Alpha Hunter / Discovery     | No                 |
| risk.md    | RISK   | Absolute Safety Gate         | No                 |
| whale.md   | WHALE  | Smart-Money Analyst          | No                 |
| sniper.md  | SNIPER | Single-Write Execution       | Yes                |
| rug.md     | RUG    | Post-Entry Safety Monitor    | No                 |
| exit.md    | EXIT   | Position Manager             | Yes                |
| shill.md   | SHILL  | Sentiment & Velocity         | No                 |
| signal.md  | SIGNAL | Momentum Scorer              | No                 |
| journal.md | JOURNAL| Post-Trade Ledger            | No                 |

SNIPER and EXIT are the only seats that could ever write to an exchange, and in this release every write is a paper fill. `pumpgrok scout pipeline --candidates` is registered but not implemented yet (see the README's Capabilities section).

Each file contains:
- YAML frontmatter (name, title, description, seat, skills, writes_to_exchange)
- Bot profile
- Full Standing Instructions including the Global Security Constitution

The `SETUP.md` Bot uses these files to create the specialists.

**How to use when creating a Bot manually**
1. Copy the short **description** into the Bot’s description field.
2. Send the full **Standing Instructions** block as the first message.
3. Tell the Bot: “These are your standing instructions. Confirm you have read them and state your job in one sentence. Keep them in memory and re-read them whenever you are unsure.”
