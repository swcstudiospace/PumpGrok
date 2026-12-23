# Guía de inicio rápido (Quickstart)

[English](../../README.md) | **Español**

> ⚠️ **Advertencia de riesgo / Risk disclaimer:** PumpDesk es una herramienta de experimentación. El trading de criptomonedas conlleva un riesgo significativo de pérdida. No uses fondos que no puedas permitirte perder. Este software se proporciona "tal cual", sin garantías de ningún tipo. Los autores no se hacen responsables de ninguna pérdida financiera.

---

## Requisitos previos

- **Python** 3.11 o superior
- **uv** (gestor de paquetes) — [instalación](https://docs.astral.sh/uv/getting-started/installation/)
- Una cuenta de **GitHub** (para clonar el repositorio)

## Instalación

1. **Clona el repositorio:**

   ```bash
   git clone https://github.com/swcstudiospace/PumpDesk.git
   cd PumpDesk
   ```

2. **Crea el entorno virtual e instala dependencias:**

   ```bash
   uv venv
   source .venv/bin/activate   # Linux / macOS
   # .venv\Scripts\activate    # Windows
   uv pip install -e .
   ```

3. **Verifica la instalación:**

   ```bash
   uv run pumpgrok --version
   ```

## Configuración

1. **Copia el archivo de configuración de ejemplo:**

   ```bash
   cp config/settings.example.toml config/settings.toml
   ```

2. **Edita `config/settings.toml`** y ajusta los parámetros según tus necesidades:

   - `[risk]` — límites de riesgo (pérdida diaria máxima, *drawdown* máximo, fracción máxima por operación).
   - `[limits]` — límites del motor (máximo de operaciones por día, posiciones abiertas máximas).
   - `[seats]` — definición de asientos (*seats*) y sus cadencias.

3. **Variables de entorno clave:**

   | Variable | Descripción |
   |---|---|
   | `PUMPGROK_KILLSWITCH` | Establece un valor no vacío para activar el interruptor de emergencia (*kill switch*). |

## Ejecución en modo paper (simulación)

El modo **paper** (*paper trading*) simula operaciones sin usar fondos reales. Es el modo recomendado para aprender y probar estrategias.

```bash
uv run pumpgrok run --mode paper
```

### Ejecutar un ciclo único con datos de replay

```bash
uv run pumpgrok run --mode paper --once --replay tests/fixtures/replay/smoke
```

Esto ejecuta un ciclo de diez asientos (*seats*) usando datos históricos pregrabados.

## Comandos útiles

| Comando | Descripción |
|---|---|
| `uv run pumpgrok run --mode paper` | Inicia el motor en modo paper. |
| `uv run pumpgrok state halt --clear --by human:<nombre>` | Limpia una detención (*halt*) activa. |
| `uv run pumpgrok state resume --seat <nombre>` | Reanuda un asiento que estaba en modo observación. |
| `uv run pumpgrok risk kill_switch` | Gestiona el interruptor de emergencia. |

## Conceptos clave

- **Curva de vinculación** (*bonding curve*): mecanismo de formación de precios en el que el precio de un token aumenta a medida que se compra, siguiendo una curva predefinida.
- **Graduación** (*graduation*): evento que ocurre cuando una curva de vinculación se completa y el token migra a un exchange descentralizado; las reservas ya no están disponibles para operaciones.
- **Drawdown** (*drawdown*): caída porcentual desde el punto máximo de capital; si supera el límite configurado, el motor detiene las operaciones automáticamente.

## Siguientes pasos

- Lee la [documentación completa](../../docs/) para conocer la arquitectura y los módulos.
- Explora las [estrategias de ejemplo](../../docs/strategies/README.md).
- Revisa los [registros de decisión de arquitectura (ADR)](../../docs/adr/) para entender las decisiones de diseño.

---

> **Nota:** Esta traducción fue realizada con asistencia de IA y revisada completamente por un humano. Los comandos, rutas, nombres de asientos, variables de entorno y URLs se mantienen byte a byte idénticos al original en inglés.
