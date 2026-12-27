// US-14: the locked-down code editor.
// Wraps Monaco so the rest of the page never touches Monaco directly.
// If Monaco cannot load, falls back to the plain textarea so the student can still work.
(function () {
  "use strict";

  const BASE = window.MONACO_BASE;

  // Every option that matters for US-14, in one place. Checked item by item in testing.
  const LOCKED_OPTIONS = {
    language: "python",
    theme: "codeexam-ink",             // the page's ink code surface, see defineInkTheme()

    // ---- kept ON ----
    lineNumbers: "on",
    autoIndent: "full",                // Enter after "def f():" indents
    tabSize: 4,
    insertSpaces: true,
    detectIndentation: false,          // always 4 spaces, whatever the starter code uses
    matchBrackets: "always",           // highlight only, does not insert anything
    automaticLayout: true,             // resize with the pane
    scrollBeyondLastLine: false,
    fontFamily: "'JetBrains Mono', Consolas, monospace",
    fontSize: 14,

    // ---- turned OFF: suggestions / autocomplete ----
    quickSuggestions: false,
    suggestOnTriggerCharacters: false,
    wordBasedSuggestions: "off",       // in old versions this was a boolean: false
    snippetSuggestions: "none",
    tabCompletion: "off",
    acceptSuggestionOnEnter: "off",
    acceptSuggestionOnCommitCharacter: false,
    inlineSuggest: { enabled: false }, // ghost text
    suggest: { showWords: false, showSnippets: false, showKeywords: false },

    // ---- turned OFF: hints, hovers, quick fixes ----
    parameterHints: { enabled: false },
    hover: { enabled: false },
    lightbulb: { enabled: "off" },     // older versions: { enabled: false }
    codeLens: false,
    links: false,
    colorDecorators: false,
    stickyScroll: { enabled: false },

    // ---- turned OFF: auto-closing / auto-editing ----
    autoClosingBrackets: "never",
    autoClosingQuotes: "never",
    autoClosingOvertype: "never",
    autoClosingDelete: "never",
    autoSurround: "never",
    formatOnType: false,
    formatOnPaste: false,

    // ---- turned OFF: error squiggles ----
    renderValidationDecorations: "off",

    // ---- turned OFF: minimap ----
    minimap: { enabled: false },
  };

  // Monaco's own spell checking does not exist, but the browser could spell-check the
  // hidden textarea Monaco types into. Turn that off explicitly.
  function disableBrowserSpellcheck(container) {
    container.querySelectorAll("textarea").forEach((t) => {
      t.setAttribute("spellcheck", "false");
      t.setAttribute("autocorrect", "off");
      t.setAttribute("autocapitalize", "off");
      t.setAttribute("autocomplete", "off");
    });
  }

  // Keys that would open assistance even with the options above.
  function blockAssistKeys(editor) {
    const noop = () => {};
    const { KeyMod, KeyCode } = monaco;
    editor.addCommand(KeyMod.CtrlCmd | KeyCode.Space, noop);                  // trigger suggest
    editor.addCommand(KeyMod.CtrlCmd | KeyMod.Shift | KeyCode.Space, noop);   // parameter hints
    editor.addCommand(KeyCode.F1, noop);                                      // command palette
    editor.addCommand(KeyMod.CtrlCmd | KeyCode.Period, noop);                 // quick fix
    editor.addCommand(KeyMod.Shift | KeyMod.Alt | KeyCode.KeyF, noop);        // format document
  }

  function loadMonaco() {
    return new Promise((resolve, reject) => {
      if (!BASE || typeof window.require !== "function") {
        reject(new Error("Monaco loader not available"));
        return;
      }
      // Monaco runs helper code in a Web Worker. Loading it from another origin needs this proxy.
      const proxy = URL.createObjectURL(new Blob([
        "self.MonacoEnvironment = { baseUrl: '" + BASE + "/' };" +
        "importScripts('" + BASE + "/vs/base/worker/workerMain.js');"
      ], { type: "text/javascript" }));
      window.MonacoEnvironment = { getWorkerUrl: () => proxy };

      window.require.config({ paths: { vs: BASE + "/vs" } });
      const timer = setTimeout(() => reject(new Error("Monaco took too long to load")), 15000);
      window.require(["vs/editor/editor.main"], () => { clearTimeout(timer); resolve(); }, reject);
    });
  }

  // Monaco only takes hex colours, so read each code token from the stylesheet and let the
  // browser turn it into RGB. The colours stay defined once, in app.css.
  function tokenHex(name, fallback) {
    const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    if (!value) return fallback;
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 1;
    const ctx = canvas.getContext("2d");
    if (!ctx) return fallback;
    ctx.fillStyle = value;
    ctx.fillRect(0, 0, 1, 1);
    const [r, g, b] = ctx.getImageData(0, 0, 1, 1).data;
    return "#" + [r, g, b].map((n) => n.toString(16).padStart(2, "0")).join("");
  }

  function defineInkTheme() {
    const bg = tokenHex("--code-bg", "#141b26");
    const bg2 = tokenHex("--code-bg-2", "#1e2533");
    const text = tokenHex("--code-text", "#e6eaf0");
    const muted = tokenHex("--code-muted", "#95a0b0");
    const kw = tokenHex("--code-kw", "#7fb0ff");
    const str = tokenHex("--code-str", "#bcd3f5");
    const line = tokenHex("--code-line", "#2a3242");
    const strip = (hex) => hex.slice(1);
    monaco.editor.defineTheme("codeexam-ink", {
      base: "vs-dark",
      inherit: true,
      rules: [
        { token: "", foreground: strip(text) },
        { token: "keyword", foreground: strip(kw) },
        { token: "string", foreground: strip(str) },
        { token: "number", foreground: strip(str) },
        { token: "comment", foreground: strip(muted), fontStyle: "italic" },
      ],
      colors: {
        "editor.background": bg,
        "editor.foreground": text,
        "editor.lineHighlightBackground": bg2,
        "editor.lineHighlightBorder": bg2,
        "editorLineNumber.foreground": muted,
        "editorLineNumber.activeForeground": text,
        "editorCursor.foreground": kw,
        "editor.selectionBackground": line,
        "editorIndentGuide.background1": line,
        "editorBracketMatch.border": muted,
        "editorGutter.background": bg,
        // one colour for every bracket pair: the rainbow default is loud on ink
        "editorBracketHighlight.foreground1": text,
        "editorBracketHighlight.foreground2": text,
        "editorBracketHighlight.foreground3": text,
        "editorBracketHighlight.foreground4": text,
        "editorBracketHighlight.foreground5": text,
        "editorBracketHighlight.foreground6": text,
      },
    });
  }

  // ---- Adapter used when Monaco is available ----
  function monacoAdapter(container, mode) {
    defineInkTheme();
    const editor = monaco.editor.create(container, Object.assign({}, LOCKED_OPTIONS, {
      contextmenu: mode !== "exam",    // no right-click menu (and its Paste) in exams
      model: null,
    }));
    blockAssistKeys(editor);
    disableBrowserSpellcheck(container);

    const models = {};                 // one model per question keeps undo history per question
    let changeHandler = null;

    editor.onDidChangeModelContent(() => { if (changeHandler) changeHandler(editor.getValue()); });

    return {
      kind: "monaco",
      // Show question `key`. Creates its model the first time with `initialCode`.
      open(key, initialCode) {
        if (!models[key]) {
          models[key] = monaco.editor.createModel(initialCode || "", "python");
          models[key].updateOptions({ tabSize: 4, insertSpaces: true });
        }
        editor.setModel(models[key]);
      },
      getValue: () => editor.getValue(),
      // Replace the current question's text (used by Reset). Keeps it undoable.
      setValue(text) {
        const model = editor.getModel();
        editor.pushUndoStop();
        editor.executeEdits("reset", [{ range: model.getFullModelRange(), text: text }]);
        editor.pushUndoStop();
      },
      onChange(fn) { changeHandler = fn; },
      setReadOnly(flag) { editor.updateOptions({ readOnly: !!flag }); },
      focus: () => editor.focus(),
      addShortcut(name, fn) {           // only "run" for now: Ctrl/Cmd+Enter
        if (name === "run") editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, fn);
      },
      raw: editor,                       // for the manual test snippet only
    };
  }

  // ---- Adapter used when Monaco fails: the old textarea ----
  function textareaAdapter(textarea, host) {
    host.hidden = true;
    textarea.hidden = false;
    const texts = {};
    let currentKey = null;
    let changeHandler = null;

    textarea.addEventListener("keydown", (e) => {
      if (e.key !== "Tab") return;
      e.preventDefault();
      const s = textarea.selectionStart, end = textarea.selectionEnd;
      textarea.value = textarea.value.slice(0, s) + "    " + textarea.value.slice(end);
      textarea.selectionStart = textarea.selectionEnd = s + 4;
      textarea.dispatchEvent(new Event("input"));
    });
    textarea.addEventListener("input", () => {
      if (currentKey !== null) texts[currentKey] = textarea.value;
      if (changeHandler) changeHandler(textarea.value);
    });

    return {
      kind: "textarea",
      open(key, initialCode) {
        if (currentKey !== null) texts[currentKey] = textarea.value;
        if (!(key in texts)) texts[key] = initialCode || "";
        currentKey = key;
        textarea.value = texts[key];
      },
      getValue: () => textarea.value,
      setValue(text) { textarea.value = text; textarea.dispatchEvent(new Event("input")); },
      onChange(fn) { changeHandler = fn; },
      setReadOnly(flag) { textarea.readOnly = !!flag; },
      focus: () => textarea.focus(),
      addShortcut() {},                  // the page's document-level Ctrl+Enter still works
    };
  }

  // Public API: CodeExamEditor.create({ host, fallback, mode }) -> Promise<adapter>
  window.CodeExamEditor = {
    async create({ host, fallback, mode }) {
      try {
        await loadMonaco();
        return monacoAdapter(host, mode || "exam");
      } catch (err) {
        console.warn("Monaco unavailable, using the plain editor:", err);
        return textareaAdapter(fallback, host);
      }
    },
    LOCKED_OPTIONS,
  };
})();
