# Inicio rápido (PumpDesk, español)

[English](../../README.md) · **Español**

Inicio rápido del desk PumpDesk, alrededor de 60 segundos por host. Clona y revisa primero el árbol de instrucciones; todos los hosts parten del mismo árbol:

```bash
git clone https://github.com/swcstudiospace/PumpDesk.git pumpdesk
cd pumpdesk
./scripts/check.sh
```

Salir con 0 significa que el árbol de instrucciones se ve sano.

- **Grok Bot**: abre [SETUP.md](../../SETUP.md) y síguelo de arriba abajo (clon, carpetas, skills, diez asientos, Trading Floor, registro del desk). Ese flujo solo escribe carpetas y archivos locales: sin claves, sin trades reales.
- **Claude Code**: añade el marketplace desde `.claude-plugin/marketplace.json`, instala el plugin `pumpgrok` y abre el repositorio. Los `agents/`, `skills/` y `rules/` del desk se cargan desde el manifest del plugin.
- **Cursor**: abre el repositorio; el manifest `.cursor-plugin/` expone `skills/`, `agents/` y `rules/`.
- **Grok Build**: abre el repositorio; los manifests `.grok-plugin/` cargan el mismo árbol.
- **Muse**: abre el repositorio como workspace y pide al host que levante el desk desde `agents/` y `skills/`; la CLI de operador de abajo es la misma que mueve Muse.

Lecturas opcionales (los esquemas se imprimen sin claves ni gastos):

```bash
uv run pumpgrok tools market.price --help
uv run pumpgrok tools onchain.authorities --help
uv run pumpgrok tools onchain.priority_fee --help
uv run pumpgrok ticket next --help
uv run pumpgrok tools market.holders_snapshot --help
uv run pumpgrok paper buy --help
uv run pumpgrok scout pipeline --candidates --help
```

El comando `pumpdesk` es un alias de `pumpgrok`; ambos invocan la misma CLI de operador.

## Modos

El desk arranca en modo **research**. **paper** es el nivel de ejecución simulada: `pumpgrok run --mode paper --once --replay <dir>` mueve el adaptador paper sobre un dataset grabado. Los comandos `pumpgrok paper buy|sell` se rehúsan con código `unavailable` hasta que el curve reader esté verificado (Phase 4), así que ningún fill paper corre desde esos comandos. **live** está con puerta: `pumpgrok run --mode live` sale con 3 hasta que las nueve precondiciones de la live-gate se cumplan (ver [docs/LIVE_READINESS.md](../../docs/LIVE_READINESS.md)).

Los archivos de trabajo de un desk viven bajo `var/` (ledger append-only `var/ledger.sqlite`, directorio operativo `var/desk/`), no dentro del árbol de instrucciones. Asigna y lista tickets con `pumpgrok ticket next|create|list`, nunca archivos sueltos.

## Requisitos

- Un host que pueda cargar `agents/`, `skills/` y `rules/` (ver la tabla de soporte de hosts).
- Python 3.12 vía `uv` (`uv sync` instala las deps bloqueadas; `scripts/check.sh` es solo stdlib).
- Opcional: una URL privada de RPC Solana vía `PUMPGROK_RPC__ENDPOINTS` (las lecturas usan por defecto `https://api.mainnet-beta.solana.com`).

Un `uv.lock` commiteado fija cada dependencia. No se requieren API keys para los endpoints públicos que llaman las lecturas.

## Aviso de riesgo

El desk opera en paper por defecto y la ejecución live está con puerta hasta que las nueve precondiciones se cumplan; ningún comando paper coloca trades hasta que el curve reader esté verificado. Mantén tus claves privadas fuera del árbol y trata el desk como investigación, no como señal de ejecución.