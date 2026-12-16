// US-15 live console: runs the student's Python with Pyodide in a background worker.
//
// Why a worker: a running program (or an endless loop) must never freeze the exam page.
// Why SharedArrayBuffer: Python's input() is synchronous, so when the program asks for
// input this worker really pauses (Atomics.wait) until the page writes the typed line into
// the shared buffer. That only works on a cross-origin isolated page; see
// app/services/isolation.py.
//
// Messages from the page:   init {indexURL, control, data, interrupt},  run {code}
// Messages to the page:     ready {version} | load-error {message}
//                           out {stream: "stdout"|"stderr", text}
//                           input                 (the program is waiting for a line)
//                           done {status, ms}     status: Finished | Runtime Error |
//                                                 Compile Error | Stopped
"use strict";

let pyodide = null;
let control = null;     // Int32Array: [0] state (0 waiting, 1 line ready, 2 end of input), [1] byte length
let data = null;        // Uint8Array: the typed line, UTF-8
let interrupt = null;   // Uint8Array: Pyodide's interrupt flag (2 = KeyboardInterrupt, for Stop)
let waitedMs = 0;       // time spent waiting for the student to type, left out of the run time

const decoders = { stdout: new TextDecoder(), stderr: new TextDecoder() };

function writer(stream) {
  return {
    isatty: stream === "stdout",    // line-buffered, so output appears as it is printed
    write(buffer) {
      const text = decoders[stream].decode(buffer, { stream: true });
      if (text) postMessage({ type: "out", stream, text });
      return buffer.length;
    }
  };
}

let pending = new Uint8Array(0);   // the rest of the last typed line not yet read by Python

function askForLine() {
  const started = performance.now();
  Atomics.store(control, 0, 0);
  postMessage({ type: "input" });
  Atomics.wait(control, 0, 0);                       // sleep until the page answers
  waitedMs += performance.now() - started;
  if (Atomics.load(control, 0) !== 1) return null;   // end of input -> EOFError in Python
  return data.slice(0, Atomics.load(control, 1));    // slice copies out of shared memory
}

// Python reads stdin through this: hand over one typed line per request, like a terminal.
// Returning 0 means end of input (EOFError); the next read asks the student again.
function readStdin(buffer) {
  if (pending.length === 0) {
    const line = askForLine();
    if (line === null) return 0;
    pending = line;
  }
  const count = Math.min(buffer.length, pending.length);
  buffer.set(pending.subarray(0, count));
  pending = pending.subarray(count);
  return count;
}

// Runs the code as a file called solution.py, so tracebacks look exactly like a terminal:
//   File "solution.py", line 3, in <module>
// The runner's own frame is dropped from the traceback; nothing else is changed.
const RUNNER = `
import sys, traceback, linecache

def __codeexam_run(source):
    linecache.cache["solution.py"] = (len(source), None, source.splitlines(True), "solution.py")
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except Exception:
        pass
    status = "Finished"
    try:
        code = compile(source, "solution.py", "exec")
    except (SyntaxError, ValueError) as error:
        traceback.print_exception(type(error), error, None)
        status = "Compile Error"
    else:
        scope = {"__name__": "__main__", "__file__": "solution.py", "__builtins__": __builtins__}
        try:
            exec(code, scope)
        except SystemExit as error:
            if error.code not in (None, 0):
                if not isinstance(error.code, int):
                    print(error.code, file=sys.stderr)
                status = "Runtime Error"
        except KeyboardInterrupt:
            status = "Stopped"
        except BaseException as error:
            traceback.print_exception(type(error), error, error.__traceback__.tb_next)
            status = "Runtime Error"
    sys.stdout.flush()
    sys.stderr.flush()
    return status
`;

async function init(message) {
  try {
    control = new Int32Array(message.control);
    data = new Uint8Array(message.data);
    interrupt = new Uint8Array(message.interrupt);
    importScripts(message.indexURL + "pyodide.js");
    pyodide = await loadPyodide({ indexURL: message.indexURL });
    pyodide.setStdout(writer("stdout"));
    pyodide.setStderr(writer("stderr"));
    pyodide.setStdin({ read: readStdin });
    pyodide.setInterruptBuffer(interrupt);
    pyodide.runPython(RUNNER);
    postMessage({ type: "ready", version: pyodide.runPython("import sys; sys.version.split()[0]") });
  } catch (error) {
    postMessage({ type: "load-error", message: String(error && error.message || error) });
  }
}

function run(message) {
  waitedMs = 0;
  pending = new Uint8Array(0);
  interrupt[0] = 0;
  const started = performance.now();
  let status;
  try {
    const runner = pyodide.globals.get("__codeexam_run");
    status = runner(message.code);
    runner.destroy();
  } catch (error) {
    // Only reached if Pyodide itself fails, never for the student's own errors.
    postMessage({ type: "out", stream: "stderr", text: String(error && error.message || error) + "\n" });
    status = "Runtime Error";
  }
  const ms = Math.max(0, Math.round(performance.now() - started - waitedMs));
  postMessage({ type: "done", status, ms });
}

self.onmessage = (event) => {
  if (event.data.type === "init") init(event.data);
  else if (event.data.type === "run") run(event.data);
};
