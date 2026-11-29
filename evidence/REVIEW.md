# Revisão: práticas do dv-agent frente à engenharia empírica externa

Objetivo: separar o que está certo do que está errado ou incompleto, com base em referências externas verificadas
nesta sessão. Os dados são os publicados em `BENCHMARK-REPORT.md` (commit `ed40c54` do `oigorbrito/dv-agent`).

Veredito: **ACERTA** (prática alinhada e verificada), **ERRA** (prática incorreta ou enganosa),
**LACUNA** (falta a prática), **PARCIAL** (há algo, mas incompleto).

## 1. Tabela de veredito

| # | Prática do dv-agent | Referência externa | Veredito | Evidência nesta revisão |
|---|---|---|---|---|
| 1 | Intervalo de Wilson 95% para taxa de resolução | Miller (2024) recomenda reportar incerteza junto da média; Wilson evita o problema de Wald em 0/n e n/n | **ACERTA** | Reproduzi os intervalos publicados (6/9 → 35,4–87,9%; 25/27 → 76,6–97,9%) |
| 2 | Comparação pareada entre políticas na mesma tarefa | Miller (2024) recomenda comparações pareadas e diferenças com IC | **ACERTA** | Mesmo tarefas em todos os braços |
| 3 | Bootstrap pareado reamostrando **tarefas** | Miller (2024): reamostrar pela unidade de amostragem | **ACERTA** | Reproduzi o IC do roteador − Sonnet no holdout: [0; +0,111], igual ao publicado |
| 4 | Wilson com n = execuções (27) como se fossem independentes | Miller (2024): execuções da mesma tarefa são correlacionadas; agrupar pela tarefa | **PARCIAL** | Ver §2. Hipótese de subestimação forte **não se confirmou** no holdout (razão de EP 0,97–1,02). O procedimento correto continua sendo agrupar |
| 5 | Pass^k (todas as réplicas resolvidas) | τ-bench define pass^k como métrica de consistência, mostrando queda rápida com k | **ACERTA** | O relatório reporta pass^k por política |
| 6 | Partição de calibração separada do holdout, com loader que recusa vazamento | Boa prática de validação: critério escolhido fora dos dados de teste | **ACERTA** | `loadRoutingHistory` recusa holdout e ledgers repetidos |
| 7 | Oráculo com validação: referência passa, variante errada falha; controle negativo | Auditorias de benchmark (ver §3) mostram que testes falhos inflam ou rebaixam resultados | **ACERTA**, mas **LACUNA** de auditoria sistemática | Um defeito real de especificação foi pego (`tb-jsonl-top-aggregates`, 6/6 falhas em todos os braços) e corrigido com v2 da fatia |
| 8 | Poder estatístico antes da coleta | Miller (2024) inclui análise de potência | **LACUNA** | Nenhuma análise de potência foi feita. Ver §2: detectar o efeito observado no roteador exigiria ~71 tarefas |
| 9 | Pré-registro da regra de decisão | Prática geral de estudos comparativos (princípio, sem fonte verificada nesta sessão) | **PARCIAL** | Há pré-registro para calibração, mas os resultados são interpretados depois da coleta |
| 10 | Um ponto de operação por política | Hybrid LLM (Ding et al., ICLR 2024) ajusta um limiar de qualidade e mostra a curva de trade-off; FrugalGPT compara custo e acurácia em curva | **LACUNA** | Cada braço roda uma configuração. Não há varredura de orçamento ou limiar |
| 11 | Custo medido em tokens (assinatura), USD estimado | RouteLLM e Hybrid LLM medem custo com preço por modelo | **ERRA** (comparação) / **LACUNA** (medida) | Tokens de modelos diferentes não são comparáveis em custo. "Economia de tokens" não é economia de dinheiro |
| 12 | Teto de turnos e de tokens de saída nos braços | Ablação sem o fator confundidor | **LACUNA** | O teto cortou 5/12 e 6/8 steps do editor. Não há braço sem teto |
| 13 | Temperatura: aplicada ao Sonnet, não ao Haiku | Medir a variância entre réplicas quando não há controle | **PARCIAL** | O relatório declara a limitação. Falta quantificar a variância por modelo |
| 14 | Falhas de infraestrutura (HTTP 429) tratadas como ausência de medição | Tratar dados faltantes de forma explícita | **PARCIAL** | Declarado, mas o holdout ficou sem os braços Haiku e preditivo. A comparação central não tem dado |
| 15 | Dados brutos citados mas não versionados (`runs/` fora do git) | Harbor e Inspect entregam logs de avaliação como artefato | **ERRA** | Um leitor externo não consegue reproduzir as tabelas só com o repositório |
| 16 | Contaminação da fatia externa (Terminal-Bench é público) | SWE-bench Verified: auditoria da OpenAI indica risco de contaminação e testes falhos | **LACUNA** | Não há avaliação de contaminação |
| 17 | Roteador preditivo com atalho calibrado | RouteLLM e Hybrid LLM avaliam o roteador com o limiar aprendido | **LACUNA** | No holdout o limiar ficou `null`, então o atalho nunca foi exercitado |
| 18 | Conclusões com cautela: "não sustentada", "sugestiva", "inconclusiva" | Padrão de relato estatístico | **ACERTA** | O relatório evita afirmar vantagem onde o IC cruza zero |

## 2. O que a reanálise mostrou (dados do próprio relatório)

Scripts: `reanalysis_dvagent.py` (saída em `reanalysis_output.txt`) e `stats.py` (testes em `test_stats.py`, 11 testes).

**Holdout N=3 (9 tarefas × 3 réplicas):**

| Braço | Relatado (Wilson, n=27) | Agrupado por tarefa | Razão EP ingênuo/agrupado |
|---|---|---|---|
| Haiku single | 25/27 [76,6; 97,9] | [81,5; 100] | 0,97 |
| Sonnet single | 26/27 [81,7; 99,3] | [88,9; 100] | 1,02 |
| Roteador | 27/27 [87,5; 100] | [100; 100] | 1,00 |

- **Correção do meu palpite:** eu esperava que o cálculo ingênuo subestimasse a incerteza. Aqui ele não subestima,
  porque as falhas são poucas e espalhadas. Esse é um caso em que o método do projeto está adequado.
- **Pareado:** roteador − Sonnet: +0,037, IC [0; +0,111], teste do sinal p = 1,0. Roteador − Haiku: +0,074, IC
  [0; +0,185], p = 0,5. Nenhuma diferença de resolução é significativa.
- **Poder:** com a variância observada entre tarefas (dp = 0,111), detectar +0,037 com 80% de poder exige **~71 tarefas**.
  Com o Haiku (+0,074, dp = 0,147), são ~31. Com a fatia frontier (ladder − single, +0,333, dp = 0,333), são ~8.

**Frontier 3×3:** com 3 tarefas, o IC agrupado do `single` vai de 33% a 100%. Não há inferência possível.
A conclusão correta é a que o relatório já dá: sinal sugestivo, não conclusivo.

**Observação sobre o bootstrap percentil:** com 9 ou 3 tarefas, o bootstrap percentil é instável e tende a
subcobrir. Para essas quantidades, o correto é tratar os intervalos como indicativos e usar o teste exato com
contagem de tarefas.

## 3. Referências usadas (verificadas por busca nesta sessão)

- Miller, E. (2024). *Adding Error Bars to Evals: A Statistical Approach to Language Model Evaluations*.
  [arXiv:2411.00640](https://arxiv.org/abs/2411.00640). Resumo da Anthropic:
  [anthropic.com/engineering/statistical-approach-to-model-evals](https://www.anthropic.com/engineering/statistical-approach-to-model-evals).
- Yao et al. (2024). *τ-bench*. [arXiv:2406.12045](https://arxiv.org/abs/2406.12045). Define pass^k.
- Harbor e Terminal-Bench, [github.com/harbor-framework/harbor](https://github.com/harbor-framework/harbor) e
  [github.com/harbor-framework/terminal-bench](https://github.com/harbor-framework/terminal-bench). Framework de avaliação
  com containers. Verificado apenas pelo README indexado na busca; versão e API não conferidas.
- Inspect AI, UK AI Security Institute, [github.com/UKGovernmentBEIS/inspect_ai](https://github.com/UKGovernmentBEIS/inspect_ai),
  documentação em [inspect.aisi.org.uk](https://inspect.aisi.org.uk). Framework de avaliação com logs estruturados.
  Verificado apenas pela busca.
- Ding et al. (2024). *Hybrid LLM: Cost-Efficient and Quality-Aware Query Routing*. ICLR 2024,
  [arXiv:2404.14618](https://arxiv.org/abs/2404.14618).
- Ong et al. (2024). *RouteLLM*. [arXiv:2406.18665](https://arxiv.org/abs/2406.18665).
- Chen, Zaharia e Zou (2023). *FrugalGPT*. [arXiv:2305.05176](https://arxiv.org/abs/2305.05176).
- Auditoria de SWE-bench Verified pela OpenAI (fev. 2026):
  [openai.com/index/why-we-no-longer-evaluate-swe-bench-verified](https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/).
  A figura de 59,4% de testes falhos vem de uma única auditoria sobre um subconjunto selecionado, sem replicação
  independente encontrada. Revisão da Epoch AI:
  [epoch.ai/benchmarks/swe-bench-verified/review](https://epoch.ai/benchmarks/swe-bench-verified/review).

## 4. Próximos passos, em ordem de valor por evidência

1. **Auditoria do oráculo.** Para cada tarefa do corpus, uma solução correta e uma errada escrita à mão. Medir falsos
   positivos e falsos negativos do `check.py`. Esse é o primeiro ponto de falha de qualquer conclusão.
2. **Varredura de custo-qualidade.** Rodar a escada variando o teto e o limiar, em vez de um ponto. Reportar a curva,
   como Hybrid LLM e FrugalGPT.
3. **Protocolo pré-registrado** antes de nova coleta: pergunta, critério de decisão, número de tarefas com análise de
   potência, braços, tetos e a regra para dados faltantes.
4. **Braço sem teto de turnos** para isolar o efeito do corte.
5. **Dados versionados com hash**: summaries, ledgers e o script de reprodução, ou um formato compatível com Inspect ou Harbor.
6. **Avaliar Harbor e Inspect** para a fatia externa, antes de escrever código de avaliação próprio. Isso é uma
   decisão de reutilização a verificar, não uma conclusão.

## 5. Modelo de pré-registro (para copiar)

```
Pergunta:            (ex.: o roteador iguala o Sonnet em resolução com menos custo em tokens?)
Unidade:             tarefa (n = número de tarefas, justificado pela análise de potência)
Efeito mínimo:       (ex.: diferença de resolução de 5 pontos, equivalência com margem δ)
Potência:            80%, α = 0,05, dp estimado de: (fonte)
Braços e configuração: (modelo, política, teto de tokens, teto de turnos, temperatura)
Critério de sucesso: (ex.: IC 95% do pareado por tarefa excluindo zero em tokens; resolução não inferior a −δ)
Dados faltantes:     (ex.: HTTP 429 é reexecutado até N vezes; falha persistente conta como não resolvida)
Análise:            (teste e reamostragem fixados antes da coleta)
Congelamento:        (hash do corpus, do oráculo e do protocolo, commit antes da coleta)
```
