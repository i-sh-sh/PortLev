/**
 * PortLev Stage E — Master System / Integration E2E Test Runner
 * Runs all 10 Playwright test files (TC01–TC10) against the live PortLev stack.
 *
 * When executed inside Docker Compose (E2E_FRONTEND_HOST / E2E_BACKEND_HOST set),
 * opens lightweight local TCP bridges on 127.0.0.1:5173 and 127.0.0.1:8000 so
 * Chromium accesses the app via http://localhost:5173 (matching CORS, Vite host,
 * VITE_API_URL, and Firebase Auth's authorized localhost origin).
 */
import net from 'node:net';
import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';

const FRONTEND_HOST = process.env.E2E_FRONTEND_HOST || '';
const FRONTEND_PORT = Number(process.env.E2E_FRONTEND_PORT || 5173);
const BACKEND_HOST = process.env.E2E_BACKEND_HOST || '';
const BACKEND_PORT = Number(process.env.E2E_BACKEND_PORT || 8000);

function startTcpBridge(listenPort, targetHost, targetPort) {
  return new Promise((resolve, reject) => {
    const server = net.createServer((client) => {
      const upstream = net.connect({ host: targetHost, port: targetPort });
      client.pipe(upstream);
      upstream.pipe(client);
      const closeBoth = () => {
        client.destroy();
        upstream.destroy();
      };
      client.on('error', closeBoth);
      upstream.on('error', closeBoth);
    });
    server.on('error', reject);
    server.listen(listenPort, '127.0.0.1', () => resolve(server));
  });
}

async function waitForHttp(url, label, timeoutMs = 45_000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const res = await fetch(url);
      if (res.ok) {
        console.log(`[e2e-runner] ${label} is ready (${url})`);
        return;
      }
    } catch {
      // Service still starting up.
    }
    await new Promise((r) => setTimeout(r, 1000));
  }
  throw new Error(`${label} did not become ready at ${url} within ${timeoutMs}ms`);
}

async function main() {
  const bridges = [];
  try {
    if (FRONTEND_HOST) {
      bridges.push(await startTcpBridge(FRONTEND_PORT, FRONTEND_HOST, FRONTEND_PORT));
      console.log(`[e2e-runner] TCP bridge 127.0.0.1:${FRONTEND_PORT} -> ${FRONTEND_HOST}:${FRONTEND_PORT}`);
    }
    if (BACKEND_HOST) {
      bridges.push(await startTcpBridge(BACKEND_PORT, BACKEND_HOST, BACKEND_PORT));
      console.log(`[e2e-runner] TCP bridge 127.0.0.1:${BACKEND_PORT} -> ${BACKEND_HOST}:${BACKEND_PORT}`);
    }

    await waitForHttp(`http://127.0.0.1:${BACKEND_PORT}/api/health`, 'Backend API');
    await waitForHttp(`http://127.0.0.1:${FRONTEND_PORT}/`, 'Frontend App');

    fs.mkdirSync(path.resolve('test-results'), { recursive: true });

    const extraArgs = process.argv.slice(2);
    console.log('[e2e-runner] Starting PortLev Playwright System/Integration E2E Suite (10 test files)...');
    const startedAt = new Date().toISOString();

    const exitCode = await new Promise((resolve) => {
      const child = spawn(
        'npx',
        ['playwright', 'test', ...extraArgs],
        {
          stdio: 'inherit',
          shell: process.platform === 'win32',
          env: { ...process.env, E2E_BASE_URL: `http://localhost:${FRONTEND_PORT}` },
        },
      );
      child.on('exit', (code) => resolve(code ?? 1));
    });

    const finishedAt = new Date().toISOString();
    const jsonPath = path.resolve('test-results/e2e-results.json');
    if (fs.existsSync(jsonPath)) {
      const report = JSON.parse(fs.readFileSync(jsonPath, 'utf-8'));
      const stats = report.stats || {};
      console.log('\n============================================================');
      console.log('PortLev Stage E — E2E Execution Summary');
      console.log(`Started:  ${startedAt}`);
      console.log(`Finished: ${finishedAt}`);
      console.log(`Passed:   ${stats.expected ?? 0}`);
      console.log(`Failed:   ${stats.unexpected ?? 0}`);
      console.log(`Skipped:  ${stats.skipped ?? 0}`);
      console.log(`Duration: ${Math.round((stats.duration ?? 0) / 1000)}s`);
      console.log('============================================================\n');
    }

    process.exitCode = exitCode;
  } finally {
    for (const s of bridges) {
      s.close();
    }
  }
}

main().catch((err) => {
  console.error('[e2e-runner] Fatal error:', err);
  process.exit(1);
});
