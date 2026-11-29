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

| Rótulo | Significado | n |
|---|---|---|
| Gv | lacuna **verificada** por execução (witness executado) | 4 |
| Gs | lacuna por **SPEC** (viola regra explícita, não executada) | 10 |
| Gr | lacuna por **raciocínio** (divergência descrita, não executada) | 14 |
| Ep | equivalente (mesmo comportamento observável) | 3 |
| Em | só muda mensagem de erro, que o oráculo não verifica | 4 |
| U | não classificado (exige leitura mais profunda) | 43 |

- Lacunas (Gv+Gs+Gr): **28 de 78 = 35,9%** (IC 95% Wilson: 26,1% a 47,0%).
- Entre os classificados (35): **80%** são lacunas (IC 95%: 64,1% a 90,0%).
- **55% da amostra ficou sem classificação**. A estimativa acima vale só para o subconjunto classificado, que pode não
  ser representativo.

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
   errado em casos que o oráculo não cobre. Esses três são os primeiros a corrigir.
3. **Consequência direta para as conclusões de benchmark:** um agente que escreve código com essas falhas pode passar
   no oráculo. Assim, parte do "solve rate" pode medir cobertura do teste, não correção.

## 4. Limitações (importantes)

- **Mutantes só da referência.** Não há implementações alternativas corretas independentes. O teste de falso negativo
  é fraco: a invariância a reescrita é o único teste de "aceitar correto", e ele é trivial.
- **Amostra pequena e 55% sem classificação.** Os IC acima são para a amostra, não para o corpus inteiro.
- **Gs e Gr não foram executados** (exceto onde indicado). São inferências a partir do código e da SPEC. Só Gv é verificado.
- **Equivalência é indecidível em geral.** A classificação Ep usa raciocínio caso a caso.
- **Replica o verificador em Python.** `verifier.ts` não foi chamado. A lógica (cwd, PYTHONPATH, códigos de saída) foi
  copiada e comparada à leitura do TypeScript, não executada contra ele.
- **Só o corpus `dv-eval`.** A fatia externa (`tb-*`, Terminal-Bench) não foi auditada.
- **Sem replicação independente** das conclusões; um segundo revisor deveria reclassificar a amostra.

## 5. Próximos passos recomendados

1. Acrescentar ao oráculo, por tarefa, casos de: entrada sem terminador final; último caractere; limites exatos da SPEC;
   três ou mais elementos com sobreposição no fim.
2. Escrever pelo menos uma **implementação correta independente** por tarefa, para medir falso negativo de verdade.
3. Reclassificar as 43 amostras U e expandir a amostra até que a proporção de classificados seja ≥ 90%.
4. Executar Gs e Gr como witnesses automáticos, para que a classificação não dependa de leitura.
5. Repetir a auditoria a cada alteração no corpus, como teste de regressão do próprio oráculo.

## 6. Arquivos

- `audit.py`: auditoria (sanidade, reescrita, mutação).
- `show_survivors.py`: mostra a linha exata alterada em cada sobrevivente.
- `results/audit.json`: resultados brutos (todos os sobreviventes).
- `sample_labels.json`: classificação da amostra, com legenda.
