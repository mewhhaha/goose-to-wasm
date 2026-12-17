// Runtime-agnostic multi-instance JS thread & message-queue coordinator shared
// by Node (`scripts/run_wasm.mjs`) and browser (`host/web`).
//
// Each Goose worker runs in its own WebAssembly.Instance with its own private
// linear memory (no Wasm shared linear memory, exact same `.wasm` binary).
//
// Queue transport selection (automatic, transparent to Wasm modules):
//   1. Fast path (Node `worker_threads` and COOP/COEP browsers where
//      `SharedArrayBuffer` + `Atomics.wait`/`Atomics.waitAsync` are available):
//      lock-protected slab pool in a single lazy-paged `SharedArrayBuffer`.
//      Workers run `qput`/`qget`/`qpoll`/`qlimit` synchronously via
//      `Atomics.wait`/`Atomics.notify` with direct Wasm-memory <-> SAB copies;
//      the main thread runs non-blocking fast paths synchronously and suspends
//      via `Atomics.waitAsync` + JSPI only when waiting on an empty queue.
//      If a queue ever exceeds SAB slot or key capacity, that queue spills
//      atomically in strict FIFO order to the coordinator RPC queue.
//   2. Fallback path (non-COOP/COEP browsers or `sharedQueue: false`):
//      asynchronous `postMessage` RPC with zero-copy `ArrayBuffer` transfers
//      in both directions (request and reply) and JSPI stack suspension.

const EMPTY_BYTES = new Uint8Array(0);
const TEXT_ENCODER = new TextEncoder();
const TEXT_DECODER = new TextDecoder();

// --- SharedArrayBuffer queue pool layout ---
const HDR_LOCK = 0;         // 0 = unlocked, 1 = locked uncontended, 2 = locked with waiters
const HDR_FATAL = 1;        // 0 = running, 1 = fatal exit/abort signaled
const HDR_QUEUE_COUNT = 2;  // active entries in queue table (0..MAX_QUEUES)
const HDR_FREE_HEAD = 3;    // head of recycled slot free-list (-1 = empty)
const HDR_FRESH_SLOT = 4;   // bump cursor for never-used slots (0..maxSlots)
const HDR_USED_SLOTS = 5;   // currently allocated slots across all queues
const HDR_MAX_SLOTS = 6;    // configured slot count
const HDR_SLOT_BYTES = 7;   // bytes per slot
const HDR_FATAL_KIND = 8;   // 0 = none, 1 = exit, 2 = abort
const HDR_FATAL_CODE = 9;   // exit code (kind=1) or abort UTF-8 byte length (kind=2)
const HDR_I32_COUNT = 16;   // 64 bytes

const FATAL_MSG_OFFSET = HDR_I32_COUNT * 4; // 64
const FATAL_MSG_CAP = 512;                  // bytes 64..575

const QTABLE_BYTE_OFFSET = FATAL_MSG_OFFSET + FATAL_MSG_CAP; // 576
const QTABLE_I32 = QTABLE_BYTE_OFFSET >> 2;                  // 144
const MAX_QUEUES = 64;
const Q_STRIDE = 8; // int32s per queue entry
const Q_KEY = 0;
const Q_HEAD = 1;
const Q_TAIL = 2;
const Q_COUNT = 3;
const Q_LIMIT = 4;     // 0 = unbounded, >0 = max items
const Q_WAIT_SEQ = 5;  // futex/waitAsync counter
const Q_FLAGS = 6;     // 0 = active, 1 = spilling (needs drain), 2 = spilled (drained)
const Q_WAITERS = 7;   // count of threads currently in wait/waitAsync

const QFLAG_ACTIVE = 0;
const QFLAG_SPILLING = 1;
const QFLAG_SPILLED = 2;

const SLOTS_META_OFFSET = QTABLE_BYTE_OFFSET + MAX_QUEUES * Q_STRIDE * 4; // 2624 (64-byte aligned)

export const DEFAULT_SAB_SLOT_BYTES = 2048;
export const DEFAULT_SAB_MAX_SLOTS = 16384; // 32 MiB lazy-paged virtual memory

const SAB_OK = 1;
const SAB_FALSE = 0;
const SAB_SPILL = -1;

const POP_OK = 1;
const POP_EMPTY = 0;
const POP_SPILL = -1;
const POP_FATAL = -2;

export function canUseSharedQueues() {
  if (typeof SharedArrayBuffer !== "function") return false;
  if (typeof Atomics !== "object" || typeof Atomics.wait !== "function" || typeof Atomics.waitAsync !== "function") {
    return false;
  }
  if (typeof crossOriginIsolated !== "undefined" && !crossOriginIsolated) return false;
  return true;
}

export function isTransferableBytes(bytes) {
  return (
    bytes instanceof Uint8Array &&
    bytes.byteLength > 0 &&
    bytes.byteOffset === 0 &&
    bytes.byteLength === bytes.buffer.byteLength &&
    (typeof SharedArrayBuffer === "undefined" || !(bytes.buffer instanceof SharedArrayBuffer))
  );
}

export function ensureOwnedBytes(bytes) {
  if (bytes instanceof Uint8Array) {
    if (
      bytes.byteOffset === 0 &&
      bytes.byteLength === bytes.buffer.byteLength &&
      (typeof SharedArrayBuffer === "undefined" || !(bytes.buffer instanceof SharedArrayBuffer))
    ) {
      return bytes;
    }
    // Use `new Uint8Array(bytes)` rather than `.slice()` so subclasses whose
    // `.slice()` returns a shared pooled view still produce an owned copy.
    return new Uint8Array(bytes);
  }
  return new Uint8Array(bytes);
}

export function transferListFor(bytes, arrays = null) {
  const transfers = isTransferableBytes(bytes) ? [bytes.buffer] : [];
  if (arrays) {
    for (const data of arrays) {
      if (isTransferableBytes(data)) transfers.push(data.buffer);
    }
  }
  return transfers;
}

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

export class SabQueuePool {
  static create(options = {}) {
    const hasExplicitSlots = Number.isInteger(options.maxSlots) && options.maxSlots >= 1;
    const requested = hasExplicitSlots ? options.maxSlots : DEFAULT_SAB_MAX_SLOTS;
    const slotBytes = Number.isInteger(options.slotBytes) && options.slotBytes >= 64 ? options.slotBytes : DEFAULT_SAB_SLOT_BYTES;
    const candidates = hasExplicitSlots ? [requested] : [requested, 2048, 256];
    for (const maxSlots of candidates) {
      const dataOffset = (SLOTS_META_OFFSET + maxSlots * 12 + 63) & ~63;
      const totalBytes = dataOffset + maxSlots * slotBytes;
      let buffer;
      try {
        buffer = new SharedArrayBuffer(totalBytes);
      } catch {
        continue;
      }
      const ctrl = new Int32Array(buffer, 0, QTABLE_I32 + MAX_QUEUES * Q_STRIDE);
      ctrl[HDR_LOCK] = 0;
      ctrl[HDR_FATAL] = 0;
      ctrl[HDR_QUEUE_COUNT] = 0;
      ctrl[HDR_FREE_HEAD] = -1;
      ctrl[HDR_FRESH_SLOT] = 0;
      ctrl[HDR_USED_SLOTS] = 0;
      ctrl[HDR_MAX_SLOTS] = maxSlots;
      ctrl[HDR_SLOT_BYTES] = slotBytes;
      ctrl[HDR_FATAL_KIND] = 0;
      ctrl[HDR_FATAL_CODE] = 0;
      return new SabQueuePool(buffer, false);
    }
    return null;
  }

  constructor(buffer, isWorker) {
    this.buffer = buffer;
    this.isWorker = Boolean(isWorker);
    this.ctrl = new Int32Array(buffer, 0, QTABLE_I32 + MAX_QUEUES * Q_STRIDE);
    this.fatalMsgBuf = new Uint8Array(buffer, FATAL_MSG_OFFSET, FATAL_MSG_CAP);
    this.maxSlots = Atomics.load(this.ctrl, HDR_MAX_SLOTS);
    this.slotBytes = Atomics.load(this.ctrl, HDR_SLOT_BYTES);
    this.slotMsgNext = new Int32Array(buffer, SLOTS_META_OFFSET, this.maxSlots);
    this.slotChunkNext = new Int32Array(buffer, SLOTS_META_OFFSET + this.maxSlots * 4, this.maxSlots);
    this.slotTotalLen = new Int32Array(buffer, SLOTS_META_OFFSET + this.maxSlots * 8, this.maxSlots);
    this.dataOffset = (SLOTS_META_OFFSET + this.maxSlots * 12 + 63) & ~63;
    this.data = new Uint8Array(buffer, this.dataOffset, this.maxSlots * this.slotBytes);
    this._qIndexCache = new Map();
  }

  _lock() {
    const ctrl = this.ctrl;
    if (Atomics.compareExchange(ctrl, HDR_LOCK, 0, 1) === 0) return;
    let sawContended = false;
    for (let i = 0; i < 64; i++) {
      const cur = Atomics.load(ctrl, HDR_LOCK);
      if (cur === 2) sawContended = true;
      if (cur === 0 && Atomics.compareExchange(ctrl, HDR_LOCK, 0, sawContended ? 2 : 1) === 0) return;
    }
    if (!this.isWorker) {
      // Main thread cannot call Atomics.wait; critical sections are O(1) non-blocking.
      while (true) {
        const cur = Atomics.load(ctrl, HDR_LOCK);
        if (cur === 2) sawContended = true;
        if (cur === 0 && Atomics.compareExchange(ctrl, HDR_LOCK, 0, sawContended ? 2 : 1) === 0) return;
      }
    }
    while (true) {
      const cur = Atomics.load(ctrl, HDR_LOCK);
      if (cur === 0 && Atomics.compareExchange(ctrl, HDR_LOCK, 0, 2) === 0) return;
      if (cur === 1 && Atomics.compareExchange(ctrl, HDR_LOCK, 1, 2) !== 1) continue;
      Atomics.wait(ctrl, HDR_LOCK, 2);
    }
  }

  _unlock() {
    if (Atomics.exchange(this.ctrl, HDR_LOCK, 0) === 2) {
      Atomics.notify(this.ctrl, HDR_LOCK, 1);
    }
  }

  // Must hold _lock().
  _findQueueLocked(qkey) {
    const cached = this._qIndexCache.get(qkey);
    if (cached !== undefined) return cached;
    const ctrl = this.ctrl;
    const count = ctrl[HDR_QUEUE_COUNT];
    for (let i = 0; i < count; i++) {
      if (ctrl[QTABLE_I32 + i * Q_STRIDE + Q_KEY] === qkey) {
        this._qIndexCache.set(qkey, i);
        return i;
      }
    }
    return -1;
  }

  // Must hold _lock().
  _findOrCreateQueueLocked(qkey) {
    const found = this._findQueueLocked(qkey);
    if (found >= 0) return found;
    const ctrl = this.ctrl;
    const count = ctrl[HDR_QUEUE_COUNT];
    if (count >= MAX_QUEUES) return -1;
    const base = QTABLE_I32 + count * Q_STRIDE;
    ctrl[base + Q_KEY] = qkey;
    ctrl[base + Q_HEAD] = -1;
    ctrl[base + Q_TAIL] = -1;
    ctrl[base + Q_COUNT] = 0;
    ctrl[base + Q_LIMIT] = 0;
    ctrl[base + Q_WAIT_SEQ] = 0;
    ctrl[base + Q_FLAGS] = QFLAG_ACTIVE;
    ctrl[base + Q_WAITERS] = 0;
    ctrl[HDR_QUEUE_COUNT] = count + 1;
    this._qIndexCache.set(qkey, count);
    return count;
  }

  // Must hold _lock() and have verified available slots >= needed.
  _allocSlotLocked() {
    const ctrl = this.ctrl;
    let slot = ctrl[HDR_FREE_HEAD];
    if (slot !== -1) {
      ctrl[HDR_FREE_HEAD] = this.slotMsgNext[slot];
    } else {
      slot = ctrl[HDR_FRESH_SLOT]++;
    }
    ctrl[HDR_USED_SLOTS]++;
    return slot;
  }

  // Must hold _lock().
  _freeChainLocked(headSlot) {
    const ctrl = this.ctrl;
    let s = headSlot;
    let freed = 0;
    let freeHead = ctrl[HDR_FREE_HEAD];
    while (s !== -1) {
      const nextChunk = this.slotChunkNext[s];
      this.slotMsgNext[s] = freeHead;
      this.slotChunkNext[s] = -1;
      freeHead = s;
      freed++;
      s = nextChunk;
    }
    ctrl[HDR_FREE_HEAD] = freeHead;
    ctrl[HDR_USED_SLOTS] -= freed;
  }

  freeChain(headSlot) {
    if (headSlot < 0) return;
    this._lock();
    this._freeChainLocked(headSlot);
    this._unlock();
  }

  // Copy a popped chain directly into `dst` (which must have byteLength >= totalLen).
  copyChainInto(headSlot, totalLen, dst) {
    if (totalLen <= 0 || headSlot < 0) return;
    const slotBytes = this.slotBytes;
    const data = this.data;
    const chunkNext = this.slotChunkNext;
    let s = headSlot;
    let off = 0;
    while (off < totalLen && s !== -1) {
      const take = Math.min(slotBytes, totalLen - off);
      const srcOff = s * slotBytes;
      dst.set(data.subarray(srcOff, srcOff + take), off);
      off += take;
      s = chunkNext[s];
    }
  }

  // Copy a popped chain into a fresh standalone Uint8Array and free the chain.
  readAndFreeChain(headSlot, totalLen) {
    if (totalLen <= 0) {
      if (headSlot >= 0) this.freeChain(headSlot);
      return EMPTY_BYTES;
    }
    const out = new Uint8Array(totalLen);
    try {
      this.copyChainInto(headSlot, totalLen, out);
    } finally {
      this.freeChain(headSlot);
    }
    return out;
  }

  readFatal() {
    this._lock();
    const kind = this.ctrl[HDR_FATAL_KIND];
    const code = this.ctrl[HDR_FATAL_CODE];
    let msg = null;
    if (kind === 2) {
      msg = TEXT_DECODER.decode(this.fatalMsgBuf.slice(0, Math.min(code, FATAL_MSG_CAP)));
    }
    this._unlock();
    if (kind === 1) return { kind: "exit", code };
    return { kind: "abort", message: msg || "worker aborted (line 0)" };
  }

  signalFatal(fatal) {
    const ctrl = this.ctrl;
    this._lock();
    if (ctrl[HDR_FATAL] === 0) {
      if (fatal && fatal.kind === "exit") {
        ctrl[HDR_FATAL_KIND] = 1;
        ctrl[HDR_FATAL_CODE] = fatal.code | 0;
      } else {
        const encoded = TEXT_ENCODER.encode(fatal?.message ?? "worker aborted (line 0)");
        const n = Math.min(encoded.length, FATAL_MSG_CAP);
        this.fatalMsgBuf.set(encoded.subarray(0, n), 0);
        ctrl[HDR_FATAL_KIND] = 2;
        ctrl[HDR_FATAL_CODE] = n;
      }
      Atomics.store(ctrl, HDR_FATAL, 1);
    }
    const count = ctrl[HDR_QUEUE_COUNT];
    for (let i = 0; i < count; i++) {
      const seqIdx = QTABLE_I32 + i * Q_STRIDE + Q_WAIT_SEQ;
      ctrl[seqIdx] = (ctrl[seqIdx] + 1) | 0;
    }
    this._unlock();
    for (let i = 0; i < count; i++) {
      Atomics.notify(ctrl, QTABLE_I32 + i * Q_STRIDE + Q_WAIT_SEQ);
    }
  }

  // Returns SAB_OK (1), SAB_FALSE (0), or SAB_SPILL (-1).
  qlimit(qkey, limit) {
    const n = Number(limit);
    if (!(n > 0)) return SAB_FALSE;
    const key = qkey | 0;
    const clamped = n >= 0x7fffffff ? 0x7fffffff : Math.trunc(n);
    const ctrl = this.ctrl;
    this._lock();
    const qi = this._findOrCreateQueueLocked(key);
    if (qi < 0) {
      this._unlock();
      return SAB_SPILL;
    }
    const base = QTABLE_I32 + qi * Q_STRIDE;
    if (ctrl[base + Q_FLAGS] !== QFLAG_ACTIVE) {
      this._unlock();
      return SAB_SPILL;
    }
    ctrl[base + Q_LIMIT] = clamped;
    this._unlock();
    return SAB_OK;
  }

  // `srcView` may be any Uint8Array (including a direct Wasm linear memory view).
  // Returns SAB_OK (1), SAB_FALSE (0, qlimit full), or SAB_SPILL (-1).
  qput(qkey, srcView) {
    const key = qkey | 0;
    const len = srcView.byteLength;
    const slotBytes = this.slotBytes;
    const chunks = len === 0 ? 1 : Math.ceil(len / slotBytes);
    const ctrl = this.ctrl;

    this._lock();
    const qi = this._findOrCreateQueueLocked(key);
    if (qi < 0) {
      this._unlock();
      return SAB_SPILL;
    }
    const base = QTABLE_I32 + qi * Q_STRIDE;
    if (ctrl[base + Q_FLAGS] !== QFLAG_ACTIVE) {
      this._unlock();
      return SAB_SPILL;
    }
    const lim = ctrl[base + Q_LIMIT];
    const qCount = ctrl[base + Q_COUNT];
    if (lim > 0 && qCount >= lim) {
      this._unlock();
      return SAB_FALSE;
    }
    if (chunks > this.maxSlots - ctrl[HDR_USED_SLOTS]) {
      ctrl[base + Q_FLAGS] = QFLAG_SPILLING;
      const seqIdx = base + Q_WAIT_SEQ;
      ctrl[seqIdx] = (ctrl[seqIdx] + 1) | 0;
      this._unlock();
      Atomics.notify(ctrl, seqIdx);
      return SAB_SPILL;
    }

    const first = this._allocSlotLocked();
    this.slotMsgNext[first] = -1;
    this.slotTotalLen[first] = len;
    if (len === 0) {
      this.slotChunkNext[first] = -1;
    } else if (chunks === 1) {
      this.slotChunkNext[first] = -1;
      this.data.set(srcView, first * slotBytes);
    } else {
      let prev = first;
      this.data.set(srcView.subarray(0, slotBytes), first * slotBytes);
      let off = slotBytes;
      while (off < len) {
        const s = this._allocSlotLocked();
        this.slotMsgNext[s] = -1;
        this.slotChunkNext[prev] = s;
        const take = Math.min(slotBytes, len - off);
        this.data.set(srcView.subarray(off, off + take), s * slotBytes);
        off += take;
        prev = s;
      }
      this.slotChunkNext[prev] = -1;
    }

    const tail = ctrl[base + Q_TAIL];
    if (tail === -1) {
      ctrl[base + Q_HEAD] = first;
      ctrl[base + Q_TAIL] = first;
    } else {
      this.slotMsgNext[tail] = first;
      ctrl[base + Q_TAIL] = first;
    }
    ctrl[base + Q_COUNT] = qCount + 1;
    const seqIdx = base + Q_WAIT_SEQ;
    ctrl[seqIdx] = (ctrl[seqIdx] + 1) | 0;
    const shouldNotify = ctrl[base + Q_WAITERS] > 0;
    this._unlock();
    if (shouldNotify) {
      Atomics.notify(ctrl, seqIdx, 1);
    }
    return SAB_OK;
  }

  // Non-blocking pop. Caller must call `freeChain(res.slot)` if `res.status === POP_OK && res.slot >= 0`.
  tryPopHandle(qkey, checkFatal = false) {
    const key = qkey | 0;
    const ctrl = this.ctrl;
    this._lock();
    const qi = this._findQueueLocked(key);
    if (qi < 0) {
      const full = ctrl[HDR_QUEUE_COUNT] >= MAX_QUEUES;
      const isFatal = checkFatal && Atomics.load(ctrl, HDR_FATAL) !== 0;
      this._unlock();
      if (full) return { status: POP_SPILL };
      if (isFatal) return { status: POP_FATAL };
      return { status: POP_EMPTY };
    }
    const base = QTABLE_I32 + qi * Q_STRIDE;
    if (ctrl[base + Q_FLAGS] !== QFLAG_ACTIVE) {
      this._unlock();
      return { status: POP_SPILL };
    }
    const head = ctrl[base + Q_HEAD];
    if (head !== -1) {
      const nextMsg = this.slotMsgNext[head];
      ctrl[base + Q_HEAD] = nextMsg;
      if (nextMsg === -1) ctrl[base + Q_TAIL] = -1;
      ctrl[base + Q_COUNT]--;
      const len = this.slotTotalLen[head];
      if (len === 0) {
        this._freeChainLocked(head);
        this._unlock();
        return { status: POP_OK, slot: -1, len: 0 };
      }
      this._unlock();
      return { status: POP_OK, slot: head, len };
    }
    const isFatal = checkFatal && Atomics.load(ctrl, HDR_FATAL) !== 0;
    this._unlock();
    return { status: isFatal ? POP_FATAL : POP_EMPTY };
  }

  // Synchronous blocking pop for worker threads (uses `Atomics.wait`).
  // Caller must call `freeChain(res.slot)` when `res.status === POP_OK && res.slot >= 0`.
  qgetBlockingHandle(qkey, hasTimeout, timeoutMs) {
    const key = qkey | 0;
    const ms = hasTimeout ? Number(timeoutMs) : Infinity;
    const deadline = hasTimeout && ms > 0 ? performance.now() + ms : 0;
    const ctrl = this.ctrl;

    this._lock();
    const qi = this._findOrCreateQueueLocked(key);
    if (qi < 0) {
      this._unlock();
      return { status: POP_SPILL, remainingMs: ms };
    }
    const base = QTABLE_I32 + qi * Q_STRIDE;
    const seqIdx = base + Q_WAIT_SEQ;
    const waitersIdx = base + Q_WAITERS;

    while (true) {
      if (ctrl[base + Q_FLAGS] !== QFLAG_ACTIVE) {
        this._unlock();
        const remaining = hasTimeout ? Math.max(0, deadline - performance.now()) : 0;
        return { status: POP_SPILL, remainingMs: hasTimeout && ms <= 0 ? 0 : remaining };
      }
      const head = ctrl[base + Q_HEAD];
      if (head !== -1) {
        const nextMsg = this.slotMsgNext[head];
        ctrl[base + Q_HEAD] = nextMsg;
        if (nextMsg === -1) ctrl[base + Q_TAIL] = -1;
        ctrl[base + Q_COUNT]--;
        const len = this.slotTotalLen[head];
        if (len === 0) {
          this._freeChainLocked(head);
          this._unlock();
          return { status: POP_OK, slot: -1, len: 0 };
        }
        this._unlock();
        return { status: POP_OK, slot: head, len };
      }
      if (Atomics.load(ctrl, HDR_FATAL) !== 0) {
        this._unlock();
        return { status: POP_FATAL };
      }
      let waitTime = Infinity;
      if (hasTimeout) {
        if (ms <= 0) {
          this._unlock();
          return { status: POP_EMPTY };
        }
        waitTime = deadline - performance.now();
        if (waitTime <= 0) {
          this._unlock();
          return { status: POP_EMPTY };
        }
      }
      const seq = ctrl[seqIdx];
      ctrl[waitersIdx]++;
      this._unlock();
      const waitStatus = Number.isFinite(waitTime)
        ? Atomics.wait(ctrl, seqIdx, seq, waitTime)
        : Atomics.wait(ctrl, seqIdx, seq);
      this._lock();
      ctrl[waitersIdx]--;
      if (waitStatus === "timed-out" && ctrl[base + Q_HEAD] === -1 && ctrl[base + Q_FLAGS] === QFLAG_ACTIVE) {
        if (Atomics.load(ctrl, HDR_FATAL) !== 0) {
          this._unlock();
          return { status: POP_FATAL };
        }
        if (deadline - performance.now() <= 0) {
          this._unlock();
          return { status: POP_EMPTY };
        }
      }
    }
  }

  // Non-blocking / async pop for main thread (uses `Atomics.waitAsync` only when empty).
  // Fast path returns a plain result object synchronously; slow path returns a Promise.
  qgetMainHandle(qkey, hasTimeout, timeoutMs) {
    const fast = this.tryPopHandle(qkey, true);
    if (fast.status !== POP_EMPTY) return fast;
    const ms = hasTimeout ? Number(timeoutMs) : Infinity;
    if (hasTimeout && ms <= 0) return { status: POP_EMPTY };
    return this._qgetMainWaitAsync(qkey | 0, hasTimeout, ms);
  }

  async _qgetMainWaitAsync(key, hasTimeout, ms) {
    const deadline = hasTimeout ? performance.now() + ms : 0;
    const ctrl = this.ctrl;

    this._lock();
    const qi = this._findOrCreateQueueLocked(key);
    if (qi < 0) {
      this._unlock();
      return { status: POP_SPILL, remainingMs: ms };
    }
    const base = QTABLE_I32 + qi * Q_STRIDE;
    const seqIdx = base + Q_WAIT_SEQ;
    const waitersIdx = base + Q_WAITERS;

    while (true) {
      if (ctrl[base + Q_FLAGS] !== QFLAG_ACTIVE) {
        this._unlock();
        const remaining = hasTimeout ? Math.max(0, deadline - performance.now()) : 0;
        return { status: POP_SPILL, remainingMs: remaining };
      }
      const head = ctrl[base + Q_HEAD];
      if (head !== -1) {
        const nextMsg = this.slotMsgNext[head];
        ctrl[base + Q_HEAD] = nextMsg;
        if (nextMsg === -1) ctrl[base + Q_TAIL] = -1;
        ctrl[base + Q_COUNT]--;
        const len = this.slotTotalLen[head];
        if (len === 0) {
          this._freeChainLocked(head);
          this._unlock();
          return { status: POP_OK, slot: -1, len: 0 };
        }
        this._unlock();
        return { status: POP_OK, slot: head, len };
      }
      if (Atomics.load(ctrl, HDR_FATAL) !== 0) {
        this._unlock();
        return { status: POP_FATAL };
      }
      let waitTime = Infinity;
      if (hasTimeout) {
        waitTime = deadline - performance.now();
        if (waitTime <= 0) {
          this._unlock();
          return { status: POP_EMPTY };
        }
      }
      const seq = ctrl[seqIdx];
      ctrl[waitersIdx]++;
      this._unlock();
      let waitStatus;
      let keepAlive = null;
      try {
        const res = Number.isFinite(waitTime)
          ? Atomics.waitAsync(ctrl, seqIdx, seq, waitTime)
          : Atomics.waitAsync(ctrl, seqIdx, seq);
        if (res.async) {
          // Node's libuv event loop is not ref'd by Atomics.waitAsync alone, so
          // a timed main-thread qget with no active workers would otherwise exit
          // early before the wait resolves.
          if (Number.isFinite(waitTime)) {
            const holdMs = Math.min(Math.max(1, Math.ceil(waitTime) + 50), 2147483647);
            keepAlive = setTimeout(() => {}, holdMs);
          }
          waitStatus = await res.value;
        } else {
          waitStatus = res.value;
        }
      } catch (err) {
        if (keepAlive !== null) clearTimeout(keepAlive);
        this._lock();
        ctrl[waitersIdx]--;
        this._unlock();
        throw err;
      }
      if (keepAlive !== null) clearTimeout(keepAlive);
      this._lock();
      ctrl[waitersIdx]--;
      if (waitStatus === "timed-out" && ctrl[base + Q_HEAD] === -1 && ctrl[base + Q_FLAGS] === QFLAG_ACTIVE) {
        if (Atomics.load(ctrl, HDR_FATAL) !== 0) {
          this._unlock();
          return { status: POP_FATAL };
        }
        if (deadline - performance.now() <= 0) {
          this._unlock();
          return { status: POP_EMPTY };
        }
      }
    }
  }

  // Drain any queued SAB items + qlimit for a queue that transitioned to QFLAG_SPILLING.
  // Returns `{ limit, items }` if drained, or `null` if not spilling.
  drainSpilledQueue(qkey) {
    const key = qkey | 0;
    const ctrl = this.ctrl;
    this._lock();
    const qi = this._findQueueLocked(key);
    if (qi < 0) {
      this._unlock();
      return null;
    }
    const base = QTABLE_I32 + qi * Q_STRIDE;
    if (ctrl[base + Q_FLAGS] !== QFLAG_SPILLING) {
      this._unlock();
      return null;
    }
    const lim = ctrl[base + Q_LIMIT];
    const items = [];
    let head = ctrl[base + Q_HEAD];
    while (head !== -1) {
      const nextMsg = this.slotMsgNext[head];
      const len = this.slotTotalLen[head];
      if (len === 0) {
        items.push(EMPTY_BYTES);
      } else {
        const copy = new Uint8Array(len);
        this.copyChainInto(head, len, copy);
        items.push(copy);
      }
      this._freeChainLocked(head);
      head = nextMsg;
    }
    ctrl[base + Q_HEAD] = -1;
    ctrl[base + Q_TAIL] = -1;
    ctrl[base + Q_COUNT] = 0;
    ctrl[base + Q_FLAGS] = QFLAG_SPILLED;
    this._unlock();
    return { limit: lim > 0 ? lim : null, items };
  }
}

// Both the fallback and spilled queues keep the live suffix [head, length).
// Release payloads immediately and amortize copying over at least as many pops.
function dequeue(q) {
  const data = q.items[q.head];
  q.items[q.head++] = undefined;
  if (q.head === q.items.length) {
    q.items.length = 0;
    q.head = 0;
  } else if (q.head >= 1024 && q.head * 2 >= q.items.length) {
    q.items = q.items.slice(q.head);
    q.head = 0;
  }
  return { ok: true, data };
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

    const wantSab = options.sharedQueue ?? Boolean(this.createWorker);
    this.sab = wantSab && canUseSharedQueues()
      ? SabQueuePool.create({ maxSlots: options.sharedQueueSlots, slotBytes: options.sharedQueueSlotBytes })
      : null;
    this.sabBuffer = this.sab ? this.sab.buffer : null;
  }

  _queue(qkey) {
    const key = qkey | 0;
    let q = this.queues.get(key);
    if (!q) {
      q = { items: [], head: 0, limit: null, waiters: [] };
      this.queues.set(key, q);
    }
    return q;
  }

  _drainSpilledQueue(qkey) {
    if (!this.sab) return;
    const drained = this.sab.drainSpilledQueue(qkey);
    if (!drained) return;
    const q = this._queue(qkey);
    if (drained.limit !== null) q.limit = drained.limit;
    for (const item of drained.items) {
      if (q.waiters.length > 0 && (q.limit === null || q.items.length - q.head < q.limit)) {
        const waiter = q.waiters.shift();
        if (waiter.timer !== null) clearTimeout(waiter.timer);
        waiter.resolve({ ok: true, data: item });
      } else {
        q.items.push(item);
      }
    }
  }

  _jsQlimit(qkey, limit) {
    const n = Number(limit);
    if (!(n > 0)) return false;
    this._queue(qkey).limit = n;
    return true;
  }

  _jsQput(qkey, bytes) {
    const q = this._queue(qkey);
    const payload = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
    if (q.waiters.length > 0 && (q.limit === null || q.items.length - q.head < q.limit)) {
      const waiter = q.waiters.shift();
      if (waiter.timer !== null) clearTimeout(waiter.timer);
      waiter.resolve({ ok: true, data: payload });
      return true;
    }
    if (q.limit !== null && q.items.length - q.head >= q.limit) return false;
    q.items.push(payload);
    return true;
  }

  _jsQpoll(qkey) {
    const q = this._queue(qkey);
    if (q.head === q.items.length) return { ok: false, data: null };
    return dequeue(q);
  }

  _jsQgetSyncOrAsync(qkey, hasTimeout, timeoutMs) {
    const q = this._queue(qkey);
    if (q.head < q.items.length) {
      return dequeue(q);
    }
    if (this.fatal) {
      return { ok: false, data: null, fatal: this.fatal };
    }
    if (hasTimeout) {
      const ms = Number(timeoutMs);
      if (ms <= 0) return { ok: false, data: null };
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

  qlimit(qkey, limit) {
    if (this.sab) {
      const st = this.sab.qlimit(qkey, limit);
      if (st !== SAB_SPILL) return st === SAB_OK;
      this._drainSpilledQueue(qkey);
    }
    return this._jsQlimit(qkey, limit);
  }

  qput(qkey, bytes) {
    const view = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
    if (this.sab) {
      const st = this.sab.qput(qkey, view);
      if (st !== SAB_SPILL) return st === SAB_OK;
      this._drainSpilledQueue(qkey);
    }
    return this._jsQput(qkey, view);
  }

  qpoll(qkey) {
    if (this.sab) {
      const pop = this.sab.tryPopHandle(qkey, false);
      if (pop.status === POP_OK) {
        return { ok: true, data: this.sab.readAndFreeChain(pop.slot, pop.len) };
      }
      if (pop.status === POP_EMPTY) return { ok: false, data: null };
      this._drainSpilledQueue(qkey);
    }
    return this._jsQpoll(qkey);
  }

  qget(qkey, hasTimeout, timeoutMs) {
    if (this.sab) {
      const res = this.sab.qgetMainHandle(qkey, hasTimeout, timeoutMs);
      const finish = (pop) => {
        if (pop.status === POP_OK) {
          return { ok: true, data: this.sab.readAndFreeChain(pop.slot, pop.len) };
        }
        if (pop.status === POP_FATAL) {
          return { ok: false, data: null, fatal: this.fatal ?? this.sab.readFatal() };
        }
        if (pop.status === POP_SPILL) {
          this._drainSpilledQueue(qkey);
          const rem = pop.remainingMs !== undefined ? pop.remainingMs : timeoutMs;
          return this._jsQgetSyncOrAsync(qkey, hasTimeout, rem);
        }
        return { ok: false, data: null };
      };
      if (res instanceof Promise) return res.then(finish);
      return Promise.resolve(finish(res));
    }
    const out = this._jsQgetSyncOrAsync(qkey, hasTimeout, timeoutMs);
    return out instanceof Promise ? out : Promise.resolve(out);
  }

  _wakeAllQueuesForFatal() {
    if (this.sab) {
      this.sab.signalFatal(this.fatal);
    }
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

  spawn(workerId, packet, contained, arrays) {
    const id = this.nextId++;
    const slot = { done: false, ok: false, error: null, errorTaken: false, waiters: [] };
    this.workers.set(id, slot);
    this.activeCount++;
    const payload = ensureOwnedBytes(packet);

    if (this.createWorker) {
      this._dispatchToWorker(id, workerId, payload, Boolean(contained), arrays);
    } else if (this.runLocalWorker) {
      Promise.resolve()
        .then(() => this.runLocalWorker(id, workerId, payload, Boolean(contained), arrays))
        .then((res) => this._finishWorker(id, Boolean(contained), res))
        .catch((err) => this._finishWorker(id, Boolean(contained), { ok: false, error: normalizeWorkerTrap(err) }));
    } else {
      this._finishWorker(id, Boolean(contained), { ok: false, error: "no worker backend configured (line 0)" });
    }
    return BigInt(id);
  }

  _dispatchToWorker(runId, workerId, payload, contained, arrays) {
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
    handle.run(runId, workerId, payload, contained, arrays);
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
        const id = this.spawn(msg.workerId, msg.packet, msg.contained, msg.arrays);
        handle.reply({ type: "rpc_reply", reqId, id: Number(id) });
      } else if (op === "wait") {
        const res = await this.wait(BigInt(msg.id), Boolean(msg.wantErr), msg.selfRunId ?? null);
        const errBytes = res.errBytes ? ensureOwnedBytes(res.errBytes) : null;
        handle.reply(
          { type: "rpc_reply", reqId, status: res.status, errBytes },
          errBytes ? transferListFor(errBytes) : [],
        );
      } else if (op === "qput") {
        const ok = this.qput(msg.qkey, msg.data);
        handle.reply({ type: "rpc_reply", reqId, ok });
      } else if (op === "qget") {
        const res = await this.qget(msg.qkey, Boolean(msg.hasTimeout), msg.timeoutMs);
        const data = res.data ? ensureOwnedBytes(res.data) : null;
        handle.reply(
          { type: "rpc_reply", reqId, ok: res.ok, data, fatal: res.fatal ?? null },
          data ? transferListFor(data) : [],
        );
      } else if (op === "qpoll") {
        const res = this.qpoll(msg.qkey);
        const data = res.data ? ensureOwnedBytes(res.data) : null;
        handle.reply(
          { type: "rpc_reply", reqId, ok: res.ok, data },
          data ? transferListFor(data) : [],
        );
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
      return { status: 0, errBytes: TEXT_ENCODER.encode(slot.error) };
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
    if (this.sab) {
      this.sab.signalFatal(this.fatal ?? { kind: "exit", code: 0 });
    }
    for (const handle of this.allWorkers) {
      try { handle.terminate(); } catch {}
    }
    this.allWorkers.clear();
    this.idleWorkers.length = 0;
  }
}

export function createWorkerRpcClient(postMessage, addListener, hardwareThreads, options = {}) {
  let nextReq = 1;
  const pending = new Map();
  const sab = options.sabBuffer ? new SabQueuePool(options.sabBuffer, true) : null;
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
    if (transfers.length > 0) postMessage({ type: "rpc", reqId, ...payload }, transfers);
    else postMessage({ type: "rpc", reqId, ...payload });
  });
  const asBytes = (v) => (v instanceof Uint8Array ? v : v ? new Uint8Array(v) : null);
  return {
    hardwareThreads,
    isRemote: true,
    sab,
    spawn: async (workerId, packet, contained, arrays) => {
      const owned = ensureOwnedBytes(packet);
      const reply = await call({ op: "spawn", workerId, packet: owned, contained, arrays }, transferListFor(owned, arrays));
      return BigInt(reply.id);
    },
    wait: async (id, wantErr, selfRunId = null) => {
      const reply = await call({ op: "wait", id: Number(id), wantErr, selfRunId });
      return { status: reply.status, errBytes: asBytes(reply.errBytes) };
    },
    qput: async (qkey, data) => {
      const owned = ensureOwnedBytes(data);
      const reply = await call({ op: "qput", qkey, data: owned }, transferListFor(owned));
      return Boolean(reply.ok);
    },
    qget: async (qkey, hasTimeout, timeoutMs) => {
      const reply = await call({ op: "qget", qkey, hasTimeout, timeoutMs: Number(timeoutMs) });
      return { ok: Boolean(reply.ok), data: asBytes(reply.data), fatal: reply.fatal ?? null };
    },
    qpoll: async (qkey) => {
      const reply = await call({ op: "qpoll", qkey });
      return { ok: Boolean(reply.ok), data: asBytes(reply.data) };
    },
    qlimit: async (qkey, limit) => {
      const reply = await call({ op: "qlimit", qkey, limit: Number(limit) });
      return Boolean(reply.ok);
    },
  };
}

export function createThreadImports(client, hooks) {
  const { getMemory, getPacketAlloc, onFatal, selfRunId = null, arrays } = hooks;
  let nextArray = 0;
  const addrNum = (v) => (typeof v === "bigint" ? Number(BigInt.asUintN(64, v)) : (v >>> 0));
  const viewBytes = (ptr, len) => {
    const n = Number(len);
    if (n <= 0) return EMPTY_BYTES;
    return new Uint8Array(getMemory().buffer, addrNum(ptr), n);
  };
  const readBytes = (ptr, len) => {
    const n = Number(len);
    if (n <= 0) return EMPTY_BYTES;
    return new Uint8Array(getMemory().buffer, addrNum(ptr), n).slice();
  };
  const writeMetaHeader = (metaPtr, dst, len) => {
    const wide = typeof metaPtr === "bigint";
    const meta = addrNum(metaPtr);
    const view = new DataView(getMemory().buffer);
    if (wide) {
      view.setBigUint64(meta, BigInt(dst), true);
      view.setUint32(meta + 8, len >>> 0, true);
    } else {
      view.setUint32(meta, dst >>> 0, true);
      view.setUint32(meta + 4, len >>> 0, true);
    }
  };
  const writeMeta = (metaPtr, bytes) => {
    let dst = 0;
    const len = bytes ? bytes.length : 0;
    if (len > 0) {
      const alloc = getPacketAlloc();
      if (typeof alloc !== "function") throw new Error("module does not export goose.packet_alloc");
      dst = addrNum(alloc(len));
      new Uint8Array(getMemory().buffer, dst, len).set(bytes);
    }
    writeMetaHeader(metaPtr, dst, len);
  };
  const writeMetaFromSab = (sab, metaPtr, slot, len) => {
    try {
      let dst = 0;
      if (len > 0) {
        const alloc = getPacketAlloc();
        if (typeof alloc !== "function") throw new Error("module does not export goose.packet_alloc");
        dst = addrNum(alloc(len));
        sab.copyChainInto(slot, len, new Uint8Array(getMemory().buffer, dst, len));
      }
      writeMetaHeader(metaPtr, dst, len);
    } finally {
      if (slot >= 0) sab.freeChain(slot);
    }
  };

  const sab = client.sab ?? null;
  const suspend = (fn) => new WebAssembly.Suspending(fn);
  const maybeSuspend = (fn) => (client.isRemote ? suspend(fn) : fn);

  const finishQgetRes = (metaPtr, res) => {
    if (res.fatal && onFatal) onFatal(res.fatal);
    if (res.ok) {
      writeMeta(metaPtr, res.data);
      return 1;
    }
    return 0;
  };
  const finishQpollRes = (metaPtr, res) => {
    if (res.ok) {
      writeMeta(metaPtr, res.data);
      return 1;
    }
    return 0;
  };

  const qputImpl = sab
    ? (qkey, ptr, len) => {
      const key = Number(qkey);
      const view = viewBytes(ptr, len);
      const st = sab.qput(key, view);
      if (st !== SAB_SPILL) return st === SAB_OK ? 1 : 0;
      if (!client.isRemote) {
        client._drainSpilledQueue(key);
        return client._jsQput(key, view.length > 0 ? view.slice() : EMPTY_BYTES) ? 1 : 0;
      }
      return client.qput(key, view.length > 0 ? view.slice() : EMPTY_BYTES).then((ok) => (ok ? 1 : 0));
    }
    : (qkey, ptr, len) => {
      const bytes = readBytes(ptr, len);
      const res = client.qput(Number(qkey), bytes);
      return res instanceof Promise ? res.then((ok) => (ok ? 1 : 0)) : (res ? 1 : 0);
    };

  const qpollImpl = sab
    ? (qkey, metaPtr) => {
      const key = Number(qkey);
      const pop = sab.tryPopHandle(key, false);
      if (pop.status === POP_OK) {
        writeMetaFromSab(sab, metaPtr, pop.slot, pop.len);
        return 1;
      }
      if (pop.status === POP_EMPTY) return 0;
      if (!client.isRemote) {
        client._drainSpilledQueue(key);
        return finishQpollRes(metaPtr, client._jsQpoll(key));
      }
      return client.qpoll(key).then((res) => finishQpollRes(metaPtr, res));
    }
    : (qkey, metaPtr) => {
      const res = client.qpoll(Number(qkey));
      return res instanceof Promise ? res.then((r) => finishQpollRes(metaPtr, r)) : finishQpollRes(metaPtr, res);
    };

  const qlimitImpl = sab
    ? (qkey, limit) => {
      const key = Number(qkey);
      const st = sab.qlimit(key, limit);
      if (st !== SAB_SPILL) return st === SAB_OK ? 1 : 0;
      if (!client.isRemote) {
        client._drainSpilledQueue(key);
        return client._jsQlimit(key, limit) ? 1 : 0;
      }
      return client.qlimit(key, limit).then((ok) => (ok ? 1 : 0));
    }
    : (qkey, limit) => {
      const res = client.qlimit(Number(qkey), limit);
      return res instanceof Promise ? res.then((ok) => (ok ? 1 : 0)) : (res ? 1 : 0);
    };

  const qgetImpl = sab
    ? (qkey, hasTimeout, timeoutMs, metaPtr) => {
      const key = Number(qkey);
      const hasTo = Number(hasTimeout) !== 0;
      if (client.isRemote) {
        const pop = sab.qgetBlockingHandle(key, hasTo, timeoutMs);
        if (pop.status === POP_OK) {
          writeMetaFromSab(sab, metaPtr, pop.slot, pop.len);
          return 1;
        }
        if (pop.status === POP_FATAL) {
          if (onFatal) onFatal(sab.readFatal());
          return 0;
        }
        if (pop.status === POP_SPILL) {
          const rem = pop.remainingMs !== undefined ? pop.remainingMs : timeoutMs;
          return client.qget(key, hasTo, rem).then((res) => finishQgetRes(metaPtr, res));
        }
        return 0;
      }
      const handlePop = (pop) => {
        if (pop.status === POP_OK) {
          writeMetaFromSab(sab, metaPtr, pop.slot, pop.len);
          return 1;
        }
        if (pop.status === POP_FATAL) {
          if (onFatal) onFatal(client.fatal ?? sab.readFatal());
          return 0;
        }
        if (pop.status === POP_SPILL) {
          client._drainSpilledQueue(key);
          const rem = pop.remainingMs !== undefined ? pop.remainingMs : timeoutMs;
          const out = client._jsQgetSyncOrAsync(key, hasTo, rem);
          return out instanceof Promise ? out.then((r) => finishQgetRes(metaPtr, r)) : finishQgetRes(metaPtr, out);
        }
        return 0;
      };
      const res = sab.qgetMainHandle(key, hasTo, timeoutMs);
      return res instanceof Promise ? res.then(handlePop) : handlePop(res);
    }
    : (qkey, hasTimeout, timeoutMs, metaPtr) => {
      const key = Number(qkey);
      const hasTo = Number(hasTimeout) !== 0;
      if (!client.isRemote && typeof client._jsQgetSyncOrAsync === "function") {
        const out = client._jsQgetSyncOrAsync(key, hasTo, timeoutMs);
        return out instanceof Promise ? out.then((r) => finishQgetRes(metaPtr, r)) : finishQgetRes(metaPtr, out);
      }
      return client.qget(key, hasTo, timeoutMs).then((res) => finishQgetRes(metaPtr, res));
    };

  return {
    hardware_threads: () => BigInt(client.hardwareThreads),
    thread_spawn: maybeSuspend((workerId, ptr, len, contained) => {
      const packet = readBytes(ptr, len);
      return client.spawn(Number(workerId), packet, Number(contained) !== 0);
    }),
    thread_spawnv: maybeSuspend((workerId, ptr, len, contained, count) => {
      // Snapshot each parent range before the guest resumes. Transfer only
      // the private copies and the ordinary packet to the worker.
      if (count < 1 || count * 24 > len) throw new Error("invalid worker array descriptors");
      const prefix = count * 16;
      const descriptors = new DataView(getMemory().buffer, addrNum(ptr), prefix);
      const packet = readBytes(ptr + BigInt(prefix), len - prefix);
      const copies = [];
      let available = 0x7fffffff - packet.length;
      for (let i = 0; i < prefix; i += 16) {
        const base = descriptors.getBigUint64(i, true);
        const size = Number(descriptors.getBigUint64(i + 8, true));
        if (size > available) throw new Error("invalid worker array range");
        available -= size;
        copies.push(readBytes(base, size));
      }
      return client.spawn(Number(workerId), packet, Number(contained) !== 0, copies);
    }),
    thread_array: (dst, len) => {
      const data = arrays?.[nextArray];
      if (!data || len !== data.length) throw new Error("wrong worker array length");
      if (len) viewBytes(dst, len).set(data);
      arrays[nextArray++] = null;
    },
    thread_wait: suspend(async (id, wantErr, metaPtr) => {
      const res = await client.wait(id, Number(wantErr) !== 0, selfRunId);
      if (res.status === 0 && res.errBytes && res.errBytes.length > 0) {
        writeMeta(metaPtr, res.errBytes);
      }
      return res.status;
    }),
    qput: maybeSuspend(qputImpl),
    qget: suspend(qgetImpl),
    qpoll: maybeSuspend(qpollImpl),
    qlimit: maybeSuspend(qlimitImpl),
  };
}
