/**
 * PackForge Layered Code Editor
 * Native textarea (100% OS clipboard, undo/redo, selection) + synchronized syntax highlight,
 * line-number gutter, error/warning indicators, floating 1.21.11 autocomplete, and F12 go-to-def.
 */

const EXECUTE_KEYWORDS = new Set([
  "as", "at", "positioned", "rotated", "facing", "align", "anchored",
  "in", "summon", "on", "if", "unless", "store", "run", "result", "success",
  "score", "storage", "entity", "block", "blocks", "data", "predicate",
  "biome", "dimension", "loaded", "items", "function", "with", "from", "value",
  "objectives", "players", "add", "remove", "set", "get", "reset", "operation",
  "matches", "grant", "revoke", "only", "modify", "merge", "append", "prepend",
]);

function escapeHtml(str) {
  return str
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function highlightMcfunctionLine(line) {
  const trimmed = line.trimStart();
  if (trimmed.startsWith("#")) {
    return `<span class="hl-comment">${escapeHtml(line)}</span>`;
  }

  let out = "";
  let i = 0;
  let sawFirstWord = false;

  while (i < line.length) {
    const ch = line[i];

    // Macro variable $(foo)
    if (ch === "$" && line[i + 1] === "(") {
      const end = line.indexOf(")", i + 2);
      if (end !== -1) {
        out += `<span class="hl-macro">${escapeHtml(line.slice(i, end + 1))}</span>`;
        i = end + 1;
        continue;
      }
    }

    // Macro prefix $ at start of command
    if (!sawFirstWord && ch === "$") {
      out += `<span class="hl-macro">$</span>`;
      i++;
      continue;
    }

    // Quoted strings
    if (ch === '"' || ch === "'") {
      let j = i + 1;
      while (j < line.length) {
        if (line[j] === "\\" && j + 1 < line.length) { j += 2; continue; }
        if (line[j] === ch) { j++; break; }
        j++;
      }
      out += `<span class="hl-str">${escapeHtml(line.slice(i, j))}</span>`;
      i = j;
      continue;
    }

    // Selectors @a @e @p @r @s @n
    if (ch === "@" && i + 1 < line.length && "aeprsn".includes(line[i + 1])) {
      out += `<span class="hl-sel">${escapeHtml(line.slice(i, i + 2))}</span>`;
      i += 2;
      continue;
    }

    // Word / resource location / number
    if (/[#A-Za-z0-9_~^.:/-]/.test(ch)) {
      let j = i + 1;
      while (j < line.length && /[#A-Za-z0-9_~^.:/-]/.test(line[j])) j++;
      const tok = line.slice(i, j);
      if (!sawFirstWord && /^[a-z_]+$/.test(tok)) {
        sawFirstWord = true;
        out += `<span class="hl-cmd">${escapeHtml(tok)}</span>`;
      } else if (tok.includes(":")) {
        out += `<span class="hl-res">${escapeHtml(tok)}</span>`;
      } else if (/^[~^]?-?\d+(\.\d+)?[bslfdBSLFDt]?$/.test(tok) || tok === "~" || tok === "^") {
        out += `<span class="hl-num">${escapeHtml(tok)}</span>`;
      } else if (EXECUTE_KEYWORDS.has(tok)) {
        out += `<span class="hl-kw">${escapeHtml(tok)}</span>`;
      } else {
        out += escapeHtml(tok);
      }
      i = j;
      continue;
    }

    out += escapeHtml(ch);
    i++;
  }
  return out;
}

function highlightJsonLine(line) {
  return escapeHtml(line)
    .replace(/(&quot;[^&]*?&quot;)(\s*:)/g, '<span class="hl-jkey">$1</span>$2')
    .replace(/:\s*(&quot;[^&]*?&quot;)/g, ': <span class="hl-str">$1</span>')
    .replace(/\b(true|false|null)\b/g, '<span class="hl-kw">$1</span>')
    .replace(/\b(-?\d+(?:\.\d+)?)\b/g, '<span class="hl-num">$1</span>');
}

const KIND_LABELS = {
  command: "cmd",
  keyword: "kw",
  function: "fn",
  function_tag: "#tag",
  component: "comp",
  item_model: "model",
  item: "item",
  selector: "sel",
  property: "prop",
  scoreboard: "obj",
  storage: "nbt",
  predicate: "pred",
  advancement: "adv",
  loot_table: "loot",
  dialog: "dlg",
  dimension: "dim",
  attribute: "attr",
  entity: "ent",
  particle: "ptcl",
  sound: "snd",
  tag: "tag",
  operator: "op",
  nbt_tag: "nbt",
  nbt_val: "val",
  effect: "fx",
};

export class CodeEditor {
  constructor(bridge, callbacks) {
    this.bridge = bridge;
    this.cb = callbacks;

    this.root = document.getElementById("code-editor");
    this.gutter = document.getElementById("editor-gutter");
    this.highlight = document.getElementById("editor-highlight");
    this.textarea = document.getElementById("editor-textarea");
    this.acPopup = document.getElementById("ac-popup");
    this.acSig = document.getElementById("ac-sig");
    this.acList = document.getElementById("ac-list");
    this.acDoc = document.getElementById("ac-doc");

    this.currentPath = null;
    this.diagnostics = [];
    this.acItems = [];
    this.acIndex = 0;
    this.acReplace = { start: 0, end: 0, line: 0 };
    this._acTimer = null;
    this._diagTimer = null;
    this._suppressNextAc = false;
    this._suppressNextHistory = false;
    this._acReqSeq = 0;
    this.histories = new Map(); // path -> { stack: [{ value, start, end }], ptr, lastTime, lastKind }

    this._bindEvents();
  }

  _getHistory() {
    if (!this.currentPath) return null;
    let h = this.histories.get(this.currentPath);
    if (!h) {
      h = {
        stack: [{ value: this.textarea.value, start: 0, end: 0 }],
        ptr: 0,
        lastTime: 0,
        lastKind: "init",
      };
      this.histories.set(this.currentPath, h);
    }
    return h;
  }

  _recordSnapshot(kind = "edit", forceNew = false) {
    const h = this._getHistory();
    if (!h) return;
    const val = this.textarea.value;
    const start = this.textarea.selectionStart || 0;
    const end = this.textarea.selectionEnd || 0;
    const cur = h.stack[h.ptr];
    if (cur && cur.value === val) {
      cur.start = start;
      cur.end = end;
      return;
    }

    const now = Date.now();
    // Truncate any redo branch
    if (h.ptr < h.stack.length - 1) {
      h.stack.length = h.ptr + 1;
    }

    // Only coalesce continuous non-whitespace typing within 400ms
    const canCoalesce =
      !forceNew &&
      kind === "type" &&
      h.lastKind === "type" &&
      now - h.lastTime < 400 &&
      h.ptr > 0;

    if (canCoalesce) {
      h.stack[h.ptr] = { value: val, start, end };
    } else {
      h.stack.push({ value: val, start, end });
      if (h.stack.length > 250) {
        h.stack.shift();
      }
      h.ptr = h.stack.length - 1;
    }
    h.lastTime = now;
    h.lastKind = kind;
  }

  _applyProgrammaticEdit(newValue, selStart, selEnd, kind = "edit") {
    // Freeze whatever was typed immediately before this action as its own undo checkpoint
    this._recordSnapshot("pre", true);
    this.textarea.value = newValue;
    this.textarea.focus();
    this.textarea.setSelectionRange(selStart, selEnd);
    this._recordSnapshot(kind, true);
    this._suppressNextHistory = true;
    this.textarea.dispatchEvent(new Event("input"));
  }

  undo() {
    const h = this._getHistory();
    if (!h || h.ptr <= 0) return;
    h.ptr -= 1;
    const snap = h.stack[h.ptr];
    h.lastKind = "undo";
    h.lastTime = 0;
    this.hideAutocomplete();
    this.textarea.value = snap.value;
    this.textarea.focus();
    this.textarea.setSelectionRange(snap.start, snap.end);
    this.renderHighlight();
    this.updateCursor();
    this.cb.onChange(this.textarea.value);
    this._scheduleDiagnose();
  }

  redo() {
    const h = this._getHistory();
    if (!h || h.ptr >= h.stack.length - 1) return;
    h.ptr += 1;
    const snap = h.stack[h.ptr];
    h.lastKind = "redo";
    h.lastTime = 0;
    this.hideAutocomplete();
    this.textarea.value = snap.value;
    this.textarea.focus();
    this.textarea.setSelectionRange(snap.start, snap.end);
    this.renderHighlight();
    this.updateCursor();
    this.cb.onChange(this.textarea.value);
    this._scheduleDiagnose();
  }

  _bindEvents() {
    this.textarea.addEventListener("scroll", () => {
      this.highlight.scrollTop = this.textarea.scrollTop;
      this.highlight.scrollLeft = this.textarea.scrollLeft;
      this.gutter.scrollTop = this.textarea.scrollTop;
      this.hideAutocomplete();
    });

    this.textarea.addEventListener("input", (e) => {
      if (this._suppressNextHistory) {
        this._suppressNextHistory = false;
      } else {
        const inputType = e.inputType || "";
        const data = typeof e.data === "string" ? e.data : "";
        const isWhitespace =
          inputType === "insertLineBreak" ||
          inputType === "insertParagraph" ||
          (data.length > 0 && /^\s+$/.test(data));
        const isAtomic =
          isWhitespace ||
          inputType.startsWith("delete") ||
          inputType.startsWith("insertFrom");
        const kind = isWhitespace ? "whitespace" : isAtomic ? "atomic" : "type";
        this._recordSnapshot(kind, isAtomic);
      }

      this.renderHighlight();
      this.updateCursor();
      this.cb.onChange(this.textarea.value);
      if (this._suppressNextAc) {
        this._suppressNextAc = false;
      } else {
        this._scheduleAutocomplete();
      }
      this._scheduleDiagnose();
    });

    this.textarea.addEventListener("click", (e) => {
      this.updateCursor();
      this.hideAutocomplete();
      if (e.ctrlKey || e.metaKey) {
        this.triggerGoToDefinition();
      }
    });

    this.textarea.addEventListener("keyup", (e) => {
      if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) {
        this.updateCursor();
      }
    });

    this.textarea.addEventListener("keydown", (e) => {
      // Autocomplete navigation when open
      if (!this.acPopup.classList.contains("hidden")) {
        if (e.key === "ArrowDown") {
          e.preventDefault();
          this.acIndex = (this.acIndex + 1) % this.acItems.length;
          this._renderAcItems();
          return;
        }
        if (e.key === "ArrowUp") {
          e.preventDefault();
          this.acIndex = (this.acIndex - 1 + this.acItems.length) % this.acItems.length;
          this._renderAcItems();
          return;
        }
        if (e.key === "Tab" || e.key === "Enter") {
          e.preventDefault();
          this.acceptAutocomplete(this.acIndex);
          return;
        }
        if (e.key === "Escape") {
          e.preventDefault();
          this.hideAutocomplete();
          return;
        }
      }

      // Ctrl+Z -> Undo | Ctrl+Y or Ctrl+Shift+Z -> Redo
      if ((e.ctrlKey || e.metaKey) && !e.altKey) {
        const k = e.key.toLowerCase();
        if (k === "z" && !e.shiftKey) {
          e.preventDefault();
          this.undo();
          return;
        }
        if (k === "y" || (k === "z" && e.shiftKey)) {
          e.preventDefault();
          this.redo();
          return;
        }
      }

      // Ctrl+Space -> manual autocomplete
      if (e.ctrlKey && e.code === "Space") {
        e.preventDefault();
        this.requestAutocomplete(true);
        return;
      }

      // Ctrl+S -> save
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        this.cb.onSave();
        return;
      }

      // F12 -> go to definition
      if (e.key === "F12") {
        e.preventDefault();
        this.triggerGoToDefinition();
        return;
      }

      // Ctrl+/ -> toggle # comment on current line(s)
      if ((e.ctrlKey || e.metaKey) && e.key === "/" && this.isMcfunction()) {
        e.preventDefault();
        this.toggleComment();
        return;
      }

      // Tab -> insert 2 spaces (undoable!)
      if (e.key === "Tab") {
        e.preventDefault();
        const s = this.textarea.selectionStart;
        const end = this.textarea.selectionEnd;
        const val = this.textarea.value;
        const next = val.slice(0, s) + "  " + val.slice(end);
        this._applyProgrammaticEdit(next, s + 2, s + 2, "whitespace");
      }
    });
  }

  isMcfunction() {
    return !!this.currentPath && this.currentPath.endsWith(".mcfunction");
  }

  isJson() {
    return !!this.currentPath && (this.currentPath.endsWith(".json") || this.currentPath.endsWith(".mcmeta"));
  }

  load(path, content, diagnostics = []) {
    this.currentPath = path;
    this.diagnostics = diagnostics;
    this.textarea.value = content;
    const existing = this.histories.get(path);
    if (!existing || existing.stack[existing.ptr]?.value !== content) {
      this.histories.set(path, {
        stack: [{ value: content, start: 0, end: 0 }],
        ptr: 0,
        lastTime: 0,
        lastKind: "init",
      });
    }
    this.textarea.scrollTop = 0;
    this.textarea.scrollLeft = 0;
    this.hideAutocomplete();
    this.renderHighlight();
    this.updateCursor();
  }

  getValue() {
    return this.textarea.value;
  }

  setDiagnostics(diagnostics) {
    this.diagnostics = diagnostics || [];
    this.renderHighlight();
  }

  getCursorPos() {
    const pos = this.textarea.selectionStart || 0;
    const before = this.textarea.value.slice(0, pos);
    const lines = before.split("\n");
    return { line: lines.length - 1, col: lines[lines.length - 1].length, offset: pos };
  }

  goToLine(lineNo, col = 0) {
    const lines = this.textarea.value.split("\n");
    const clamped = Math.max(0, Math.min(lineNo, lines.length - 1));
    let offset = 0;
    for (let i = 0; i < clamped; i++) offset += lines[i].length + 1;
    offset += Math.min(col, lines[clamped].length);
    this.textarea.focus();
    this.textarea.setSelectionRange(offset, offset);
    this.textarea.scrollTop = Math.max(0, clamped * 21 - 120);
    this.highlight.scrollTop = this.textarea.scrollTop;
    this.gutter.scrollTop = this.textarea.scrollTop;
    this.updateCursor();
  }

  updateCursor() {
    const { line, col } = this.getCursorPos();
    this.cb.onCursor(line + 1, col + 1, this.isMcfunction() ? "mcfunction" : this.isJson() ? "json" : "text");
  }

  toggleComment() {
    const val = this.textarea.value;
    const s = this.textarea.selectionStart;
    const e = this.textarea.selectionEnd;
    const lineStart = val.lastIndexOf("\n", s - 1) + 1;
    let lineEnd = val.indexOf("\n", e);
    if (lineEnd === -1) lineEnd = val.length;

    const block = val.slice(lineStart, lineEnd).split("\n");
    const allCommented = block.every((l) => l.trimStart().startsWith("#") || !l.trim());
    const updated = block.map((l) => {
      if (!l.trim()) return l;
      return allCommented ? l.replace(/^(\s*)#\s?/, "$1") : `# ${l}`;
    });
    const joined = updated.join("\n");
    const next = val.slice(0, lineStart) + joined + val.slice(lineEnd);
    this._applyProgrammaticEdit(next, lineStart, lineStart + joined.length, "comment");
  }

  renderHighlight() {
    const text = this.textarea.value;
    const lines = text.split("\n");

    // Map diagnostics by line
    const diagByLine = new Map();
    for (const d of this.diagnostics) {
      const prev = diagByLine.get(d.line);
      if (!prev || d.severity === "error") diagByLine.set(d.line, d.severity);
    }

    const isMc = this.isMcfunction();
    const isJs = this.isJson();

    const hlLines = new Array(lines.length);
    const gutLines = new Array(lines.length);

    for (let i = 0; i < lines.length; i++) {
      const sev = diagByLine.get(i);
      let html = isMc
        ? highlightMcfunctionLine(lines[i])
        : isJs
          ? highlightJsonLine(lines[i])
          : escapeHtml(lines[i]);
      if (sev === "error") {
        html = `<span class="hl-line-err">${html || " "}</span>`;
      } else if (sev === "warning") {
        html = `<span class="hl-line-warn">${html || " "}</span>`;
      }
      hlLines[i] = html;
      const cls = sev === "error" ? "gutter-line has-error" : sev === "warning" ? "gutter-line has-warning" : "gutter-line";
      gutLines[i] = `<div class="${cls}">${i + 1}</div>`;
    }

    // Trailing newline keeps <pre> scroll height matched to <textarea>
    this.highlight.innerHTML = hlLines.join("\n") + "\n";
    this.gutter.innerHTML = gutLines.join("");
    this.highlight.scrollTop = this.textarea.scrollTop;
    this.highlight.scrollLeft = this.textarea.scrollLeft;
    this.gutter.scrollTop = this.textarea.scrollTop;
  }

  _scheduleAutocomplete() {
    clearTimeout(this._acTimer);
    if (!this.isMcfunction()) {
      this.hideAutocomplete();
      return;
    }
    this._acTimer = setTimeout(() => this.requestAutocomplete(false), 35);
  }

  _scheduleDiagnose() {
    clearTimeout(this._diagTimer);
    this._diagTimer = setTimeout(async () => {
      if (!this.currentPath) return;
      try {
        const res = await this.bridge.diagnose(this.currentPath, this.textarea.value);
        this.setDiagnostics(res.diagnostics || []);
        this.cb.onDiagnostics(res.diagnostics || []);
      } catch {
        // ignore transient errors
      }
    }, 260);
  }

  async requestAutocomplete(force = false) {
    if (!this.isMcfunction()) return;
    const { line, col } = this.getCursorPos();
    const lines = this.textarea.value.split("\n");
    const curLine = lines[line] || "";
    const prefix = curLine.slice(0, col);

    if (!force && (!prefix.trim() || prefix.trimStart().startsWith("#"))) {
      this.hideAutocomplete();
      return;
    }

    const reqId = ++this._acReqSeq;
    try {
      const res = await this.bridge.complete(this.currentPath, this.textarea.value, line, col);
      if (reqId !== this._acReqSeq) return; // drop stale out-of-order response
      const items = res.items || [];
      if (!items.length) {
        this.hideAutocomplete();
        return;
      }
      this.acItems = items;
      this.acIndex = 0;
      this.acReplace = { start: res.replaceStart, end: res.replaceEnd, line };
      if (this.acSig) {
        if (res.signature) {
          this.acSig.textContent = res.signature;
          this.acSig.classList.remove("hidden");
        } else {
          this.acSig.classList.add("hidden");
        }
      }
      this._positionAcPopup(line, col);
      this._renderAcItems();
      this.acPopup.classList.remove("hidden");
    } catch {
      this.hideAutocomplete();
    }
  }

  _positionAcPopup(line, col) {
    const charW = 8.15;
    const lineH = 21;
    const top = Math.max(24, 12 + (line + 1) * lineH - this.textarea.scrollTop);
    const left = Math.max(60, 54 + 16 + col * charW - this.textarea.scrollLeft);
    const maxLeft = Math.max(60, this.root.clientWidth - 436);
    const maxTop = Math.max(24, this.root.clientHeight - 260);
    this.acPopup.style.top = `${Math.min(top, maxTop)}px`;
    this.acPopup.style.left = `${Math.min(left, maxLeft)}px`;
  }

  _renderAcItems() {
    this.acList.innerHTML = "";
    this.acItems.forEach((item, idx) => {
      const row = document.createElement("div");
      row.className = `ac-item${idx === this.acIndex ? " selected" : ""}`;
      const kindBadge = KIND_LABELS[item.kind] || item.kind.slice(0, 5);
      row.innerHTML = `<span class="ac-kind ${escapeHtml(item.kind)}">${escapeHtml(kindBadge)}</span><span class="ac-label">${escapeHtml(item.label)}</span>`;
      row.addEventListener("mousedown", (e) => {
        e.preventDefault();
        this.acceptAutocomplete(idx);
      });
      this.acList.appendChild(row);
    });
    const active = this.acItems[this.acIndex];
    this.acDoc.textContent = active?.detail || "";
    const selEl = this.acList.children[this.acIndex];
    if (selEl) selEl.scrollIntoView({ block: "nearest" });
  }

  acceptAutocomplete(idx) {
    const item = this.acItems[idx];
    if (!item) return;
    const val = this.textarea.value;
    const lines = val.split("\n");
    const lineIdx = this.acReplace.line;
    let lineOffset = 0;
    for (let i = 0; i < lineIdx; i++) lineOffset += lines[i].length + 1;

    const absStart = lineOffset + this.acReplace.start;
    const { line: curLine, col: curCol } = this.getCursorPos();
    const effectiveEndCol = curLine === lineIdx ? Math.max(this.acReplace.end, curCol) : this.acReplace.end;
    let absEnd = lineOffset + effectiveEndCol;
    const insert = item.insertText;
    // Avoid double closing quote when completing inside an already-quoted string
    if (insert.endsWith('"') && val[absEnd] === '"') {
      absEnd += 1;
    }
    const needsSpace = item.kind === "command" || item.kind === "keyword";
    const suffix = needsSpace && !item.caretOffset && val[absEnd] !== " " ? " " : "";

    const next = val.slice(0, absStart) + insert + suffix + val.slice(absEnd);
    const caretOffset = item.caretOffset || 0;
    const newCaret = absStart + insert.length + suffix.length + caretOffset;
    this.hideAutocomplete();
    this._suppressNextAc = true;
    this._applyProgrammaticEdit(next, newCaret, newCaret, "autocomplete");
    if (item.retrigger) {
      this.requestAutocomplete(true);
    }
  }

  hideAutocomplete() {
    this.acPopup.classList.add("hidden");
    this.acItems = [];
  }

  async triggerGoToDefinition() {
    if (!this.currentPath) return;
    const { line, col } = this.getCursorPos();
    try {
      const res = await this.bridge.definition(this.currentPath, this.textarea.value, line, col);
      if (res.target && res.target.path) {
        this.cb.onOpenDefinition(res.target);
      } else {
        this.cb.onToast("No definition found under cursor");
      }
    } catch {
      // ignore
    }
  }
}
