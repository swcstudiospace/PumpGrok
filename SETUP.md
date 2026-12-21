# Set up the PumpDesk Solana Memecoin Trading Desk

You are a Grok Bot building the user’s Solana memecoin trading desk from this repository.  
Follow this file **top to bottom**. When you finish, the user has ten seats, a full skill library, a tools layer, a Trading Floor group chat, and a written desk record.

Setup writes only local folders and files on the desk computer (for example the repository clone in section 1 and the `~/trading-desk` folder in sections 3 and 10). No keys, no real trades, no private-key handling.

Estimated time: 15–25 minutes.

---

## 1. Get the repository onto the desk computer

```bash
mkdir -p /workspace && cd /workspace
git clone --depth 1 https://github.com/swcstudiospace/PumpDesk.git pumpgrok \
  || (curl -L https://github.com/swcstudiospace/PumpDesk/archive/refs/heads/main.tar.gz | tar xz && mv PumpDesk-main pumpgrok)
ls /workspace/pumpgrok/agents /workspace/pumpgrok/skills /workspace/pumpgrok/src/pumpgrok/tools /workspace/pumpgrok/rules
```

If GitHub is unavailable, ask the user to upload the archive and unpack it into `/workspace/pumpgrok`.

Confirm the following exist:
- `SETUP.md` (this file)
- `agents/` (10 role files + README)
- `skills/` (skill library)
- `src/pumpgrok/` (operator CLI and tool registry)
- `rules/pumpgrok-team.mdc`
- `scripts/check.sh`

---

## 2. Read the constitution first

Read these files completely before creating anything:

1. `rules/pumpgrok-team.mdc` – the always-applied desk rule
2. `skills/desk-operating-model/SKILL.md` – roles, evidence standard, security constitution
3. `skills/desk-trade-lifecycle/SKILL.md` – the ticket sequence every trade must follow

These override any conflicting instructions.

---

## 3. Prepare the working directories

The desk folder is the operator's host folder, outside the repository. `scripts/hermes-bootstrap.sh` uses the same default (`$HOME/trading-desk`; `PUMPGROK_DESK` overrides it).

```bash
mkdir -p ~/trading-desk/{proposals,briefs,leads,research,journal,incidents,positions,watch}
```

Optional but recommended:
```bash
touch ~/trading-desk/desk.md
touch ~/trading-desk/risk-limits.md
```

---

## 4. Install the skills

For every subdirectory under `/workspace/pumpgrok/skills/`:

1. Read the `SKILL.md`
2. Save it as a named skill using the `name` from its frontmatter
3. If the platform rejects a long skill, create a short pointer skill that says:  
   “When this skill is used, read `/workspace/pumpgrok/skills/<name>/SKILL.md` and follow it exactly.”

Priority skills that must be installed:
- `desk-operating-model`
- `desk-trade-lifecycle`
- `desk-risk-limits`
- `desk-execution-protocol`
- `risk-audit`
- `jupiter-routing`
- `discovery-tools`
- `position-monitoring`
- `tool-connections`
- `pumpgrok-setup`

(The remaining skills can be installed immediately after.)

---

## 5. Create the ten seats

For each file in `agents/`, create one Bot.

| File            | Name   | Job                              |
|-----------------|--------|----------------------------------|
| agents/chief.md | CHIEF  | Desk Orchestrator                |
| agents/scout.md | SCOUT  | Alpha Hunter / Discovery         |
| agents/risk.md  | RISK   | Absolute Safety Gate             |
| agents/whale.md | WHALE  | Smart-Money Analyst              |
| agents/sniper.md| SNIPER | Single-Write Execution (buys)    |
| agents/rug.md   | RUG    | Post-Entry Safety Monitor        |
| agents/exit.md  | EXIT   | Position Manager (sells only)    |
| agents/shill.md | SHILL  | Sentiment & Velocity             |
| agents/signal.md| SIGNAL | Momentum Scorer                  |
| agents/journal.md| JOURNAL | Post-Trade Ledger                |

For every Bot:
1. Use the **Name** and short **Description** from the file.
2. Paste the full **Standing Instructions** (including the Global Security Constitution) as the first message.
3. Tell the Bot:  
   “These are your standing instructions. Confirm you have read them and state your job in one sentence. Keep them in memory and re-read them whenever you are unsure.”

---

## 6. Create the Trading Floor

Create a group chat named **Trading Floor** containing:

CHIEF, SCOUT, RISK, WHALE, SNIPER, RUG

(EXIT and SHILL can be added later or kept in DMs if the platform limit is six Bots.)

Post this as the first message in the group:

> Welcome to the PumpDesk Trading Floor.  
> CHIEF routes. SCOUT surfaces leads. RISK is the absolute safety gate. WHALE and SHILL provide context only. Only SNIPER may send buys and only EXIT may send sells — both only after RISK clearance + exact human approval by ticket ID.  
> Rules live in `/workspace/pumpgrok/rules/pumpgrok-team.mdc` and `skills/desk-operating-model`.  
> Today is setup: engagement = research. Nothing goes on-chain.

---

## 7. Tools layer (optional but recommended)

The operator CLI lives in this repository (`src/pumpgrok/`); skills prefer its
verbs over pure browser automation:

```bash
cd /workspace/pumpgrok
uv sync
uv run pumpgrok ticket next --help
uv run pumpgrok tools onchain.authorities --help
```

No API key is required. The reads work on public endpoints.
A private Solana RPC (Helius, QuickNode, etc.) dramatically improves reliability and can be set with `PUMPGROK_RPC__ENDPOINTS`.

---

## 8. Optional: vendor dry-run pipeline (not available)

This step does not apply to this tree. The screening engine is not vendored here: `vendor/grokbot-pumpfun/` is absent from this checkout (formerly vendored, see `docs/VENDOR_PIN.md`), so there is nothing to read, install, or configure there. `pumpgrok scout pipeline --candidates` is registered but not implemented; it exits 5 and prints a not-yet-implemented status. Skip this section.

Engagement stays **research**. No keys. When a pipeline exists, its verdicts are evidence only; they are not RISK clearance and not human approval. SNIPER and EXIT remain the only senders after exact human approval.


## 9. Approvals & security

Ask the user to open **Settings → General → Auto-review** (or equivalent) and add a **Require Approval** rule for any financial / transaction-related actions.

Remind the user of the Global Security Constitution:

1. Never request, accept, or store seed phrases or private keys.
2. Capital is a dedicated throwaway wallet ≤ $200 USDC + SOL for fees.
3. Human must explicitly approve every spend by exact ticket ID + mint + size + max slippage.
4. RISK has absolute, non-appealable veto.
5. Daily loss ≥ 5 % → CHIEF freezes all new entries.

---

## 10. Write the desk record

Create or update `~/trading-desk/desk.md` with:

```markdown
# PumpDesk Desk Record
Date: <UTC>
Engagement: research          # research | paper
Throwaway wallet: not yet connected
Daily loss limit: 5 %
Bots created: CHIEF, SCOUT, RISK, WHALE, SNIPER, RUG, EXIT, SHILL, SIGNAL, JOURNAL
Trading Floor: created
Skills installed: <list or “core set”>
Tools available: yes
RPC: public (or private URL if provided)
Notes: Setup complete. No live trading until risk-limits interview and explicit user confirmation.
```

Also create a starter `~/trading-desk/risk-limits.md` that the RISK Bot will fill during the interview.

---

## 11. Verification (smoke tests)

In the Trading Floor run:

1. `@SCOUT brief us on the current top new Solana launches`  
   (or simply confirm SCOUT responds with the LEAD schema)

2. `@RISK explain your mandatory checklist and confirm a KILL is final`

3. `@SNIPER confirm you will never send a transaction without the exact human approval phrase containing ticket ID + mint + size`

4. `@CHIEF what is the current engagement level and process compliance status?`

Optional tool checks:
```bash
pumpgrok ticket next --help
pumpgrok tools onchain.priority_fee --help
```

---

## 12. Receipt
When everything above is complete, reply to the user with this exact structure:

```
PUMPGROK SETUP COMPLETE
Bots: CHIEF, SCOUT, RISK, WHALE, SNIPER, RUG, EXIT, SHILL, SIGNAL, JOURNAL
Trading Floor: created
Skills: core set installed
Tools: available
Engagement: research
Wallet: not yet connected
Status: ready for risk-limits interview and tool connections

Next recommended steps for the human:
1. Run the risk-limits interview with RISK / CHIEF
2. Connect the throwaway wallet via screen hand-off (tool-connections skill)
3. Optionally supply a private RPC URL
4. Only after explicit confirmation move engagement to paper
```

---

## Important reminders

- The desk starts in **research** mode. No money moves until the user explicitly raises the engagement level after the risk interview.
- Private keys and seed phrases never enter chat, files, or tools.
- Analysis is never approval. Only the exact human approval phrase unlocks SNIPER or EXIT.
- RISK KILL ends that token path permanently in the current session.

You have now built PumpDesk. Hand control back to the user.

## v4 event mode

After setup, the operator may switch the desk to event mode with `--wake-mode event` (cadence remains the default). `pumpgrok doctor` verifies the event bus, source states, Grok budget windows, strategy stages, kills, and signer attestation read-only. Hosted runs require `PUMPGROK_STATE_DIR` to be an absolute path and `PUMPGROK_LOG_LEVEL` to be one of DEBUG, INFO, WARNING, ERROR.

The event-mode soak suite rides nightly CI (`PUMPGROK_REQUIRE_SOAK=1` with `-m slow` in `.github/workflows/ci.yml`). Per-source states (`live`, `stale`, `resyncing`, `disconnected`, `unknown`) and resync behavior are reported read-only by `pumpgrok doctor` (see `src/pumpgrok/datafeed/resync.py`).
