//! Runtime-agnostic multi-instance thread & message-queue coordinator shared by
//! `goose-wasmtime`, `goose-wtime-aot`, and safe-Rust `goose-wtime`.
//!
//! Each spawned Goose worker runs in its own OS thread with its own Wasm `Store`
//! and private linear memory, sharing only typed byte queues and thread handles
//! through this coordinator.

use std::collections::{HashMap, VecDeque};
use std::sync::{Arc, Condvar, Mutex};
use std::thread::{self, JoinHandle};
use std::time::{Duration, Instant};

#[derive(Clone, Debug)]
pub enum WorkerOutcome {
    Ok,
    Abort(String),
    Exit(i32),
}

#[derive(Clone, Debug)]
pub enum WaitOutcome {
    Ok,
    ContainedAbort(Option<String>),
    InvalidHandle,
}

pub type WorkerRunner = Arc<dyn Fn(i64, i32, Vec<u8>, bool) -> WorkerOutcome + Send + Sync>;

struct QueueState {
    items: VecDeque<Vec<u8>>,
    limit: Option<usize>,
}

struct QueueSlot {
    state: Mutex<QueueState>,
    cv: Condvar,
}

impl QueueSlot {
    fn new() -> Self {
        Self {
            state: Mutex::new(QueueState {
                items: VecDeque::new(),
                limit: None,
            }),
            cv: Condvar::new(),
        }
    }
}

struct WorkerState {
    done: bool,
    ok: bool,
    error: Option<String>,
    error_taken: bool,
}

struct WorkerSlot {
    state: Mutex<WorkerState>,
    cv: Condvar,
}

struct WorkerTable {
    next_id: i64,
    slots: HashMap<i64, Arc<WorkerSlot>>,
    handles: Vec<JoinHandle<()>>,
}

pub struct ThreadRuntime {
    hw_threads: i64,
    queues: Mutex<HashMap<i32, Arc<QueueSlot>>>,
    workers: Mutex<WorkerTable>,
    fatal: Mutex<Option<WorkerOutcome>>,
    runner: Mutex<Option<WorkerRunner>>,
}

impl ThreadRuntime {
    pub fn new(requested_threads: Option<i64>) -> Arc<Self> {
        let env_threads = std::env::var("GOOSE_THREADS")
            .ok()
            .and_then(|s| s.trim().parse::<i64>().ok())
            .filter(|&n| n >= 1);
        let default_threads = thread::available_parallelism()
            .map(|n| n.get() as i64)
            .unwrap_or(1);
        let hw_threads = requested_threads
            .filter(|&n| n >= 1)
            .or(env_threads)
            .unwrap_or(default_threads)
            .max(1);
        Arc::new(Self {
            hw_threads,
            queues: Mutex::new(HashMap::new()),
            workers: Mutex::new(WorkerTable {
                next_id: 1,
                slots: HashMap::new(),
                handles: Vec::new(),
            }),
            fatal: Mutex::new(None),
            runner: Mutex::new(None),
        })
    }

    pub fn set_runner(&self, runner: WorkerRunner) {
        *self.runner.lock().unwrap() = Some(runner);
    }

    pub fn hardware_threads(&self) -> i64 {
        self.hw_threads
    }

    fn queue_slot(&self, qkey: i32) -> Arc<QueueSlot> {
        let mut map = self.queues.lock().unwrap();
        Arc::clone(map.entry(qkey).or_insert_with(|| Arc::new(QueueSlot::new())))
    }

    pub fn qlimit(&self, qkey: i32, limit: i64) -> bool {
        if limit <= 0 {
            return false;
        }
        let slot = self.queue_slot(qkey);
        let mut state = slot.state.lock().unwrap();
        state.limit = Some(limit as usize);
        true
    }

    pub fn qput(&self, qkey: i32, data: Vec<u8>) -> bool {
        let slot = self.queue_slot(qkey);
        let mut state = slot.state.lock().unwrap();
        if let Some(lim) = state.limit {
            if state.items.len() >= lim {
                return false;
            }
        }
        state.items.push_back(data);
        slot.cv.notify_one();
        true
    }

    pub fn qpoll(&self, qkey: i32) -> Option<Vec<u8>> {
        let slot = self.queue_slot(qkey);
        let mut state = slot.state.lock().unwrap();
        state.items.pop_front()
    }

    pub fn qget(&self, qkey: i32, timeout_ms: Option<i64>) -> Result<Option<Vec<u8>>, WorkerOutcome> {
        let slot = self.queue_slot(qkey);
        let mut state = slot.state.lock().unwrap();
        match timeout_ms {
            None => loop {
                if let Some(item) = state.items.pop_front() {
                    return Ok(Some(item));
                }
                if let Some(fatal) = self.fatal.lock().unwrap().clone() {
                    return Err(fatal);
                }
                state = slot.cv.wait(state).unwrap();
            },
            Some(ms) if ms <= 0 => Ok(state.items.pop_front()),
            Some(ms) => {
                let deadline = Instant::now() + Duration::from_millis(ms as u64);
                loop {
                    if let Some(item) = state.items.pop_front() {
                        return Ok(Some(item));
                    }
                    if let Some(fatal) = self.fatal.lock().unwrap().clone() {
                        return Err(fatal);
                    }
                    let now = Instant::now();
                    if now >= deadline {
                        return Ok(None);
                    }
                    let remaining = deadline - now;
                    let (guard, wait_res) = slot.cv.wait_timeout(state, remaining).unwrap();
                    state = guard;
                    if let Some(item) = state.items.pop_front() {
                        return Ok(Some(item));
                    }
                    if wait_res.timed_out() {
                        return Ok(None);
                    }
                }
            }
        }
    }

    fn wake_all_queues(&self) {
        let map = self.queues.lock().unwrap();
        for slot in map.values() {
            let _g = slot.state.lock().unwrap();
            slot.cv.notify_all();
        }
    }

    pub fn shutdown_fatal(&self, outcome: WorkerOutcome) {
        {
            let mut fatal = self.fatal.lock().unwrap();
            if fatal.is_none() {
                *fatal = Some(outcome);
            }
        }
        self.wake_all_queues();
    }

    pub fn spawn(self: &Arc<Self>, worker_id: i32, packet: Vec<u8>, contained: bool) -> Result<i64, String> {
        let runner = self
            .runner
            .lock()
            .unwrap()
            .clone()
            .ok_or_else(|| "thread worker runner is not configured".to_string())?;
        let slot = Arc::new(WorkerSlot {
            state: Mutex::new(WorkerState {
                done: false,
                ok: false,
                error: None,
                error_taken: false,
            }),
            cv: Condvar::new(),
        });
        let id = {
            let mut table = self.workers.lock().unwrap();
            let id = table.next_id;
            table.next_id += 1;
            table.slots.insert(id, Arc::clone(&slot));
            id
        };
        let rt = Arc::clone(self);
        let slot_bg = Arc::clone(&slot);
        let handle = thread::Builder::new()
            .name(format!("goose-worker-{id}"))
            .spawn(move || {
                let outcome = (runner)(id, worker_id, packet, contained);
                match outcome {
                    WorkerOutcome::Ok => {
                        let mut st = slot_bg.state.lock().unwrap();
                        st.done = true;
                        st.ok = true;
                        slot_bg.cv.notify_all();
                    }
                    WorkerOutcome::Abort(msg) => {
                        {
                            let mut st = slot_bg.state.lock().unwrap();
                            st.done = true;
                            st.ok = false;
                            st.error = Some(msg.clone());
                            slot_bg.cv.notify_all();
                        }
                        if !contained {
                            let mut fatal = rt.fatal.lock().unwrap();
                            if fatal.is_none() {
                                *fatal = Some(WorkerOutcome::Abort(msg));
                            }
                            drop(fatal);
                            rt.wake_all_queues();
                        }
                    }
                    WorkerOutcome::Exit(code) => {
                        {
                            let mut st = slot_bg.state.lock().unwrap();
                            st.done = true;
                            st.ok = true;
                            slot_bg.cv.notify_all();
                        }
                        let mut fatal = rt.fatal.lock().unwrap();
                        if fatal.is_none() {
                            *fatal = Some(WorkerOutcome::Exit(code));
                        }
                        drop(fatal);
                        rt.wake_all_queues();
                    }
                }
            })
            .map_err(|e| format!("failed to spawn worker thread: {e}"))?;
        self.workers.lock().unwrap().handles.push(handle);
        Ok(id)
    }

    pub fn wait(&self, self_id: Option<i64>, id: i64, want_err: bool) -> WaitOutcome {
        if id <= 0 || self_id == Some(id) {
            return WaitOutcome::InvalidHandle;
        }
        let slot = {
            let table = self.workers.lock().unwrap();
            match table.slots.get(&id) {
                Some(s) => Arc::clone(s),
                None => return WaitOutcome::InvalidHandle,
            }
        };
        let mut st = slot.state.lock().unwrap();
        while !st.done {
            st = slot.cv.wait(st).unwrap();
        }
        if st.ok {
            WaitOutcome::Ok
        } else if want_err && !st.error_taken {
            st.error_taken = true;
            WaitOutcome::ContainedAbort(st.error.clone())
        } else {
            WaitOutcome::ContainedAbort(None)
        }
    }

    pub fn join_all(&self) -> Option<WorkerOutcome> {
        loop {
            let batch: Vec<JoinHandle<()>> = {
                let mut table = self.workers.lock().unwrap();
                std::mem::take(&mut table.handles)
            };
            if batch.is_empty() {
                break;
            }
            for h in batch {
                let _ = h.join();
            }
        }
        self.fatal.lock().unwrap().clone()
    }
}
