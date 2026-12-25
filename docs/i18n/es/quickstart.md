# Inicio rápido (unos 60 segundos por host)

Primero clona y verifica el árbol de instrucciones; todos los hosts empiezan desde el mismo árbol:

```bash
git clone https://github.com/swcstudiospace/PumpDesk.git pumpdesk
cd pumpdesk
./scripts/check.sh
```

Exit 0 significa que el árbol de instrucciones se ve saludable.

- **Grok Bot**: abre [SETUP.md](../../SETUP.md) y síguelo de arriba a abajo (clonar, carpetas, skills, diez asientos, Trading Floor, registro del desk). Ese flujo solo escribe carpetas y archivos locales: sin claves, sin operaciones reales.
- **Claude Code**: añade el marketplace desde `.claude-plugin/marketplace.json`, instala el plugin `pumpgrok` y abre el repositorio. `agents/`, `skills/` y `rules/` del desk se cargan desde el manifiesto del plugin.
- **Cursor**: abre el repositorio; el manifiesto `.cursor-plugin/` expone `skills/`, `agents/` y `rules/`.
- **Grok Build**: abre el repositorio; los manifiestos `.grok-plugin/` cargan el mismo árbol.
- **Muse**: abre el repositorio como workspace y pide al host que levante el desk desde `agents/` y `skills/`; el CLI del operador de abajo es el mismo que Muse maneja.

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

El comando `pumpdesk` es un alias de `pumpgrok`; ambos invocan el mismo CLI del operador.

> El desk no afirma retornos. Los resultados en papel son registros reproducibles, no promesas.
