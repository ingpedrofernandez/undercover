// Stands in for OpenRouter's Decisions endpoint in the end-to-end tests. Every
// explanation gets a B with a score of 2.1, the same grounds and a different
// section. /asked says how many grades it has given.
import { createServer } from "node:http";

let asked = 0;

const reply = {
  model: "typesafe/jev-1.13",
  usage: { input_tokens: 100, output_tokens: 10, cost: 0.0002 },
  answers: {
    grade: {
      type: "score",
      score: 2.1,
      probabilities: { "0": 0.05, "1": 0.1, "2": 0.7, "3": 0.15 },
    },
    same_grounds: { type: "noul", noul: 0.9 },
    same_section: { type: "noul", noul: 0.2 },
  },
};

createServer((request, response) => {
  const json = (value: object) =>
    response
      .writeHead(200, { "content-type": "application/json" })
      .end(JSON.stringify(value));
  if (request.method === "POST" && request.url === "/api/alpha/decisions") {
    request.resume();
    request.on("end", () => {
      asked += 1;
      json(reply);
    });
  } else if (request.url === "/asked") json({ asked });
  else response.writeHead(404).end();
}).listen(8005, "127.0.0.1");
