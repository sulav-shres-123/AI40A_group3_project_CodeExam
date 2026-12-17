// US-15 live console, page side: CodeExamPython drives python_worker.js.
//
//   const python = CodeExamPython.create({ workerUrl, indexURL });
//   python.preload();                       // start downloading Pyodide in the background
//   const result = await python.run(code, {
//     onOutput(stream, text) { ... },       // "stdout" | "stderr", as the program prints
//     onInput() { return Promise<string|null> }   // the student's line; null = end of input
//   });                                     // -> { status, ms }
//   python.stop();                          // Stop button: KeyboardInterrupt, then kill if stuck
//
// Grading never uses this: Submit and Run tests still go to Judge0 on the server.
(function () {
  "use strict";

  const INPUT_BYTES = 64 * 1024;     // longest line the student can type in one go
  const STOP_GRACE_MS = 1500;        // after this, a program that ignores Stop is killed

  function supported() {
    return typeof Worker === "function"
      && typeof SharedArrayBuffer === "function"
      && typeof Atomics === "object"
      && window.crossOriginIsolated === true;
  }

  function create(options) {
    let worker = null;
    let control = null;
    let data = null;
    let interrupt = null;
    let loading = null;        // Promise<version> while/after Pyodide loads
    let current = null;        // the run in progress: { handlers, resolve, stopping, timer }
    const encoder = new TextEncoder();

    function answer(text) {
      if (!control) return;
      if (text === null || text === undefined) {
        Atomics.store(control, 0, 2);                       // end of input
      } else {
        let bytes = encoder.encode(text);
        if (bytes.length > INPUT_BYTES) bytes = bytes.slice(0, INPUT_BYTES);
        data.set(bytes);
        Atomics.store(control, 1, bytes.length);
        Atomics.store(control, 0, 1);
      }
      Atomics.notify(control, 0);
    }

    function finish(result) {
      if (!current) return;
      const run = current;
      current = null;
      clearTimeout(run.timer);
      run.resolve(result);
    }

    function onMessage(event) {
      const message = event.data;
      if (message.type === "ready" || message.type === "load-error") {
        if (loading && loading.settle) loading.settle(message);
        return;
      }
      if (!current) return;
      if (message.type === "out") {
        if (!current.stopping) current.handlers.onOutput(message.stream, message.text);
      } else if (message.type === "input") {
        if (current.stopping) { answer(null); return; }
        Promise.resolve(current.handlers.onInput()).then(answer, () => answer(null));
      } else if (message.type === "done") {
        finish({ status: current.stopping ? "Stopped" : message.status, ms: message.ms });
      }
    }

    function start() {
      control = new Int32Array(new SharedArrayBuffer(8));
      data = new Uint8Array(new SharedArrayBuffer(INPUT_BYTES));
      interrupt = new Uint8Array(new SharedArrayBuffer(1));
      worker = new Worker(options.workerUrl);
      worker.onmessage = onMessage;
      let settle;
      const promise = new Promise((resolve, reject) => {
        settle = (message) => {
          if (message.type === "ready") resolve(message.version);
          else reject(new Error(message.message || "Python could not be loaded."));
        };
      });
      loading = { promise, settle };
      worker.onerror = (event) => settle({ type: "load-error", message: event.message });
      worker.postMessage({
        type: "init", indexURL: options.indexURL,
        control: control.buffer, data: data.buffer, interrupt: interrupt.buffer
      });
      return promise;
    }

    function preload() {
      return (loading ? loading.promise : start());
    }

    async function run(code, handlers) {
      if (current) throw new Error("A program is already running.");
      await preload();
      return new Promise((resolve) => {
        current = { handlers, resolve, stopping: false, timer: null };
        worker.postMessage({ type: "run", code });
      });
    }

    function stop() {
      if (!current || current.stopping) return;
      current.stopping = true;
      interrupt[0] = 2;            // Python raises KeyboardInterrupt at its next step
      answer(null);                // and stops waiting for input, if it was
      current.timer = setTimeout(() => {
        // Stuck where Python cannot be interrupted: kill the worker, load a fresh one later.
        worker.terminate();
        worker = null;
        loading = null;
        finish({ status: "Stopped", ms: null });
      }, STOP_GRACE_MS);
    }

    return {
      preload,
      run,
      stop,
      get running() { return current !== null; },
      get waitingForStop() { return Boolean(current && current.stopping); }
    };
  }

  window.CodeExamPython = { supported, create };
})();
