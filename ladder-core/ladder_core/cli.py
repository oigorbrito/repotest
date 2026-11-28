"""Ponto de entrada de processo do ladder-core (contrato ladder-v1).

Uso: python -m ladder_core.cli < requisicoes.jsonl > respostas.jsonl
Uma requisição JSON por linha; uma resposta JSON por linha, na mesma ordem. Erros viram {"ok": false, "error": ...}.
"""

from __future__ import annotations

import json
import sys
from typing import Any, TextIO

from ladder_core.policy import build_policy

REQUEST_SCHEMA = "ladder-decide-request-v1"


def handle_request(request: dict[str, Any]) -> dict[str, Any]:
    try:
        if request.get("schema") != REQUEST_SCHEMA:
            raise ValueError(f"schema desconhecido: {request.get('schema')}")
        policy = build_policy(request["policy"])
        decision = policy.decide(request["history"])
        return {"ok": True, "decision": decision}
    except Exception as exc:  # noqa: BLE001 - erro vira resposta contratual, não queda do processo
        return {"ok": False, "error": str(exc)}


def process_stream(stdin: TextIO, stdout: TextIO) -> None:
    for line in stdin:
        if line.strip() == "":
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError as exc:
            response: dict[str, Any] = {"ok": False, "error": f"JSON inválido: {exc.msg}"}
        else:
            response = handle_request(request)
        stdout.write(json.dumps(response, ensure_ascii=False) + "\n")


def main() -> int:
    process_stream(sys.stdin, sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
