// Runtime-agnostic multi-instance JS thread & message-queue coordinator shared
// by Node (`scripts/run_wasm.mjs`) and browser (`host/web`).
//
// Each Goose worker runs in its own WebAssembly.Instance with its own private
// linear memory (no SharedArrayBuffer linear memory, no COOP/COEP headers).
// Blocking calls (`qget`, `thread_wait`, and remote worker RPCs) suspend only
// the calling Wasm stack via WebAssembly JSPI (`WebAssembly.Suspending` /
// `WebAssembly.promising`).

export function defaultHardwareThreads(requested) {
  if (Number.isInteger(requested) && requested >= 1) return requested;
  if (typeof navigator !== "undefined" && Number.isInteger(navigator.hardwareConcurrency) && navigator.hardwareConcurrency >= 1) {
    return navigator.hardwareConcurrency;
  }
  return 1;
}

export function normalizeWorkerTrap(error) {
  const msg = error instanceof Error ? error.message : String(error);
  if (/\(line \d+\)$/.test(msg)) return msg;
  if (msg.includes("divide by zero") || msg.includes("division by zero") || msg.includes("remainder by zero") || msg.includes("integer overflow")) {
    return "division by zero (line 0)";
  }
  return `${msg} (line 0)`;
}

export class GooseThreadCoordinator {
  constructor(options = {}) {
    this.hardwareThreads = defaultHardwareThreads(options.threads);
    this.onStdout = options.onStdout ?? (() => {});
    this.onStderr = options.onStderr ?? (() => {});
    this.createWorker = options.createWorker ?? null;
    this.runLocalWorker = options.runLocalWorker ?? null;
    this.maxPool = Math.max(this.hardwareThreads, 8);
    this.queues = new Map();
    this.workers = new Map();
    this.nextId = 1;
    this.fatal = null;
    this.idleWorkers = [];
    this.allWorkers = new Set();
    this.activeCount = 0;
    this.drainWaiters = [];
  }

  _queue(qkey) {
    let q = this.queues.get(qkey);
    if (!q) {
      q = { items: [], limit: null, waiters: [] };
      this.queues.set(qkey, q);
    }
    return q;
  }

  qlimit(qkey, limit) {
    const n = Number(limit);
    if (!(n > 0)) return false;
    this._queue(qkey).limit = n;
    return true;
  }

  qput(qkey, bytes) {
    const q = this._queue(qkey);
    const payload = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
    if (q.waiters.length > 0 && (q.limit === null || q.items.length < q.limit)) {
      const waiter = q.waiters.shift();
      if (waiter.timer !== null) clearTimeout(waiter.timer);
      waiter.resolve({ ok: true, data: payload });
      return true;
    }
    if (q.limit !== null && q.items.length >= q.limit) return false;
    q.items.push(payload);
    return true;
  }

  qpoll(qkey) {
    const q = this._queue(qkey);
    if (q.items.length === 0) return { ok: false, data: null };
    return { ok: true, data: q.items.shift() };
  }

  qget(qkey, hasTimeout, timeoutMs) {
    const q = this._queue(qkey);
    if (q.items.length > 0) {
      return Promise.resolve({ ok: true, data: q.items.shift() });
    }
    if (this.fatal) {
      return Promise.resolve({ ok: false, data: null, fatal: this.fatal });
    }
    if (hasTimeout) {
      const ms = Number(timeoutMs);
      if (ms <= 0) return Promise.resolve({ ok: false, data: null });
      return new Promise((resolve) => {
        const waiter = { resolve, timer: null };
        waiter.timer = setTimeout(() => {
          const idx = q.waiters.indexOf(waiter);
          if (idx >= 0) q.waiters.splice(idx, 1);
          resolve({ ok: false, data: null });
        }, ms);
        q.waiters.push(waiter);
      });
    }
    return new Promise((resolve) => {
      q.waiters.push({ resolve, timer: null });
    });
  }

  _wakeAllQueuesForFatal() {
    for (const q of this.queues.values()) {
      const waiters = q.waiters.splice(0, q.waiters.length);
      for (const w of waiters) {
        if (w.timer !== null) clearTimeout(w.timer);
        w.resolve({ ok: false, data: null, fatal: this.fatal });
      }
    }
  }

  shutdownFatal(fatal) {
    if (!this.fatal) {
      this.fatal = fatal;
    }
    this._wakeAllQueuesForFatal();
  }

  spawn(workerId, packet, contained) {
    const id = this.nextId++;
    const slot = { done: false, ok: false, error: null, errorTaken: false, waiters: [] };
    this.workers.set(id, slot);
    this.activeCount++;
    const payload = packet instanceof Uint8Array ? new Uint8Array(packet) : new Uint8Array(packet);

    if (this.createWorker) {
      this._dispatchToWorker(id, workerId, payload, Boolean(contained));
    } else if (this.runLocalWorker) {
      Promise.resolve()
        .then(() => this.runLocalWorker(id, workerId, payload, Boolean(contained)))
        .then((res) => this._finishWorker(id, Boolean(contained), res))
        .catch((err) => this._finishWorker(id, Boolean(contained), { ok: false, error: normalizeWorkerTrap(err) }));
    } else {
      this._finishWorker(id, Boolean(contained), { ok: false, error: "no worker backend configured (line 0)" });
    }
    return BigInt(id);
  }

  _dispatchToWorker(runId, workerId, payload, contained) {
    let handle = this.idleWorkers.pop();
    if (!handle) {
      handle = this.createWorker((msg) => this._handleWorkerMessage(handle, msg), (err) => {
        if (handle.currentRunId !== null) {
          const rid = handle.currentRunId;
          const cont = handle.currentContained;
          handle.currentRunId = null;
          this.allWorkers.delete(handle);
          this._finishWorker(rid, cont, { ok: false, error: normalizeWorkerTrap(err) });
        }
      });
      this.allWorkers.add(handle);
    }
    handle.currentRunId = runId;
    handle.currentContained = contained;
    handle.run(runId, workerId, payload, contained);
  }

  _handleWorkerMessage(handle, msg) {
    if (!msg || typeof msg !== "object") return;
    if (msg.type === "stdout") {
      this.onStdout(msg.chunk instanceof Uint8Array ? msg.chunk : new Uint8Array(msg.chunk));
      return;
    }
    if (msg.type === "stderr") {
      this.onStderr(msg.chunk instanceof Uint8Array ? msg.chunk : new Uint8Array(msg.chunk));
      return;
    }
    if (msg.type === "done") {
      handle.currentRunId = null;
      if (this.idleWorkers.length < this.maxPool) {
        this.idleWorkers.push(handle);
      } else {
        this.allWorkers.delete(handle);
        handle.terminate();
      }
      this._finishWorker(msg.runId, Boolean(msg.contained), msg);
      return;
    }
    if (msg.type === "rpc") {
      this._handleRpc(handle, msg);
    }
  }

  async _handleRpc(handle, msg) {
    const { reqId, op } = msg;
    try {
      if (op === "hardware_threads") {
        handle.reply({ type: "rpc_reply", reqId, value: this.hardwareThreads });
      } else if (op === "spawn") {
        const id = this.spawn(msg.workerId, msg.packet, msg.contained);
        handle.reply({ type: "rpc_reply", reqId, id: Number(id) });
      } else if (op === "wait") {
        const res = await this.wait(BigInt(msg.id), Boolean(msg.wantErr), msg.selfRunId ?? null);
        handle.reply({ type: "rpc_reply", reqId, status: res.status, errBytes: res.errBytes ?? null });
      } else if (op === "qput") {
        const ok = this.qput(msg.qkey, msg.data);
        handle.reply({ type: "rpc_reply", reqId, ok });
      } else if (op === "qget") {
        const res = await this.qget(msg.qkey, Boolean(msg.hasTimeout), msg.timeoutMs);
        handle.reply({ type: "rpc_reply", reqId, ok: res.ok, data: res.data ?? null, fatal: res.fatal ?? null });
      } else if (op === "qpoll") {
        const res = this.qpoll(msg.qkey);
        handle.reply({ type: "rpc_reply", reqId, ok: res.ok, data: res.data ?? null });
      } else if (op === "qlimit") {
        const ok = this.qlimit(msg.qkey, msg.limit);
        handle.reply({ type: "rpc_reply", reqId, ok });
      }
    } catch (err) {
      handle.reply({ type: "rpc_reply", reqId, rpcError: err instanceof Error ? err.message : String(err) });
    }
  }

  _finishWorker(runId, contained, outcome) {
    const slot = this.workers.get(runId);
    if (slot && !slot.done) {
      slot.done = true;
      if (outcome.exitCode !== undefined && outcome.exitCode !== null) {
        slot.ok = true;
        if (!this.fatal) this.fatal = { kind: "exit", code: outcome.exitCode };
        this._wakeAllQueuesForFatal();
      } else if (outcome.ok) {
        slot.ok = true;
      } else {
        slot.ok = false;
        slot.error = outcome.error ?? "worker aborted (line 0)";
        if (!contained) {
          if (!this.fatal) this.fatal = { kind: "abort", message: slot.error };
          this._wakeAllQueuesForFatal();
        }
      }
      const waiters = slot.waiters.splice(0, slot.waiters.length);
      for (const resolve of waiters) resolve();
    }
    this.activeCount = Math.max(0, this.activeCount - 1);
    if (this.activeCount === 0) {
      const waiters = this.drainWaiters.splice(0, this.drainWaiters.length);
      for (const resolve of waiters) resolve();
    }
  }

  async wait(idBig, wantErr, selfRunId = null) {
    const id = Number(idBig);
    if (!(id > 0) || (selfRunId !== null && selfRunId === id)) return { status: -1, errBytes: null };
    const slot = this.workers.get(id);
    if (!slot) return { status: -1, errBytes: null };
    if (!slot.done) {
      await new Promise((resolve) => slot.waiters.push(resolve));
    }
    if (slot.ok) return { status: 1, errBytes: null };
    if (wantErr && !slot.errorTaken && slot.error !== null) {
      slot.errorTaken = true;
      return { status: 0, errBytes: new TextEncoder().encode(slot.error) };
    }
    return { status: 0, errBytes: null };
  }

  async joinAll() {
    while (this.activeCount > 0) {
      await new Promise((resolve) => this.drainWaiters.push(resolve));
    }
    return this.fatal;
  }

  dispose() {
    for (const handle of this.allWorkers) {
      try { handle.terminate(); } catch {}
    }
    this.allWorkers.clear();
    this.idleWorkers.length = 0;
  }
}

export function createWorkerRpcClient(postMessage, addListener, hardwareThreads) {
  let nextReq = 1;
  const pending = new Map();
  addListener((msg) => {
    if (msg && msg.type === "rpc_reply") {
      const p = pending.get(msg.reqId);
      if (p) {
        pending.delete(msg.reqId);
        if (msg.rpcError) p.reject(new Error(msg.rpcError));
        else p.resolve(msg);
      }
    }
  });
  const call = (payload, transfers = []) => new Promise((resolve, reject) => {
    const reqId = nextReq++;
    pending.set(reqId, { resolve, reject });
    postMessage({ type: "rpc", reqId, ...payload }, transfers);
  });
  return {
    hardwareThreads,
    isRemote: true,
    spawn: async (workerId, packet, contained) => {
      const copy = new Uint8Array(packet);
      const reply = await call({ op: "spawn", workerId, packet: copy, contained }, [copy.buffer]);
      return BigInt(reply.id);
    },
    wait: async (id, wantErr, selfRunId = null) => {
      const reply = await call({ op: "wait", id: Number(id), wantErr, selfRunId });
      return { status: reply.status, errBytes: reply.errBytes ? new Uint8Array(reply.errBytes) : null };
    },
    qput: async (qkey, data) => {
      const copy = new Uint8Array(data);
      const reply = await call({ op: "qput", qkey, data: copy }, [copy.buffer]);
      return Boolean(reply.ok);
    },
    qget: async (qkey, hasTimeout, timeoutMs) => {
      const reply = await call({ op: "qget", qkey, hasTimeout, timeoutMs: Number(timeoutMs) });
      return { ok: Boolean(reply.ok), data: reply.data ? new Uint8Array(reply.data) : null, fatal: reply.fatal ?? null };
    },
    qpoll: async (qkey) => {
      const reply = await call({ op: "qpoll", qkey });
      return { ok: Boolean(reply.ok), data: reply.data ? new Uint8Array(reply.data) : null };
    },
    qlimit: async (qkey, limit) => {
      const reply = await call({ op: "qlimit", qkey, limit: Number(limit) });
      return Boolean(reply.ok);
    },
  };
}

export function createThreadImports(client, hooks) {
  const { getMemory, getPacketAlloc, onFatal, selfRunId = null } = hooks;
  const addrNum = (v) => (typeof v === "bigint" ? Number(BigInt.asUintN(64, v)) : (v >>> 0));
  const readBytes = (ptr, len) => {
    const n = Number(len);
    if (n <= 0) return new Uint8Array(0);
    const mem = getMemory();
    return new Uint8Array(mem.buffer, addrNum(ptr), n).slice();
  };
  const writeMeta = (metaPtr, bytes) => {
    const wide = typeof metaPtr === "bigint";
    const meta = addrNum(metaPtr);
    let dst = 0;
    if (bytes && bytes.length > 0) {
      const alloc = getPacketAlloc();
      if (typeof alloc !== "function") throw new Error("module does not export goose.packet_alloc");
      const allocated = alloc(bytes.length);
      dst = addrNum(allocated);
      new Uint8Array(getMemory().buffer, dst, bytes.length).set(bytes);
    }
    const view = new DataView(getMemory().buffer);
    if (wide) {
      view.setBigUint64(meta, BigInt(dst), true);
      view.setUint32(meta + 8, bytes ? bytes.length : 0, true);
    } else {
      view.setUint32(meta, dst >>> 0, true);
      view.setUint32(meta + 4, bytes ? bytes.length : 0, true);
    }
  };
  const suspend = (fn) => new WebAssembly.Suspending(fn);
  const maybeSuspend = (fn) => (client.isRemote ? suspend(fn) : fn);

  return {
    hardware_threads: () => BigInt(client.hardwareThreads),
    thread_spawn: maybeSuspend((workerId, ptr, len, contained) => {
      const packet = readBytes(ptr, len);
      return client.spawn(Number(workerId), packet, Number(contained) !== 0);
    }),
    thread_wait: suspend(async (id, wantErr, metaPtr) => {
      const res = await client.wait(id, Number(wantErr) !== 0, selfRunId);
      if (res.status === 0 && res.errBytes && res.errBytes.length > 0) {
        writeMeta(metaPtr, res.errBytes);
      }
      return res.status;
    }),
    qput: maybeSuspend((qkey, ptr, len) => {
      const bytes = readBytes(ptr, len);
      const res = client.qput(Number(qkey), bytes);
      return res instanceof Promise ? res.then((ok) => (ok ? 1 : 0)) : (res ? 1 : 0);
    }),
    qget: suspend(async (qkey, hasTimeout, timeoutMs, metaPtr) => {
      const res = await client.qget(Number(qkey), Number(hasTimeout) !== 0, timeoutMs);
      if (res.fatal && onFatal) onFatal(res.fatal);
      if (res.ok) {
        writeMeta(metaPtr, res.data);
        return 1;
      }
      return 0;
    }),
    qpoll: maybeSuspend((qkey, metaPtr) => {
      const finish = (res) => {
        if (res.ok) {
          writeMeta(metaPtr, res.data);
          return 1;
        }
        return 0;
      };
      const res = client.qpoll(Number(qkey));
      return res instanceof Promise ? res.then(finish) : finish(res);
    }),
    qlimit: maybeSuspend((qkey, limit) => {
      const res = client.qlimit(Number(qkey), limit);
      return res instanceof Promise ? res.then((ok) => (ok ? 1 : 0)) : (res ? 1 : 0);
    }),
  };
}
