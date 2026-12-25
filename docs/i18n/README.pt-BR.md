# PumpDesk

**A Mesa Atuarial de Hedge para Memecoins e Criptomoedas.**

![PumpDesk, a Mesa Atuarial de Hedge para Memecoins e Criptomoedas](../../banner.jpg)

[![GitHub stars](https://img.shields.io/github/stars/swcstudiospace/PumpDesk)](https://github.com/swcstudiospace/PumpDesk/stargazers)
[![GitHub forks](https://img.shields.io/github/forks/swcstudiospace/PumpDesk)](https://github.com/swcstudiospace/PumpDesk/network/members)
[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue)](../../LICENSE)
[![CI](https://github.com/swcstudiospace/PumpDesk/actions/workflows/ci.yml/badge.svg)](https://github.com/swcstudiospace/PumpDesk/actions/workflows/ci.yml)

Idiomas: [English](../../README.md) | **Português (Brasil)**

O PumpDesk é uma mesa de operações (*trading desk*) autoaprendente e em evolução contínua para memecoins na Solana e criptomoedas, operada por agentes de IA. Dez assentos especialistas (CHIEF, SCOUT, RISK, WHALE, SNIPER, RUG, EXIT, SHILL, SIGNAL, JOURNAL) prospectam, dimensionam, vetam, entram, saem e registram cada operação. A mesa precifica cada decisão com base em suas próprias evidências registradas e em limites rígidos de perda, da mesma forma que um atuário precifica riscos, e aprende: estratégias avançam de *backtest* para operações simuladas (*paper trading*) e depois para elegibilidade real (*live*) somente com resultados avaliados, e uma verificação agendada reavalia conjuntos de parâmetros declarados e promove o melhor, com opção de reversão (*rollback*).

Foi criado para traders, não apenas para programadores. Você não precisa dominar a linha de comando: peça ao agente que já usa (Muse, Dot, Claude Code, Cursor, Grok) para clonar o PumpDesk na sua máquina e subir a mesa, e depois converse com ele como faria com uma mesa de operações.

Versão 0.1.0, a versão do pacote (veja `pyproject.toml`). O projeto se chamava anteriormente PumpGrok; veja [docs/RENAME.md](../RENAME.md) para entender o que mudou e o que foi mantido deliberadamente.

## Comece pedindo ao seu agente

Cole isto no Muse, no Dot ou em qualquer host de agentes que consiga executar comandos na sua máquina:

> Clone https://github.com/swcstudiospace/PumpDesk no meu workspace, execute `./scripts/check.sh`, carregue os assentos do PumpDesk em `agents/`, as skills em `skills/` e as regras em `rules/`, e inicie a mesa no modo paper. Mostre-me o relatório do doctor quando ela estiver no ar.

O agente lê a mesma árvore de instruções que um desenvolvedor leria, portanto todas as regras de segurança abaixo valem independentemente de como você a inicia. Detalhes por host estão em [Suporte a hosts](#suporte-a-hosts) e em [docs/hosts/](../hosts/README.md).

## Como a mesa aprende e se aprimora

- **Paper primeiro.** Toda estratégia opera em modo simulado (*paper*) antes de qualquer outra coisa. Antes de um token se graduar, as execuções *paper* vêm da sua curva de vínculo (*bonding curve*), nunca de uma cotação, e toda execução é reproduzível (*replayable*) com um hash correspondente.
- **As evidências são avaliadas.** Somente dados gravados, completos, longos e com poucas lacunas contam como evidência para promoção (`src/pumpgrok/backtest/grading.py`). Dados manuais ou de *fixtures* nunca podem promover uma estratégia.
- **Estratégias são promovidas, nunca presumidas.** Os estágios avançam de `BACKTEST` para `PAPER` e para `LIVE_ELIGIBLE` com base em evidências gravadas, sem pular etapas ([docs/runbooks/promotion.md](../runbooks/promotion.md)).
- **A mesa se ajusta dentro de limites.** Uma verificação agendada de promoção pesquisa os conjuntos de parâmetros declarados em `src/pumpgrok/config/upgrade_space.toml`, dentro dos limites de `upgrade_bounds.toml`, e mantém o melhor com reversão registrada (`src/pumpgrok/upgrade/`).
- **Dinheiro real somente pelo portão de operação real (*live gate*).** O caminho *live* já está construído (um adaptador *live* protegido por portão e um serviço assinador segregado) e permanece atrás de um *live gate* de nove pré-condições. Nesta versão o portão o mantém desativado: `pumpgrok run --mode live` sai com código 3 até que todas as pré-condições sejam atendidas ([docs/LIVE_READINESS.md](../LIVE_READINESS.md)). Quando ele for aberto, envios acontecem somente dentro de um registro de ativação criado por um humano, com um teto nocional.

## O que você pode construir

Isso depende de você: das estratégias que fornece à mesa, do risco que permite e do mercado. O papel do PumpDesk é tornar uma boa estratégia mensurável antes que ela toque dinheiro real, e parar cedo uma estratégia ruim. Ele inclui sete estratégias de exemplo registradas e um formato de estratégia ([docs/strategies/](../strategies/README.md)) para que você traga sua própria abordagem, comprove-a em *paper* e só então decida se deve ir para *live*.

A mesa não traz promessas de retorno. Resultados em *paper* são registros reproduzíveis, não garantias, e nunca publicaremos números de lucro como previsão. Veja o [aviso de risco](#aviso-de-risco).

## Feito para atuários e profissionais de risco

Se você precifica riscos profissionalmente, comece por [docs/ASSURANCE.md](../ASSURANCE.md). O documento responde às perguntas que você faria a qualquer modelo antes de confiar dinheiro a ele: quais dados usa e qual é a qualidade deles, como uma estratégia é validada, o que limita as perdas, quem pode alterar o modelo e como os resultados são reportados. Cada resposta está marcada como *Built* (construído) ou *Planned* (planejado) e aponta para a evidência.

## Roadmap: a camada atuarial de hedge

Hoje o PumpDesk limita perdas; ele ainda não faz hedge. A camada de hedge é o plano, e cada item em [docs/ROADMAP.md](../ROADMAP.md) está marcado como *Built*, *Planned* ou *Under review*:

- **Modelo de exposição (Planejado):** exposição por posição e da carteira inteira, distribuições de perdas a partir dos próprios registros da mesa e medidas de cauda como perda esperada (*expected shortfall*) e estimativas de ruína.
- **Dados de ativos subjacentes e dependências Web3 (Planejado):** estrutura *on-chain*, os programas, pontes, oráculos e plataformas dos quais um token depende, e eventos de saúde de protocolo.
- **Notícias e feeds de dados pagos (Planejado):** notícias cripto, feeds de incidentes, anúncios de listagem e dados de mercado licenciados, sempre tratados como evidência não confiável.
- **Ações de hedge (Planejado):** hedges pontuados contra o modelo de exposição e submetidos ao mesmo veto do RISK, aos mesmos tickets e ao mesmo *live gate* de qualquer outra ordem.
- **Compartilhamento comunitário de estratégias (Planejado)** e uma **participação nos lucros opcional para líderes de estratégia (Em revisão, pendente de parecer jurídico)**.

## Comunidade

O PumpDesk é código aberto desde agosto de 2026, e traders e desenvolvedores já estão fazendo *forks*, abrindo issues e enviando pull requests: correções de gravação ao vivo, suporte ao Windows no linter, melhorias de saída em *paper* e ideias de verificação cruzada de segurança. Queremos ainda mais disso.

- **Participe:** [COMMUNITY.md](../../COMMUNITY.md) lista as formas de contribuir, onde conversar e as regras da comunidade.
- **Envie uma estratégia:** descreva-a em uma issue, sem precisar programar, ou implemente-a; veja [docs/strategies/SUBMITTING.md](../strategies/SUBMITTING.md).
- **Contribua:** leia [CONTRIBUTING.md](../../CONTRIBUTING.md). O guia explica as regras de assentos e portões em linguagem direta e os três comandos para rodar antes de abrir um pull request.
- **Primeiras contribuições:** procure issues com os rótulos [good first issue](https://github.com/swcstudiospace/PumpDesk/labels/good%20first%20issue) ou [help wanted](https://github.com/swcstudiospace/PumpDesk/labels/help%20wanted). Estratégias, adaptadores de host (veja o checklist H-01 a H-08 em [docs/hosts/](../hosts/README.md)) e documentação são os lugares mais fáceis para começar.
- **Fale conosco:** abra uma [issue](https://github.com/swcstudiospace/PumpDesk/issues) com uma dúvida, ideia ou bug. Use o formulário de adaptador de host para solicitar o seu host de agentes.
- **Seja gentil:** todos aqui seguem o [código de conduta](../../CODE_OF_CONDUCT.md). Nunca publique chaves, frases-semente (*seed phrases*) ou dados de carteira em lugar nenhum; relatos de segurança seguem [SECURITY.md](../../SECURITY.md).

### Estamos procurando contribuidores

Hoje o PumpDesk é mantido por uma equipe muito pequena, e a próxima versão será uma reconstrução do zero: uma Mesa Atuarial de Hedge para Memecoins, Stablecoins e Criptomoedas em HFT. O plano é público em [.planning/pumpdesk-2.0/](../../.planning/pumpdesk-2.0/README.md) e [docs/ROADMAP.md](../ROADMAP.md); nada disso foi construído ainda, o que torna este o melhor momento para moldar o projeto. Procuramos especialmente ajuda de:

- **Traders e autores de estratégias:** envie uma estratégia ou conte em quais sinais e limites você confia e por quê.
- **Atuários, quants e gestores de risco:** desafie [docs/ASSURANCE.md](../ASSURANCE.md) e ajude a desenhar o modelo de exposição, as medidas de cauda e as regras de hedge.
- **Engenheiros de sistemas:** Rust, Rattle, Elixir/OTP e Phoenix para o núcleo e o host da 2.0, e Bazel para o build.
- **Desenvolvedores de hosts de agentes:** adaptadores para os hosts que você usa, para que traders possam rodar a mesa pedindo ao próprio agente.
- **Redatores e testadores:** documentação, guias de início rápido e testes que fixem o comportamento atual.

Comente em uma issue ou abra uma para dizer no que gostaria de trabalhar, e ajudaremos você a encontrar uma primeira tarefa. Toda contribuição mesclada é creditada nas notas de lançamento.

## Constituição de segurança primeiro

Estas regras são o produto. Elas vivem em `rules/pumpgrok-team.mdc`, são repetidas em todos os arquivos de assento e são garantidas por testes, não apenas por texto:

- Os utilitários nunca assinam e nunca enviam transações. Chaves privadas, frases-semente e frases de recuperação nunca são solicitadas, aceitas ou armazenadas.
- Somente um ticket aprovado por um humano pode ser enviado, aprovado pelo ID exato do ticket.
- O RISK detém poder de veto absoluto, incluindo um `KILL` não substituível.
- Os níveis de engajamento nesta versão são `research` e `paper`. `pumpgrok run --mode live` sai com código 3 até que todas as pré-condições do *live gate* sejam atendidas, e entradas além de *paper* exigem uma decisão humana explícita fora destas instruções.
- A mesa não traz promessas de retorno. Resultados em *paper* são registros reproduzíveis, não garantias.

## Suporte a hosts

| Host | Status | Como carrega |
|------|--------|--------------|
| Grok Bot | Suportado | Manifesto `plugin.json`; bootstrap completo em [SETUP.md](../../SETUP.md) |
| Claude Code | Suportado | Manifestos de plugin e marketplace em `.claude-plugin/` |
| Cursor | Suportado | Manifesto de plugin em `.cursor-plugin/` |
| Grok Build | Suportado | Manifestos de plugin e marketplace em `.grok-plugin/` |
| Muse | Testado | Repositório carregado como workspace; o Muse opera a mesa em uso *paper* de produção |
| Dot (DotAgents) | Adaptador fornecido | Árvore `.agents/` gerada neste repositório; veja [docs/hosts/dot.md](../hosts/dot.md) (pendente de verificação ao vivo) |
| Cue | Rascunho | Ainda sem formato de manifesto verificável; a ambiguidade e o rascunho estão registrados em [docs/hosts/cue.md](../hosts/cue.md) |

Em ambientes sem bots persistentes, `rules/pumpgrok-team.mdc` orienta usar subagentes ou passagens rotuladas por papel.

## Início rápido (cerca de 60 segundos por host)

Primeiro clone e valide a árvore de instruções; todo host começa a partir da mesma árvore:

```bash
git clone https://github.com/swcstudiospace/PumpDesk.git pumpdesk
cd pumpdesk
./scripts/check.sh
```

Saída com código 0 significa que a árvore de instruções está íntegra.

- **Grok Bot**: abra [SETUP.md](../../SETUP.md) e siga de cima a baixo (clone, pastas, skills, dez assentos, Trading Floor, registro da mesa). Esse fluxo escreve apenas pastas e arquivos locais: sem chaves e sem operações reais.
- **Claude Code**: adicione o marketplace a partir de `.claude-plugin/marketplace.json`, instale o plugin `pumpgrok` e abra o repositório. As pastas `agents/`, `skills/` e `rules/` da mesa são carregadas pelo manifesto do plugin.
- **Cursor**: abra o repositório; o manifesto em `.cursor-plugin/` expõe `skills/`, `agents/` e `rules/`.
- **Grok Build**: abra o repositório; os manifestos em `.grok-plugin/` carregam a mesma árvore.
- **Muse**: abra o repositório como workspace e peça ao host para subir a mesa a partir de `agents/` e `skills/`; a CLI de operação abaixo é a mesma que o Muse utiliza.

Leituras opcionais (os esquemas são impressos sem chaves nem gastos):

```bash
uv run pumpgrok tools market.price --help
uv run pumpgrok tools onchain.authorities --help
uv run pumpgrok tools onchain.priority_fee --help
uv run pumpgrok ticket next --help
uv run pumpgrok tools market.holders_snapshot --help
uv run pumpgrok paper buy --help
uv run pumpgrok scout pipeline --candidates --help
```

O comando `pumpdesk` é um alias para `pumpgrok`; ambos invocam a mesma CLI de operação.

## Recursos

- Dez assentos especialistas: CHIEF, SCOUT, RISK, WHALE, SNIPER, RUG, EXIT, SHILL, SIGNAL, JOURNAL (`agents/`)
- 35 skills cobrindo constituição da mesa, ciclo de vida de tickets, auditoria de risco, roteamento Jupiter, descoberta, convenções de diário, disciplina de *paper trading*, pontuação de segurança e o procedimento do motor de triagem (`skills/grokbot-pipeline`; a árvore vendored foi aposentada, veja `docs/VENDOR_PIN.md`)
- Regra sempre ativa da mesa `rules/pumpgrok-team.mdc` (veto do RISK, aprovação humana por ID do ticket, envio único, sem chaves privadas)
- CLI de operação (`pumpgrok`, alias `pumpdesk`) que nunca assina nem envia transações. Ela consulta cotações da Jupiter, autoridades de mint/freeze, taxas de prioridade e concentração de detentores; `ticket next` e `create` adicionam uma linha ao ledger *paper* `var/ledger.sqlite`. Os comandos de operação *paper* não executam trades e recusam com o código `unavailable` até que o leitor de curva seja verificado, mas antes criam as pastas locais, carregam ou criam a chave de vinculação, abrem o ledger e inicializam o patrimônio inicial. `scout pipeline` está registrado, mas não implementado
- Linter do repositório `scripts/check.sh` (frontmatter, frases da constituição, convenção de escritor único; sem rede)
- Manifestos de plugin para Grok Bot (`plugin.json`), Claude Code (`.claude-plugin/`), Cursor (`.cursor-plugin/`) e Grok Build (`.grok-plugin/`)

## Modos

A mesa inicia no modo **research**. **paper** é o nível de execução simulada: `pumpgrok run --mode paper --once --replay <dir>` aciona o adaptador *paper* sobre um conjunto de dados gravado. Os comandos `pumpgrok paper buy|sell` recusam com o código `unavailable` até que o leitor de curva seja verificado (Fase 4), portanto nenhuma execução *paper* parte desses comandos. **live** é bloqueado por portão: `pumpgrok run --mode live` sai com código 3 até que todas as nove pré-condições do *live gate* sejam atendidas (veja [docs/LIVE_READINESS.md](../LIVE_READINESS.md)).

Os arquivos de trabalho da mesa ficam em `var/` (ledger *append-only* `var/ledger.sqlite`, diretório operacional `var/desk/`), não dentro da árvore de instruções. Aloque e liste tickets com `pumpgrok ticket next|create|list`, nunca em arquivos soltos.

## Requisitos

- Um host capaz de carregar `agents/`, `skills/` e `rules/` (veja a tabela de suporte a hosts)
- Python 3.12 via `uv` (`uv sync` instala as dependências travadas; `scripts/check.sh` usa apenas a biblioteca padrão)
- Opcional: uma URL privada de RPC da Solana via `PUMPGROK_RPC__ENDPOINTS` (por padrão as leituras usam `https://api.mainnet-beta.solana.com`)

Um `uv.lock` versionado trava todas as dependências. Nenhuma chave de API é necessária para os endpoints públicos usados nas leituras.

## Estrutura do projeto

| Caminho | Papel |
|---------|-------|
| `agents/` | Definições dos dez assentos e instruções permanentes |
| `skills/` | Trinta e cinco procedimentos `SKILL.md` |
| `rules/` | Constituição da mesa sempre aplicada (`pumpgrok-team.mdc`) |
| `src/pumpgrok/` | CLI de operação e registro de ferramentas (JSON na saída padrão; nunca assina nem envia) |
| `scripts/` | Linter de repositório `check.sh` |
| `src/pumpgrok/engine/` | Motor de triagem. Anteriormente a árvore vendored `vendor/grokbot-pumpfun/`, aposentada na Fase 4; pin `409e74c905faa0e9de42e918efe2c604f206856e` mantido como histórico em `docs/VENDOR_PIN.md`; procedimento voltado à mesa em `skills/grokbot-pipeline` |
| `plugin.json` | Manifesto raiz de plugins de agente |
| `.claude-plugin/`, `.cursor-plugin/`, `.grok-plugin/` | Metadados de plugin específicos de cada host |
| `SETUP.md` | Bootstrap passo a passo da mesa no Grok Bot |
| `banner.jpg` | Arte principal do README |

## Documentação

- [ARCHITECTURE.md](../../ARCHITECTURE.md) — limites dos módulos, fluxo de tickets, persistência
- [SETUP.md](../../SETUP.md) — procedimento de bootstrap no Grok Bot
- [docs/RENAME.md](../RENAME.md) — nota de migração de PumpGrok para PumpDesk
- [CONTRIBUTING.md](../../CONTRIBUTING.md) — como contribuir, incluindo as regras de assentos e portões
- [LICENSE](../../LICENSE) — GNU Affero General Public License v3.0

READMEs de subdiretórios: [agents/README.md](../../agents/README.md), [skills/README.md](../../skills/README.md), [rules/README.md](../../rules/README.md), [scripts/README.md](../../scripts/README.md).

## Propriedade e licença

Copyright (c) 2026 Spectrum Web Co LLC. Identidade associada: swcstudiospace.

O PumpDesk é licenciado sob a GNU Affero General Public License v3.0. Veja [LICENSE](../../LICENSE). O nome PumpDesk aqui se refere a este projeto; ele não tem afiliação com outras ferramentas que usem nome semelhante.

## Modo de eventos da v4 (observabilidade e hospedagem)

A mesa possui dois modos de ativação (*wake modes*). Cadência (*cadence*) consulta em intervalo fixo (padrão). O modo de eventos (`wake_mode=event`, `pumpgrok run --wake-mode event`) despacha os assentos a partir do barramento de eventos em vez de fazer *polling*. `pumpgrok doctor` exibe o runtime da v4 em modo somente leitura: profundidade do barramento de eventos, estados das fontes, janelas de orçamento do Grok, estágios das estratégias, *kills* ativos e atestação do assinador (apenas nome e fonte, nunca um valor secreto). `var/health.json` e o registro de métricas trazem as seções de eventos, estratégias e promoção ao lado do corpo de saúde já existente. As regras de alerta ficam em `docs/observability/alerts.yaml` e referenciam apenas métricas expostas pelo registro. Execuções hospedadas usam um único `PUMPGROK_STATE_DIR` absoluto com um volume nomeado no compose; o perfil de demonstração em *replay* executa a *fixture* incluída, enquanto o serviço padrão executa o diretório raiz *paper* com dados ao vivo. A operação *live* permanece bloqueada: `run --mode live` sai com código 3.

O relatório do barramento traz a profundidade e o mapa de faixas (*lanes*). `var/health.json` traz as seções `events`, `strategies` e `promotion`, e o registro de métricas adiciona contadores de P/L por estratégia e um medidor (*gauge*) de estágio emitidos apenas no modo de eventos (veja `src/pumpgrok/supervisor/metrics_events.py`). A suíte de *soak* do modo de eventos roda na CI noturna (`PUMPGROK_REQUIRE_SOAK=1` com `-m slow` em `.github/workflows/ci.yml`).

## Aviso de risco

O PumpDesk é software, não aconselhamento financeiro, e nada neste repositório é uma recomendação de compra ou venda de qualquer ativo. Memecoins e outros criptoativos são extremamente voláteis; você pode perder parte ou todo o dinheiro que operar, rapidamente. Resultados em *paper* e *backtest* não preveem resultados reais. Se você ativar operações reais (*live*), o faz por sua conta e risco, com dinheiro que pode perder, e você é responsável por cumprir as leis do local onde vive. O software é fornecido sob a AGPL-3.0 sem garantia de qualquer tipo.
