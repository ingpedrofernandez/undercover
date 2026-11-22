// Stands in for the agent's service in the end-to-end tests: it records each
// claim the backend asks it to resume, listed at /resumed, each dispatch,
// evaluation or round it is asked to start, listed at /started, and each decision
// on a proposal, listed at /decided.
import {
  type IncomingMessage,
  type ServerResponse,
  createServer,
} from "node:http";

const resumed: string[] = [];
const started: Record<string, unknown>[] = [];
const decided: Record<string, unknown>[] = [];

async function body(
  request: IncomingMessage,
): Promise<Record<string, unknown>> {
  let text = "";
  for await (const chunk of request) text += String(chunk);
  return JSON.parse(text) as Record<string, unknown>;
}

function list(response: ServerResponse, items: unknown[]) {
  response
    .writeHead(200, { "content-type": "application/json" })
    .end(JSON.stringify(items));
}

const KINDS: Record<string, string> = {
  dispatches: "dispatch",
  evaluations: "evaluation",
  rounds: "round",
};

function record(
  request: IncomingMessage,
  response: ServerResponse,
  into: Record<string, unknown>[],
  extra: Record<string, unknown>,
) {
  void body(request).then((asked) => {
    into.push({ ...extra, ...asked });
    response.writeHead(202).end();
  });
}

createServer((request, response) => {
  const url = request.url ?? "";
  const post = request.method === "POST";
  const resume = /^\/api\/claims\/([^/]+)\/resume$/.exec(url);
  const start = /^\/api\/(dispatches|evaluations|rounds)$/.exec(url);
  const decide = /^\/api\/rounds\/(\d+)\/proposals\/(\d+)\/decide$/.exec(url);
  if (post && resume) {
    resumed.push(resume[1]);
    response.writeHead(202).end();
  } else if (post && start) {
    record(request, response, started, { kind: KINDS[start[1]] });
  } else if (post && decide) {
    record(request, response, decided, {
      round_id: Number(decide[1]),
      proposal_id: Number(decide[2]),
    });
  } else if (post && /^\/api\/rounds\/\d+\/stop$/.test(url)) {
    response.writeHead(202).end();
  } else if (url === "/resumed") {
    list(response, resumed);
  } else if (url === "/started") {
    list(response, started);
  } else if (url === "/decided") {
    list(response, decided);
  } else {
    response.writeHead(404).end();
  }
}).listen(8003, "127.0.0.1");
