import { gooseFloat, gooseFloatDigits } from "./float.js";
import { createMemoryAccess, detectMemory64 } from "./memory.js";
import { createMathImports } from "./math.js";
import { createStdImports } from "./std.js";
import { GooseExitError, GooseAbortError, createGooseImports } from "./runtime.js";
import { MAX_PATH_BYTES, MemoryFS, LocalStorageFS, OPFSAdapter } from "./vfs.js";
import { createOsImports } from "./os.js";
import { MAX_SOUNDS, MAX_VOICES, GooseAudioMixer, createAudioImports } from "./audio.js";
import { createGfxImports } from "./gfx.js";
import { createUiImports } from "./ui.js";
import { createPhysicsImports } from "./physics.js";
import { GooseThreadCoordinator, createThreadImports, ensureOwnedBytes, normalizeWorkerTrap, transferListFor } from "./threads.js";

export function supportsJspi() {
  return typeof WebAssembly !== "undefined"
    && typeof WebAssembly.Suspending === "function"
    && typeof WebAssembly.promising === "function";
}

export {
  MemoryFS, LocalStorageFS, OPFSAdapter, MAX_PATH_BYTES,
  GooseExitError, GooseAbortError, GooseAudioMixer, MAX_SOUNDS, MAX_VOICES,
  gooseFloat, gooseFloatDigits, detectMemory64,
};
export { createGooseWorker } from "./worker.js";

function outputStream(capture, callback) {
  const chunks = [];
  let decoder = new TextDecoder("utf-8", { ignoreBOM: true });

  function bytes() {
    const result = new Uint8Array(chunks.reduce((size, chunk) => size + chunk.length, 0));
    let offset = 0;
    for (const chunk of chunks) {
      result.set(chunk, offset);
      offset += chunk.length;
    }
    return result;
  }

  return {
    write(chunk) {
      if (capture) chunks.push(new Uint8Array(chunk));
      if (callback) callback(new Uint8Array(chunk), decoder.decode(chunk, { stream: true }));
    },
    bytes,
    text: () => new TextDecoder("utf-8", { ignoreBOM: true }).decode(bytes()),
    reset() {
      chunks.length = 0;
      decoder = new TextDecoder("utf-8", { ignoreBOM: true });
    },
  };
}

export function createGooseHost(options = {}) {
  const fs = options.fs ?? new MemoryFS({ files: options.files, dirs: options.dirs, cwd: options.cwd });
  const stdout = outputStream(options.captureOutput !== false, options.onStdout);
  const stderr = outputStream(options.captureOutput !== false, options.onStderr);
  const state = { memory: null, memory64: Boolean(options.memory64), reserve: null };
  const mem = createMemoryAccess(state);
  const io = { writeStdout: stdout.write, writeStderr: stderr.write };
  const goose = createGooseImports(mem, io, { contained: options.contained });
  const osHost = createOsImports(mem, {
    ...io,
    fs,
    args: options.args ?? ["goose.wasm"],
    env: options.env,
    resourceDir: options.resourceDir === undefined ? "/" : options.resourceDir,
    stdin: options.stdin,
    sleepMs: options.sleepMs,
    maxMainThreadSleepMs: options.maxMainThreadSleepMs,
  });
  const asyncFrame = Boolean(options.asyncFrame);
  if (asyncFrame && !supportsJspi()) {
    throw new Error("asyncFrame requires WebAssembly JSPI (WebAssembly.Suspending and WebAssembly.promising)");
  }
  const audioHost = createAudioImports(mem, { audioContext: options.audioContext });
  const gfxHost = createGfxImports(mem, {
    canvas: options.canvas,
    fs,
    asyncFrame,
    maxFrames: options.maxFrames,
    onFrame: options.onFrame,
    onTitle: options.onTitle,
  });
  const uiHost = createUiImports(mem, { gfx: gfxHost.gfx });
  const physicsHost = createPhysicsImports(mem, { enabled: options.physicsEnabled });
  const gfxImports = asyncFrame
    ? { ...gfxHost.imports, gs_gfx_frame: new WebAssembly.Suspending(gfxHost.imports.gs_gfx_frame) }
    : gfxHost.imports;
  const { goose: extraGoose, env: extraEnv, ...extraNamespaces } = options.imports ?? {};
  const env = {
    ...createMathImports(mem),
    ...createStdImports(mem),
    ...osHost.imports,
    ...audioHost.imports,
    ...gfxImports,
    ...uiHost.imports,
    ...physicsHost.imports,
    ...extraEnv,
  };

  return {
    imports: { ...extraNamespaces, goose: { ...goose, ...extraGoose }, env },
    fs,
    audio: audioHost.mixer,
    gfx: gfxHost.gfx,
    ui: uiHost.ui,
    physics: physicsHost.physics,
    state,
    bind(instance, bindOptions = {}) {
      state.memory = instance.exports.memory ?? null;
      state.reserve = instance.exports["goose.reserve"] ?? null;
      if (bindOptions.memory64 !== undefined) state.memory64 = Boolean(bindOptions.memory64);
    },
    stop() {
      gfxHost.gfx.stop();
    },
    stdoutBytes: stdout.bytes,
    stdoutText: stdout.text,
    stderrBytes: stderr.bytes,
    stderrText: stderr.text,
    writeStdout: stdout.write,
    writeStderr: stderr.write,
    resetOutput() {
      stdout.reset();
      stderr.reset();
    },
    resetStdin(input) {
      osHost.resetStdin(input);
    },
    async dispose() {
      try {
        gfxHost.gfx.close();
      } finally {
        try {
          uiHost.ui.dispose();
        } finally {
          try {
            physicsHost.physics.dispose();
          } finally {
            await audioHost.mixer.close();
          }
        }
      }
    },
  };
}

export async function loadGoose(source, options = {}) {
  source = await source;
  if (typeof source === "string" || source instanceof URL) {
    source = await globalThis.fetch(source);
  }

  let memory64 = options.memory64;
  let streaming = false;
  if (typeof Response !== "undefined" && source instanceof Response) {
    if (!source.ok) throw new Error(`Could not load Wasm (HTTP ${source.status})`);
    streaming = options.streaming !== false && typeof memory64 === "boolean"
      && typeof WebAssembly.instantiateStreaming === "function"
      && source.headers.get("Content-Type") === "application/wasm";
    if (!streaming) source = await source.arrayBuffer();
  }
  if (!streaming && !(source instanceof WebAssembly.Module)) {
    if (ArrayBuffer.isView(source)) {
      source = new Uint8Array(source.buffer, source.byteOffset, source.byteLength);
    } else if (!(source instanceof ArrayBuffer)) {
      throw new TypeError("Expected a WebAssembly.Module, Wasm bytes, a Response, or a URL");
    }
    memory64 ??= detectMemory64(source instanceof Uint8Array ? source : new Uint8Array(source));
  }
  memory64 ??= false;

  let module;
  let instance;
  let threadCoordinator = null;
  let hasThreads = false;
  let host = null;
  try {
    if (streaming) {
      module = await WebAssembly.compileStreaming(source);
    } else if (source instanceof WebAssembly.Module) {
      module = source;
    } else {
      module = await WebAssembly.compile(source);
    }
    hasThreads = WebAssembly.Module.exports(module).some((e) => e.name === "goose.worker");
    let extraImports = options.imports ?? {};
    if (hasThreads) {
      if (!supportsJspi()) {
        throw new Error("threaded Goose Wasm modules require WebAssembly JSPI (WebAssembly.Suspending and WebAssembly.promising)");
      }
      const useBrowserWorkers = options.workers !== false && typeof Worker === "function";
      const workerHostOptions = {
        args: options.args,
        env: options.env,
        files: options.files,
        dirs: options.dirs,
        cwd: options.cwd,
        resourceDir: options.resourceDir,
      };
      threadCoordinator = new GooseThreadCoordinator({
        threads: options.threads,
        sharedQueue: options.sharedQueue,
        sharedQueueSlots: options.sharedQueueSlots,
        sharedQueueSlotBytes: options.sharedQueueSlotBytes,
        onStdout: (chunk) => host?.writeStdout?.(chunk),
        onStderr: (chunk) => host?.writeStderr?.(chunk),
        createWorker: useBrowserWorkers ? (onMessage, onError) => {
          const worker = new Worker(new URL("./thread_worker.js", import.meta.url), { type: "module" });
          let sentInit = false;
          worker.addEventListener("message", ({ data }) => onMessage(data));
          worker.addEventListener("error", (ev) => onError(ev.error ?? new Error(ev.message || "worker failed")));
          return {
            currentRunId: null,
            currentContained: false,
            run(runId, workerId, payload, contained, arrays) {
              const owned = ensureOwnedBytes(payload);
              const xfer = transferListFor(owned, arrays);
              const msg = {
                type: "run_worker",
                runId,
                module: sentInit ? null : module,
                sabBuffer: sentInit ? null : threadCoordinator.sabBuffer,
                memory64,
                workerId,
                packet: owned,
                arrays,
                contained,
                hardwareThreads: threadCoordinator.hardwareThreads,
                hostOptions: workerHostOptions,
              };
              if (xfer.length > 0) worker.postMessage(msg, xfer);
              else worker.postMessage(msg);
              sentInit = true;
            },
            reply(msg, transfers) {
              if (transfers && transfers.length > 0) worker.postMessage(msg, transfers);
              else worker.postMessage(msg);
            },
            terminate() {
              worker.terminate();
            },
          };
        } : null,
        runLocalWorker: async (runId, workerId, payload, contained, arrays) => {
          let wInst = null;
          const wThreadImports = createThreadImports(threadCoordinator, {
            getMemory: () => wInst.exports.memory,
            getPacketAlloc: () => wInst.exports["goose.packet_alloc"],
            selfRunId: runId,
            arrays,
            onFatal: (fatal) => {
              if (fatal.kind === "exit") throw new GooseExitError(fatal.code);
              throw new GooseAbortError(fatal.message, 0);
            },
          });
          const wHost = createGooseHost({
            ...workerHostOptions,
            memory64,
            contained,
            captureOutput: false,
            onStdout: (chunk) => host?.writeStdout?.(chunk),
            onStderr: (chunk) => host?.writeStderr?.(chunk),
            imports: {
              goose: wThreadImports,
              env: {
                gs_os_sleep_ms: new WebAssembly.Suspending(async (ms) => {
                  const delay = Number(BigInt.asIntN(64, BigInt(ms)));
                  if (delay > 0) await new Promise((r) => setTimeout(r, delay));
                }),
              },
            },
          });
          try {
            wInst = await WebAssembly.instantiate(module, wHost.imports);
            wHost.bind(wInst, { memory64 });
            let ptrVal = memory64 ? 0n : 0;
            if (payload.length > 0) {
              ptrVal = wInst.exports["goose.packet_alloc"](payload.length);
              const dst = typeof ptrVal === "bigint" ? Number(BigInt.asUintN(64, ptrVal)) : (ptrVal >>> 0);
              new Uint8Array(wInst.exports.memory.buffer, dst, payload.length).set(payload);
            }
            const invoke = WebAssembly.promising(wInst.exports["goose.worker"]);
            await invoke(workerId, ptrVal, payload.length);
            return { ok: true };
          } catch (err) {
            if (err instanceof GooseExitError) return { ok: true, exitCode: err.code };
            if (err instanceof GooseAbortError) return { ok: false, error: `${err.reason} (line ${err.line})` };
            const msg = normalizeWorkerTrap(err);
            if (!contained) host?.writeStderr?.(new TextEncoder().encode(`${msg}\n`));
            return { ok: false, error: msg };
          } finally {
            await wHost.dispose();
          }
        },
      });
      const mainThreadImports = createThreadImports(threadCoordinator, {
        getMemory: () => instance.exports.memory,
        getPacketAlloc: () => instance.exports["goose.packet_alloc"],
        onFatal: (fatal) => {
          if (fatal.kind === "exit") throw new GooseExitError(fatal.code);
          throw new GooseAbortError(fatal.message, 0);
        },
      });
      extraImports = {
        ...extraImports,
        goose: { ...mainThreadImports, ...(extraImports.goose ?? {}) },
        env: {
          gs_os_sleep_ms: new WebAssembly.Suspending(async (ms) => {
            const delay = Number(BigInt.asIntN(64, BigInt(ms)));
            if (delay > 0) await new Promise((r) => setTimeout(r, delay));
          }),
          ...(extraImports.env ?? {}),
        },
      };
    }
    host = createGooseHost({ ...options, memory64, imports: extraImports });
    instance = await WebAssembly.instantiate(module, host.imports);
    host.bind(instance, { memory64 });
  } catch (error) {
    threadCoordinator?.dispose();
    if (host) await host.dispose();
    throw error;
  }

  function finishRun(start, outcome) {
    const durationMs = performance.now() - start;
    const stdoutBytes = host.stdoutBytes();
    const stderrBytes = host.stderrBytes();
    const decoder = new TextDecoder("utf-8", { ignoreBOM: true });
    return {
      ...outcome,
      stdout: decoder.decode(stdoutBytes),
      stderr: decoder.decode(stderrBytes),
      stdoutBytes,
      stderrBytes,
      durationMs,
    };
  }

  function handleRunError(error, outcome) {
    if (options.throwOnError) throw error;
    if (error instanceof GooseExitError) {
      outcome.exitCode = error.code;
    } else if (error instanceof GooseAbortError) {
      outcome.exitCode = 1;
      outcome.aborted = true;
      outcome.abortReason = error.reason;
      outcome.abortLine = error.line;
    } else {
      throw error;
    }
  }

  function run(entry = "_start", ...args) {
    const callable = instance.exports[entry];
    if (typeof callable !== "function") throw new TypeError(`Wasm export "${entry}" is not a function`);
    const start = performance.now();
    const outcome = { exitCode: 0, aborted: false, abortReason: null, abortLine: null, returnValue: undefined };
    try {
      outcome.returnValue = callable(...args);
    } catch (error) {
      handleRunError(error, outcome);
    }
    return finishRun(start, outcome);
  }

  async function runAsync(entry = "_start", ...args) {
    const callable = instance.exports[entry];
    if (typeof callable !== "function") throw new TypeError(`Wasm export "${entry}" is not a function`);
    const useJspi = Boolean(options.asyncFrame) || hasThreads;
    if (useJspi && !supportsJspi()) {
      throw new Error("runAsync requires WebAssembly JSPI");
    }
    const invoke = useJspi ? WebAssembly.promising(callable) : callable;
    const start = performance.now();
    const outcome = { exitCode: 0, aborted: false, abortReason: null, abortLine: null, returnValue: undefined };
    try {
      outcome.returnValue = await invoke(...args);
      if (threadCoordinator) {
        const fatal = await threadCoordinator.joinAll();
        if (fatal) {
          if (fatal.kind === "exit") throw new GooseExitError(fatal.code);
          if (fatal.kind === "abort") throw new GooseAbortError(fatal.message, 0);
        }
      }
    } catch (error) {
      if (threadCoordinator) {
        threadCoordinator.shutdownFatal(
          error instanceof GooseExitError
            ? { kind: "exit", code: error.code }
            : { kind: "abort", message: error instanceof Error ? error.message : String(error) },
        );
        await threadCoordinator.joinAll();
      }
      handleRunError(error, outcome);
    }
    return finishRun(start, outcome);
  }

  async function dispose() {
    threadCoordinator?.dispose();
    await host.dispose();
  }

  return { module, instance, exports: instance.exports, host, memory64, hasThreads, run, runAsync, dispose };
}

export async function runGoose(source, options = {}) {
  const loaded = await loadGoose(source, options);
  try {
    const result = loaded.hasThreads || options.asyncFrame
      ? await loaded.runAsync(options.entry ?? "_start", ...(options.entryArgs ?? []))
      : loaded.run(options.entry ?? "_start", ...(options.entryArgs ?? []));
    return { ...result, fs: loaded.host.fs };
  } finally {
    if (options.keepAlive !== true) await loaded.dispose();
  }
}
