// Executor de referência em TypeScript: mesmo contrato ladder-v1 do ladder_core, usando a política original vendorizada.
// Uso: node --experimental-strip-types parity/ts/run_decide.ts < requisicoes.jsonl
import { readFileSync } from "node:fs";
import { ArchitectEditorPolicy, ExecutionGuidedLadderPolicy, SingleModelPolicy } from "./vendor/policy.ts";

type Spec = Record<string, any>;

function build(spec: Spec): { decide(history: any[]): unknown } {
	switch (spec.kind) {
		case "single":
			return new SingleModelPolicy(spec.model, spec.globalMaxCostUsd);
		case "ladder":
			return new ExecutionGuidedLadderPolicy({
				rungs: spec.rungs,
				globalMaxCostUsd: spec.globalMaxCostUsd,
				escalateOnStatuses: spec.escalateOnStatuses,
				startRung: spec.startRung,
			});
		case "architect_editor":
			return new ArchitectEditorPolicy({
				architect: spec.architect,
				editor: spec.editor,
				globalMaxCostUsd: spec.globalMaxCostUsd,
				maxEditorAttempts: spec.maxEditorAttempts,
			});
		default:
			throw new Error(`kind desconhecido: ${spec.kind}`);
	}
}

function handle(line: string): unknown {
	try {
		const request = JSON.parse(line);
		if (request.schema !== "ladder-decide-request-v1") {
			throw new Error(`schema desconhecido: ${request.schema}`);
		}
		const policy = build(request.policy);
		const decision = policy.decide(request.history);
		return { ok: true, decision };
	} catch (exc) {
		return { ok: false, error: (exc as Error).message };
	}
}

const lines = readFileSync(0, "utf8").split("\n");
const out: string[] = [];
for (const line of lines) {
	if (line.trim() === "") continue;
	out.push(JSON.stringify(handle(line)));
}
process.stdout.write(out.join("\n") + (out.length ? "\n" : ""));
