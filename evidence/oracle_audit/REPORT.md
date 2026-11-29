# Auditoria dos oráculos do corpus dv-eval

Escopo: os 19 oráculos positivos e o controle negativo de `packages/dv-eval/corpus` (dv-agent @ `ed40c54`).
Reprodução: `python3 audit.py` (≈4 min, sem chamadas a modelos, seed `20261129`). Resultados brutos em `results/audit.json`.

## 1. Veredito em uma frase

Os oráculos são **corretos nos caminhos que testam**, mas **deixam passar uma fração grande de mutações que a SPEC
proíbe**, concentradas em bordas: fim de entrada sem terminador, limites exatos e operandos específicos.

## 2. Resultados

### A. Sanidade (19 tarefas positivas)

| Verificação | Resultado |
|---|---|
| Stub do workspace falha | 19/19 |
| Referência (`offline/strong`) passa | 19/19 |
| Referência passa de novo (estabilidade) | 19/19 |
| Variante errada (`offline/cheap`) falha | 19/19 |
| Controle negativo falha com a referência | 1/1 (esperado) |

### B. Invariância a reescrita (falso positivo ao contrário)

A referência reescrita pelo AST (mesma semântica, texto diferente, com comentário) **passa em 19/19**.
Os oráculos não dependem de formatação. Isso não prova que aceitam **qualquer** implementação correta, porque só há uma
implementação de referência por tarefa.

### C. Teste de mutação

| | Valor |
|---|---|
| Mutantes gerados (amostra com seed, até 150 por tarefa) | 1.254 |
| Mortos (oráculo falha ou não dá veredito) | 956 |
| **Sobreviventes (oráculo passa)** | **298 (23,8%)** |

Sobreviventes por tipo de mutação: constantes (0↔±1, 1↔2) são a maioria (≈220 dos 298); seguem comparações,
operadores aritméticos e booleanos.

Sobrevivente **não é prova de falha**. Pode ser um mutante equivalente (mesma semântica observável) ou uma lacuna do oráculo.
Para separar os dois casos, classifiquei uma amostra.

### D. Classificação da amostra de sobreviventes

Amostra estratificada: até 5 sobreviventes por tarefa, seed fixa. Total: **78**. Rótulos em `sample_labels.json`.
Classificação em duas passadas: a primeira por leitura do código, a segunda consultando a SPEC e lendo o contexto
de cada item que estava sem rótulo (42 de 43).

| Rótulo | Significado | n |
|---|---|---|
| Gv | lacuna **verificada** por execução (witness executado) | 4 |
| Gs | lacuna por **SPEC** (viola regra explícita da SPEC; não executada) | 26 |
| Gr | lacuna por **raciocínio** (divergência observável descrita; não executada) | 22 |
| Ep | equivalente (mesmo comportamento observável, por raciocínio) | 19 |
| Em | só muda mensagem/contexto de erro, que o oráculo não verifica | 6 |
| U | não classificado (ver abaixo) | 1 |

- Lacunas (Gv+Gs+Gr): **52 de 78 = 66,7%** (IC 95% Wilson: 55,6% a 76,1%).
- Entre os classificados (77): **67,5%** são lacunas (IC 95%: 56,5% a 76,9%).
- Só **Gv** (4 casos) foi executado. Gs e Gr são inferências a partir da SPEC e do código.
- Um caso fica não classificado: `vmgc/vm.py#18` (linha do trace de um frame com `ip == 0`). Depende de um erro
  antes de qualquer instrução, e a SPEC não define a linha nesse caso.

Equivalentes verificados por execução: `easy-04 rle#19` foi testado em três entradas (`'a'`, `'2a'`, `''`) com saída
idêntica. Isso é evidência empírica limitada, não prova.

Equivalentes por raciocínio com dependência de uso: `medium-03` (cores só comparadas por igualdade) e
`medium-05 #59` (buckets de mesmo início são indistinguíveis para espera e limite).

### E. Witnesses verificados por execução

Rodados contra o `csvnorm.py` de referência e contra o mutante correspondente:

| Entrada | Referência | Mutante | Problema |
|---|---|---|---|
| `"a"` (aspas fechando no fim, sem terminador) | `[['a']]` | `IndexError` | quebra por leitura além do fim |
| `"a""` (aspas não fechadas) | `ValueError` | aceita, `[['a"']]` | não detecta entrada malformada |
| `\n\rb` | `[['b']]` | `[]` | perde registro após `\n\r` |

Em `medium-02-interval-scheduler`, `merge_intervals` com três intervalos `[9–10], [11–12], [11:30–13]` dá:
- referência: `[(9,10), (11,13)]`
- mutante (`merged[-0]` no lugar de `merged[-1]`): `[(11,13), (11,12)]`

Nenhum oráculo testa o caso em que a última fusão sobrepõe, com três intervalos.

Lacunas por SPEC, sem execução: `medium-04` aceita `ttl = 0` (a SPEC diz `ttl <= 0` → `ValueError`), `easy-05` aceita
`max_len = 1` (a SPEC só rejeita `< 1`), `easy-05` usa default 41 em vez de 40, `medium-05` rejeita `window_ms = 1`
(a SPEC exige `>= 1`).

## 3. O que isso significa para o projeto

1. **Os oráculos não estão validados.** Passar na referência e reprovar na variante errada é necessário, não suficiente.
   A taxa de sobreviventes mostra que a cobertura de bordas é baixa.
2. **Padrão recorrente:** a) entrada sem terminador final; b) limites exatos da SPEC (`0`, `1`, `max`); c) operando
   errado em casos que o oráculo não cobre; d) contadores e ordem de saída que a SPEC fixa mas o oráculo não lê
   (`dropped`, `state()` ordenado, níveis de onda). Esses são os primeiros a corrigir.
3. **Consequência direta para as conclusões de benchmark:** um agente que escreve código com essas falhas pode passar
   no oráculo. Assim, parte do "solve rate" pode medir cobertura do teste, não correção.

## 4. Limitações (importantes)

- **Mutantes só da referência.** Não há implementações alternativas corretas independentes. O teste de falso negativo
  é fraco: a invariância a reescrita é o único teste de "aceitar correto", e ele é trivial.
- **Amostra pequena.** Os IC acima são para a amostra (78 casos, 5 por tarefa), não para o corpus inteiro. A amostra não é ponderada pelo número de sobreviventes por tarefa.
- **Gs e Gr não foram executados.** São inferências a partir da SPEC e do código. Só Gv e o equivalente de `easy-04 rle#19` foram verificados por execução.
- **Classificação feita por um único revisor.** Uma segunda leitura independente é necessária antes de tomar a taxa como fato.
- **Equivalência é indecidível em geral.** A classificação Ep usa raciocínio caso a caso.
- **Replica o verificador em Python.** `verifier.ts` não foi chamado. A lógica (cwd, PYTHONPATH, códigos de saída) foi
  copiada e comparada à leitura do TypeScript, não executada contra ele.
- **Só o corpus `dv-eval`.** A fatia externa (`tb-*`, Terminal-Bench) não foi auditada.
- **Sem replicação independente** das conclusões; um segundo revisor deveria reclassificar a amostra.

## 5. Próximos passos recomendados

1. Acrescentar ao oráculo, por tarefa, casos de: entrada sem terminador final; último caractere; limites exatos da SPEC;
   três ou mais elementos com sobreposição no fim.
2. Escrever pelo menos uma **implementação correta independente** por tarefa, para medir falso negativo de verdade.
3. Resolver o caso U restante (`vm.py#18`) e expandir a amostra, com segunda leitura independente.
4. Executar Gs e Gr como witnesses automáticos (26 + 22 casos), para que a classificação não dependa de leitura.
5. Repetir a auditoria a cada alteração no corpus, como teste de regressão do próprio oráculo.

## 6. Arquivos

- `audit.py`: auditoria (sanidade, reescrita, mutação).
- `show_survivors.py`: mostra a linha exata alterada em cada sobrevivente.
- `results/audit.json`: resultados brutos (todos os sobreviventes).
- `sample_labels.json`: classificação da amostra, com legenda.
