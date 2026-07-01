// D4 HTTP load smoke (deploy lane). k6 is a Go binary — install separately (https://k6.io), runs against
// the DEPLOYED stack seeded with a large project. The locustfile is the primary harness; this is a quick
// k6 equivalent for CI/deploy pipelines.
//
//   TL_HOST=https://<deployed-host> TL_TOKEN=<bearer> TL_PROJECT=<uuid> \
//     k6 run --vus 100 --duration 3m loadtest/k6-smoke.js
//
// Thresholds fail the run if p95 latency or the error rate exceed budget.
import http from 'k6/http';
import { check, sleep } from 'k6';

const HOST = __ENV.TL_HOST || 'http://localhost:8000';
const TOKEN = __ENV.TL_TOKEN || '';
const PROJECT = __ENV.TL_PROJECT || '';
const params = { headers: { Authorization: `Bearer ${TOKEN}` } };

export const options = {
  thresholds: {
    http_req_failed: ['rate<0.01'],        // < 1% errors
    http_req_duration: ['p(95)<1500'],     // p95 < 1.5s on the read mix (tune against the deployed budget)
  },
};

export default function () {
  http.get(`${HOST}/projects`, Object.assign({ tags: { name: '/projects' } }, params));
  const r = http.get(`${HOST}/projects/${PROJECT}/cpm`,
                     Object.assign({ tags: { name: '/projects/[id]/cpm' } }, params));
  check(r, { 'cpm 200': (res) => res.status === 200 });
  http.get(`${HOST}/projects/${PROJECT}/metrics`,
           Object.assign({ tags: { name: '/projects/[id]/metrics' } }, params));
  sleep(1);
}
