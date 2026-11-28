# ladder-core

Política de escalonamento por degraus (escada de modelos), separada do harness. Implementação de referência em
Python, com paridade testada contra a política TypeScript original do `dv-agent`.

## Contrato

`contract/ladder-v1.schema.json`: uma requisição JSON por linha no stdin, uma resposta JSON por linha no stdout,
na mesma ordem. Erros de configuração voltam como `{"ok": false, "error": "..."}`, com a mesma mensagem da
implementação TypeScript. Nomes de campo seguem o TypeScript (camelCase) para que a paridade seja literal.

Políticas suportadas: `single`, `ladder` (escalada guiada por oráculo) e `architect_editor`.

## Executar

```bash
echo '{"schema":"ladder-decide-request-v1","policy":{"kind":"single","model":{"provider":"a","modelId":"b"},"globalMaxCostUsd":1},"history":[]}' \
  | python3 -m ladder_core.cli
```

Testes (a partir de `ladder-core/`):

```bash
python3 -m unittest discover -s tests -v
```

Os testes de paridade exigem `node` 22+ (Node executa o `.ts` com `--experimental-strip-types`). Sem `node`, esses
testes **falham** (falha fechada), não são pulados em silêncio.

## O que os testes provam

- `ProvenanceTest`: o `policy.ts` vendorizado tem o hash registrado em `PROVENANCE.json`.
- `ContractSchemaTest`: requisições geradas e respostas obedecem ao schema.
- `PolicyBehaviourTest`: propriedades documentadas (escalada em `fail`, não escalar em `provider_error` por padrão,
  orçamento, `startRung`, fluxo architect/editor, erros).
- `ProcessBoundaryTest`: o módulo funciona como processo, na ordem das respostas.
- `ParityWithTypeScriptTest`: 2.400 requisições determinísticas (seed `20260628`), comparadas uma a uma com a
  política TypeScript. Também verifica cobertura mínima (todos os desfechos, escaladas, erros, architect/editor).
- `ParitySensitivityTest`: uma mutação conhecida (escalar também em `provider_error`) **precisa** produzir
  divergências. Se não produzir, a paridade é cega e o teste falha.

## O que não provam

- Não há provedor real. Os testes são do cálculo de decisão, não do comportamento de modelos.
- A sensibilidade da mutação é baixa: 12 de 2.400 casos divergem. Ela detecta o desvio, mas uma mutação mais sutil
  pode passar. Ampliar o gerador é o próximo passo se isso for relevante.
- Só a política é coberta. O adaptador de harness (Pi, Codex, outros) ainda não existe.

## Fontes

- `parity/ts/vendor/policy.ts`: cópia byte a byte de `oigorbrito/dv-agent` @ `ed40c54`
  (`packages/dv-core/src/router/policy.ts`). Não editar; ver `PROVENANCE.json`.
