import { loadGoose, runGoose } from "../host/web/index.js";

declare const source: WebAssembly.Module;
await runGoose(source, { threads: 4, workers: true, sharedQueue: false });
const loaded = await loadGoose(source, {
  workers: false, sharedQueue: true, sharedQueueSlots: 8, sharedQueueSlotBytes: 1024,
});
if (loaded.hasThreads) await loaded.runAsync();
await loaded.dispose();
// @ts-expect-error Unknown queue options should remain errors.
await loadGoose(source, { sharedQueueSlot: 8 });
// @ts-expect-error The worker count must be numeric.
await runGoose(source, { threads: "4" });
