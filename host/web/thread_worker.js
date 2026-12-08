// Browser Web Worker entrypoint for multi-instance Goose threads.
// Receives a precompiled WebAssembly.Module and runs each spawned `thread_fn`
// in its own fresh WebAssembly.Instance + private linear memory.

import { createGooseHost, GooseExitError, GooseAbortError } from "./index.js";
import { createWorkerRpcClient, createThreadImports, normalizeWorkerTrap } from "./threads.js";

const listeners = new Set();
self.addEventListener("message", ({ data }) => {
  for (const fn of listeners) fn(data);
  if (data && data.type === "run_worker") {
    void runWorker(data);
  }
});

let cachedModule = null;
let rpcClient = null;

async function runWorker({ runId, module, memory64, workerId, packet, contained, hardwareThreads, hostOptions }) {
  if (module) cachedModule = module;
  if (!rpcClient) {
    rpcClient = createWorkerRpcClient(
      (msg, transfers) => self.postMessage(msg, transfers),
      (fn) => listeners.add(fn),
      hardwareThreads,
    );
  } else {
    rpcClient.hardwareThreads = hardwareThreads;
  }

  let instance = null;
  const threadImports = createThreadImports(rpcClient, {
    getMemory: () => instance.exports.memory,
    getPacketAlloc: () => instance.exports["goose.packet_alloc"],
    selfRunId: runId,
    onFatal: (fatal) => {
      if (fatal.kind === "exit") throw new GooseExitError(fatal.code);
      throw new Error(fatal.message);
    },
  });
  const host = createGooseHost({
    ...(hostOptions ?? {}),
    memory64,
    contained,
    captureOutput: false,
    onStdout: (chunk) => {
      const copy = new Uint8Array(chunk);
      self.postMessage({ type: "stdout", chunk: copy }, [copy.buffer]);
    },
    onStderr: (chunk) => {
      const copy = new Uint8Array(chunk);
      self.postMessage({ type: "stderr", chunk: copy }, [copy.buffer]);
    },
    imports: {
      goose: threadImports,
      env: {
        gs_os_sleep_ms: new WebAssembly.Suspending(async (ms) => {
          const delay = Number(BigInt.asIntN(64, BigInt(ms)));
          if (delay > 0) await new Promise((r) => setTimeout(r, delay));
        }),
      },
    },
  });

  try {
    instance = await WebAssembly.instantiate(cachedModule, host.imports);
    host.bind(instance, { memory64 });
    const bytes = packet instanceof Uint8Array ? packet : new Uint8Array(packet);
    let ptrVal = memory64 ? 0n : 0;
    if (bytes.length > 0) {
      const alloc = instance.exports["goose.packet_alloc"];
      ptrVal = alloc(bytes.length);
      const dst = typeof ptrVal === "bigint" ? Number(BigInt.asUintN(64, ptrVal)) : (ptrVal >>> 0);
      new Uint8Array(instance.exports.memory.buffer, dst, bytes.length).set(bytes);
    }
    const invoke = WebAssembly.promising(instance.exports["goose.worker"]);
    await invoke(workerId, ptrVal, bytes.length);
    self.postMessage({ type: "done", runId, contained, ok: true });
  } catch (err) {
    if (err instanceof GooseExitError) {
      self.postMessage({ type: "done", runId, contained, ok: true, exitCode: err.code });
    } else if (err instanceof GooseAbortError) {
      self.postMessage({ type: "done", runId, contained, ok: false, error: `${err.reason} (line ${err.line})` });
    } else {
      const msg = normalizeWorkerTrap(err);
      if (!contained) {
        const copy = new TextEncoder().encode(`${msg}\n`);
        self.postMessage({ type: "stderr", chunk: copy }, [copy.buffer]);
      }
      self.postMessage({ type: "done", runId, contained, ok: false, error: msg });
    }
  } finally {
    await host.dispose();
  }
}
