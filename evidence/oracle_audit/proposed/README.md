# Correções propostas aos oráculos (não aplicadas ao dv-agent)

Status: **proposta, não aplicada**. O dv-agent está só como clone de leitura, e a permissão de escrita foi negada.
Para aplicar: `git apply oracle-fixes.patch` no `dv-agent`, depois **congelar nova versão do corpus** (o hash do
oráculo muda, e o contrato de benchmark exige isso).

## O que o patch adiciona (só checks novos; nenhum existente foi removido)

| Tarefa | Checks novos | Lacuna que fecha |
|---|---|---|
| easy-03 csv | registro final sem terminador; aspas fecham no fim; aspas não fechadas no fim; CR final; `\n\r` | fim de entrada (witnesses verificados) |
| medium-02 scheduler | três intervalos com sobreposição na última fusão | `merged[-0]` (witness verificado) |
| medium-04 ttl | `ttl=0` é ValueError; `default_ttl=1` válido e expira | limite exato da SPEC |
| easy-05 slug | `max_len=1` aceito; default 40 | limite exato da SPEC |

## Validação

- A referência (`offline/strong`) passa em todos os checks novos, em todas as 4 tarefas.
- A variante errada (`offline/cheap`) continua falhando.
- Os checks foram escritos a partir da SPEC, não ajustados aos mutantes.

## Efeito medido (mesma seed e mesmos mutantes)

| Tarefa | Mutantes | Sobreviventes antes → depois |
|---|---|---|
| easy-03-csv-normalizer | 55 | 14 → 4 |
| medium-02-interval-scheduler | 35 | 12 → 9 |
| medium-04-lru-ttl-cache | 43 | 3 → 0 |
| easy-05-slug-dedup | 20 | 8 → 6 |
| **Total** | **153** | **37 → 19** (−49%) |

Detalhes por mutante em `after-4tasks.json`.

## Limitações

- Os 19 sobreviventes restantes **não foram classificados**. A queda não diz que o oráculo está completo.
- Só 4 de 19 tarefas. As demais continuam com o oráculo atual.
- Os checks foram validados só contra a referência e contra a variante errada. Não há implementação independente correta.
- A seção "registro final sem terminador" de easy-03 tem um rótulo com barras duplicadas (`\\n\\r`), cosmético.
