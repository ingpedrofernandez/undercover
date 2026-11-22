// Stands in for Supabase Auth in the end-to-end tests: it signs tokens with a
// key of its own, serves its public key and answers the browser's cross-origin
// checks. Any handler's email signs in with the one password below.
import { generateKeyPairSync, sign } from "node:crypto";
import {
  type IncomingMessage,
  type ServerResponse,
  createServer,
} from "node:http";

const PASSWORD = "stand-in-password";
const KEY_ID = "stand-in";
const HOUR = 3600;
const { publicKey, privateKey } = generateKeyPairSync("ec", {
  namedCurve: "P-256",
});

const encoded = (value: object) =>
  Buffer.from(JSON.stringify(value)).toString("base64url");

function accessToken(email: string, expires: number): string {
  const header = encoded({ alg: "ES256", typ: "JWT", kid: KEY_ID });
  const claims = encoded({
    sub: email,
    aud: "authenticated",
    role: "authenticated",
    email,
    exp: expires,
  });
  const signed = `${header}.${claims}`;
  const signature = sign("sha256", Buffer.from(signed), {
    key: privateKey,
    dsaEncoding: "ieee-p1363",
  }).toString("base64url");
  return `${signed}.${signature}`;
}

function session(email: string) {
  const expires = Math.floor(Date.now() / 1000) + HOUR;
  return {
    access_token: accessToken(email, expires),
    token_type: "bearer",
    expires_in: HOUR,
    expires_at: expires,
    refresh_token: "stand-in-refresh",
    user: {
      id: email,
      aud: "authenticated",
      role: "authenticated",
      email,
      app_metadata: {},
      user_metadata: {},
      created_at: "2026-01-01T00:00:00Z",
    },
  };
}

async function body(request: IncomingMessage) {
  let text = "";
  for await (const chunk of request) text += String(chunk);
  return JSON.parse(text) as { email: string; password: string };
}

function json(response: ServerResponse, status: number, value: object) {
  response
    .writeHead(status, { "content-type": "application/json" })
    .end(JSON.stringify(value));
}

async function signIn(request: IncomingMessage, response: ServerResponse) {
  const { email, password } = await body(request);
  if (password === PASSWORD && email.endsWith("@undercover.example"))
    json(response, 200, session(email));
  else
    json(response, 400, {
      code: 400,
      error_code: "invalid_credentials",
      msg: "Invalid login credentials",
    });
}

createServer((request, response) => {
  response.setHeader("access-control-allow-origin", "*");
  response.setHeader("access-control-allow-methods", "GET, POST, OPTIONS");
  response.setHeader(
    "access-control-allow-headers",
    request.headers["access-control-request-headers"] ?? "*",
  );
  const url = request.url ?? "";
  if (request.method === "OPTIONS") response.writeHead(204).end();
  else if (url === "/auth/v1/.well-known/jwks.json")
    json(response, 200, {
      keys: [
        {
          ...publicKey.export({ format: "jwk" }),
          kid: KEY_ID,
          alg: "ES256",
          use: "sig",
        },
      ],
    });
  else if (url.startsWith("/auth/v1/token")) void signIn(request, response);
  else if (url.startsWith("/auth/v1/logout")) response.writeHead(204).end();
  else response.writeHead(404).end();
}).listen(8004, "127.0.0.1");
