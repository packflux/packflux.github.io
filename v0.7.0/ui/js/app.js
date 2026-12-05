/**
 * PackFlux Main IDE Controller
 */

import { BlocksStudio } from "./blocks_studio.js";
import { createBridge } from "./bridge.js";
import { CodeEditor } from "./editor.js";
import { EntitiesStudio } from "./entities_studio.js";
import { EventsStudio } from "./events_studio.js";
import { ItemsStudio } from "./items_studio.js";
import { ModelsStudio } from "./models_studio.js";
import { PackTree } from "./tree.js";

const STUDIO_ROADMAP = {
  events: {
    title: "Event Listener Studio",
    milestone: "Milestone 2",
    desc: "Visual event hooks (item use, attack, consume, equip, entity interact/spawn/hurt/death, advancement triggers, scoreboard criteria, timers) that generate clean _mcide/ advancements & predicates and jump straight into your .mcfunction handlers.",
  },
  items: {
    title: "Custom Item Studio",
    milestone: "Milestone 3",
    desc: "Upload/pick textures → auto-wire resourcepack items/*.json & models, configure 1.21.11 item components, attribute modifiers, equipment slots & equippable menus, plus per-item event listeners and give functions.",
  },
  entities: {
    title: "Custom Entity Studio",
    milestone: "Milestone 4",
    desc: "Configure base entities, display-entity model rigs, hitboxes, attributes, equipment, spawn items, and entity lifecycle .mcfunction hooks (on_spawn, on_tick, on_interact, on_hurt, on_death).",
  },
  worldgen: {
    title: "Worldgen & Custom Dimensions",
    milestone: "Milestone 5",
    desc: "Structured editors for dimension, dimension_type, noise_settings, biomes, structures, and features — all automatically indexed into /execute in and /locate autocomplete.",
  },
  visuals: {
    title: "WYSIWYG Dialogs, 3D Models & Animations",
    milestone: "Milestone 6",
    desc: "Drag-and-drop 1.21.11 Dialog menu builder wired straight to your .mcfunctions, plus Three.js 3D model/animation previews and keyframe exporters.",
  },
};

class PackForgeApp {
  constructor() {
    this.bridge = createBridge();
    this.tabs = new Map(); // path -> { path, kind, content, savedContent, generated, diagnostics, base64, mime }
    this.activeTab = null;
    this.treeData = { datapack: [], resourcepack: [], all_files: [] };
    this.statusData = null;
    this.ctxNode = null;
    this.dirBrowseTargetInput = null;
    this.dirBrowseReturnModal = null;
    this.pendingZipFile = null;

    this.tree = new PackTree({
      onOpenFile: (p) => this.openFile(p),
      onToggle: () => this.tree.render(this.treeData),
      onContextMenu: (x, y, node) => this.openContextMenu(x, y, node),
    });

    this.editor = new CodeEditor(this.bridge, {
      onChange: (val) => this.onEditorChange(val),
      onSave: () => this.saveActiveTab(),
      onCursor: (ln, col, lang) => {
        document.getElementById("status-cursor").textContent = `Ln ${ln}, Col ${col}`;
        document.getElementById("status-lang").textContent = lang;
      },
      onDiagnostics: (diags) => {
        if (this.activeTab && this.tabs.has(this.activeTab)) {
          this.tabs.get(this.activeTab).diagnostics = diags;
          this.renderProblems(diags);
        }
      },
      onOpenDefinition: async (target) => {
        this.toast(`Jumped to ${target.kind}: ${target.id}`);
        await this.openFile(target.path);
      },
      onToast: (msg) => this.toast(msg),
    });

    this.eventsStudio = new EventsStudio(this.bridge, {
      onOpenFile: (p) => this.openSplitCode(p),
      onEject: (kind, id) => this.ejectAssetToCode(kind, id),
      onMutated: async () => {
        await this.refreshAll();
        // Refresh any open _mcide tabs from disk so edits reflect immediately
        for (const [path, tab] of this.tabs.entries()) {
          if (tab.generated) {
            try {
              const fresh = await this.bridge.readFile(path);
              tab.content = fresh.content ?? "";
              tab.savedContent = tab.content;
              tab.diagnostics = fresh.diagnostics || [];
            } catch {
              this.tabs.delete(path);
            }
          }
        }
        this.renderTabs();
      },
      onToast: (msg) => this.toast(msg),
      getIndexSummary: () => this.statusData?.index || {},
    });

    this.itemsStudio = new ItemsStudio(this.bridge, {
      onOpenFile: (p) => this.openSplitCode(p),
      onEject: (kind, id) => this.ejectAssetToCode(kind, id),
      onMutated: async () => {
        await this.refreshAll();
        for (const [path, tab] of this.tabs.entries()) {
          if (tab.generated) {
            try {
              const fresh = await this.bridge.readFile(path);
              tab.content = fresh.content ?? "";
              tab.savedContent = tab.content;
              tab.diagnostics = fresh.diagnostics || [];
            } catch {
              this.tabs.delete(path);
            }
          }
        }
        this.renderTabs();
      },
      onToast: (msg) => this.toast(msg),
    });

    this.blocksStudio = new BlocksStudio(this.bridge, {
      onOpenFile: (p) => this.openSplitCode(p),
      onEject: (kind, id) => this.ejectAssetToCode(kind, id),
      onMutated: async () => {
        await this.refreshAll();
        for (const [path, tab] of this.tabs.entries()) {
          if (tab.generated) {
            try {
              const fresh = await this.bridge.readFile(path);
              tab.content = fresh.content ?? "";
              tab.savedContent = tab.content;
              tab.diagnostics = fresh.diagnostics || [];
            } catch {
              this.tabs.delete(path);
            }
          }
        }
        this.renderTabs();
      },
      onToast: (msg) => this.toast(msg),
    });

    this.entitiesStudio = new EntitiesStudio(this.bridge, {
      onOpenFile: (p) => this.openSplitCode(p),
      onEject: (kind, id) => this.ejectAssetToCode(kind, id),
      onMutated: async () => {
        await this.refreshAll();
        for (const [path, tab] of this.tabs.entries()) {
          if (tab.generated) {
            try {
              const fresh = await this.bridge.readFile(path);
              tab.content = fresh.content ?? "";
              tab.savedContent = tab.content;
              tab.diagnostics = fresh.diagnostics || [];
            } catch {
              this.tabs.delete(path);
            }
          }
        }
        this.renderTabs();
      },
      onToast: (msg) => this.toast(msg),
    });

    this.modelsStudio = new ModelsStudio(this.bridge, {
      onOpenFile: (p) => this.openFile(p),
      onMutated: async () => {
        await this.refreshAll();
        for (const [path, tab] of this.tabs.entries()) {
          if (tab.generated) {
            try {
              const fresh = await this.bridge.readFile(path);
              tab.content = fresh.content ?? "";
              tab.savedContent = tab.content;
              tab.diagnostics = fresh.diagnostics || [];
            } catch {
              this.tabs.delete(path);
            }
          }
        }
        this.renderTabs();
      },
      onToast: (msg) => this.toast(msg),
    });
  }

  async start() {
    await this.bridge.init();
    this.initColumnToggles();
    this.bindUI();
    await this.refreshAll();

    // Open starter load.mcfunction automatically if present
    const firstFn = (this.treeData.all_files || []).find(
      (f) => f.endsWith("/load.mcfunction") && !f.includes("/_mcide/")
    ) || (this.treeData.all_files || []).find((f) => f.endsWith(".mcfunction"));
    if (firstFn) {
      await this.openFile(firstFn);
    }
  }

  toast(msg) {
    const el = document.getElementById("status-toast");
    el.textContent = msg;
    clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => { el.textContent = ""; }, 3200);
  }

  initColumnToggles() {
    let saved = {};
    try {
      saved = JSON.parse(localStorage.getItem("packflux.cols") || "{}");
    } catch {
      saved = {};
    }
    const apply = (col, visible) => {
      document.body.classList.toggle(`hide-${col}`, !visible);
      const btn = document.querySelector(`.col-toggle[data-col-toggle="${col}"]`);
      if (btn) btn.classList.toggle("active", visible);
    };
    document.querySelectorAll(".col-toggle").forEach((btn) => {
      const col = btn.dataset.colToggle;
      const visible = saved[col] !== false;
      apply(col, visible);
      btn.addEventListener("click", () => {
        const nextVisible = document.body.classList.contains(`hide-${col}`);
        apply(col, nextVisible);
        saved[col] = nextVisible;
        try {
          localStorage.setItem("packflux.cols", JSON.stringify(saved));
        } catch {}
      });
    });
  }

  async refreshAll() {
    this.statusData = await this.bridge.status();
    this.treeData = await this.bridge.getTree();
    this.renderStatus();
    this.tree.render(this.treeData);
    this.renderSymbols();
  }

  renderStatus() {
    const meta = this.statusData.meta || {};
    document.getElementById("project-name").textContent = meta.name || "Workspace";
    document.getElementById("project-ns").textContent = meta.namespace || "mypack";
    const chip = document.getElementById("status-mode");
    if (this.statusData.is_live_disk) {
      chip.textContent = "LIVE DISK";
      chip.classList.add("live");
    } else {
      chip.textContent = this.bridge.mode === "pyodide" ? "BROWSER (PYODIDE)" : "IN-MEMORY";
      chip.classList.remove("live");
    }
    document.getElementById("status-workspace").textContent = this.statusData.workspace || "";

    // Hide host folder picker buttons in browser mode
    if (!this.bridge.supportsHostBrowse) {
      document.getElementById("btn-open-folder").classList.add("hidden");
      document.getElementById("np-dir-field").classList.add("hidden");
    }
  }

  renderSymbols() {
    const idx = this.statusData?.index || {};
    const c = idx.counts || {};
    document.getElementById("symbols-counts").textContent =
      `${c.functions || 0} fn · ${c.item_models || 0} models · ${c.scoreboards || 0} obj`;

    const list = document.getElementById("symbols-list");
    list.innerHTML = "";
    const addRow = (kindCls, kindTxt, label, onClick) => {
      const r = document.createElement("div");
      r.className = "sym-row";
      r.innerHTML = `<span class="sym-kind ${kindCls}">${kindTxt}</span><span>${label}</span>`;
      if (onClick) r.addEventListener("click", onClick);
      list.appendChild(r);
    };

    for (const fn of (idx.functions || []).slice(0, 20)) {
      addRow("fn", "fn", fn, () => {
        const [ns, rest] = fn.split(":");
        this.openFile(`datapack/data/${ns}/function/${rest}.mcfunction`);
      });
    }
    for (const im of (idx.item_models || []).slice(0, 15)) {
      addRow("model", "item", im, () => {
        const [ns, rest] = im.split(":");
        this.openFile(`resourcepack/assets/${ns}/items/${rest}.json`);
      });
    }
    for (const obj of (idx.scoreboards || []).slice(0, 10)) {
      addRow("obj", "obj", obj);
    }
    for (const tg of (idx.tags || []).slice(0, 10)) {
      addRow("tag", "tag", tg);
    }
  }

  async openFile(path, line = null) {
    // Switch to code view
    this.setActiveView("code");
    if (!this.tabs.has(path)) {
      try {
        const data = await this.bridge.readFile(path);
        this.tabs.set(path, {
          path,
          kind: data.kind,
          content: data.content ?? "",
          savedContent: data.content ?? "",
          generated: !!data.generated,
          diagnostics: data.diagnostics || [],
          base64: data.base64,
          mime: data.mime,
          size: data.size,
        });
      } catch (err) {
        this.toast(`Open failed: ${err.message}`);
        return;
      }
    }
    this.activeTab = path;
    this.tree.setSelected(path);
    this.renderTabs();
    this.renderActiveTab();
    if (line !== null) {
      this.editor.goToLine(line);
    }
  }

  renderTabs() {
    const bar = document.getElementById("tabs-list");
    bar.innerHTML = "";
    for (const [path, tab] of this.tabs.entries()) {
      const el = document.createElement("div");
      el.className = `tab${path === this.activeTab ? " active" : ""}`;
      el.title = path;
      const name = path.split("/").pop();
      const dirty = tab.kind === "text" && tab.content !== tab.savedContent;

      el.innerHTML = `
        <span>${name}</span>
        ${dirty ? '<span class="tab-dirty" title="Unsaved changes"></span>' : ""}
        <button class="tab-close" title="Close tab">×</button>
      `;
      el.addEventListener("click", (e) => {
        if (e.target.classList.contains("tab-close")) {
          e.stopPropagation();
          this.closeTab(path);
          return;
        }
        this.activeTab = path;
        this.tree.setSelected(path);
        this.renderTabs();
        this.renderActiveTab();
      });
      bar.appendChild(el);
    }
  }

  closeTab(path) {
    this.tabs.delete(path);
    if (this.activeTab === path) {
      const remaining = Array.from(this.tabs.keys());
      this.activeTab = remaining.length ? remaining[remaining.length - 1] : null;
    }
    this.renderTabs();
    this.renderActiveTab();
  }

  renderActiveTab() {
    const empty = document.getElementById("editor-empty");
    const code = document.getElementById("code-editor");
    const imgView = document.getElementById("image-viewer");
    const genBanner = document.getElementById("generated-banner");

    if (!this.activeTab || !this.tabs.has(this.activeTab)) {
      empty.classList.remove("hidden");
      code.classList.add("hidden");
      imgView.classList.add("hidden");
      genBanner.classList.add("hidden");
      this.renderProblems([]);
      return;
    }

    const tab = this.tabs.get(this.activeTab);
    empty.classList.add("hidden");
    genBanner.classList.toggle("hidden", !tab.generated);

    if (tab.kind === "image") {
      code.classList.add("hidden");
      imgView.classList.remove("hidden");
      const img = document.getElementById("image-preview");
      img.src = `data:${tab.mime};base64,${tab.base64}`;
      img.onload = () => {
        document.getElementById("image-meta").textContent =
          `${tab.path} — ${img.naturalWidth}×${img.naturalHeight}px (${tab.size} bytes)`;
      };
      this.renderProblems([]);
    } else if (tab.kind === "text") {
      imgView.classList.add("hidden");
      code.classList.remove("hidden");
      this.editor.load(tab.path, tab.content, tab.diagnostics);
      this.renderProblems(tab.diagnostics);
    } else {
      code.classList.add("hidden");
      imgView.classList.add("hidden");
      empty.classList.remove("hidden");
      this.toast("Binary file preview not supported.");
    }
  }

  onEditorChange(val) {
    if (!this.activeTab || !this.tabs.has(this.activeTab)) return;
    const tab = this.tabs.get(this.activeTab);
    const wasDirty = tab.content !== tab.savedContent;
    tab.content = val;
    const isDirty = tab.content !== tab.savedContent;
    if (wasDirty !== isDirty) this.renderTabs();
  }

  async saveActiveTab() {
    if (!this.activeTab || !this.tabs.has(this.activeTab)) return;
    const tab = this.tabs.get(this.activeTab);
    if (tab.kind !== "text") return;
    try {
      const res = await this.bridge.writeFile(tab.path, tab.content, false);
      tab.savedContent = tab.content;
      tab.diagnostics = res.diagnostics || [];
      this.statusData.index = res.index;
      this.editor.setDiagnostics(tab.diagnostics);
      this.renderTabs();
      this.renderProblems(tab.diagnostics);
      this.renderSymbols();
      this.toast(`Saved ${tab.path.split("/").pop()}`);
    } catch (err) {
      this.toast(`Save error: ${err.message}`);
    }
  }

  renderProblems(diags) {
    const list = document.getElementById("problems-list");
    const errs = diags.filter((d) => d.severity === "error").length;
    const warns = diags.filter((d) => d.severity === "warning").length;
    document.getElementById("prob-err-count").textContent = String(errs);
    document.getElementById("prob-warn-count").textContent = String(warns);

    list.innerHTML = "";
    if (!diags.length) {
      list.innerHTML = '<div class="problems-empty">No problems detected.</div>';
      return;
    }
    for (const d of diags) {
      const row = document.createElement("div");
      row.className = "problem-row";
      row.innerHTML = `
        <span class="problem-sev ${d.severity}">${d.severity}</span>
        <span>${d.message}</span>
        <span class="problem-loc">${(d.file || this.activeTab || "").split("/").pop()}:${(d.line || 0) + 1}</span>
      `;
      row.addEventListener("click", () => {
        if (d.file) this.openFile(d.file, d.line || 0);
        else this.editor.goToLine(d.line || 0, d.col || 0);
      });
      list.appendChild(row);
    }
  }

  setActiveView(view) {
    document.querySelectorAll(".rail-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.view === view);
    });
    const codeView = document.getElementById("view-code");
    const eventsView = document.getElementById("view-events");
    const itemsView = document.getElementById("view-items");
    const blocksView = document.getElementById("view-blocks");
    const entitiesView = document.getElementById("view-entities");
    const modelsView = document.getElementById("view-models");
    const studioView = document.getElementById("view-studio");
    codeView.classList.add("hidden");
    eventsView.classList.add("hidden");
    itemsView.classList.add("hidden");
    blocksView.classList.add("hidden");
    entitiesView.classList.add("hidden");
    modelsView.classList.add("hidden");
    studioView.classList.add("hidden");
    if (view !== "models") this.modelsStudio.close();

    if (view === "code") {
      codeView.classList.remove("hidden");
      this.closeSplitCode();
    } else if (view === "events") {
      eventsView.classList.remove("hidden");
      this.eventsStudio.open();
    } else if (view === "items") {
      itemsView.classList.remove("hidden");
      this.itemsStudio.open();
    } else if (view === "blocks") {
      blocksView.classList.remove("hidden");
      this.blocksStudio.open();
    } else if (view === "entities") {
      entitiesView.classList.remove("hidden");
      this.entitiesStudio.open();
    } else if (view === "models") {
      modelsView.classList.remove("hidden");
      this.modelsStudio.open();
    } else {
      studioView.classList.remove("hidden");
      const info = STUDIO_ROADMAP[view];
      document.getElementById("studio-placeholder-content").innerHTML = `
        <div class="empty-card">
          <span class="badge badge-mc">${info.milestone}</span>
          <h2 style="margin-top:10px">${info.title}</h2>
          <p>${info.desc}</p>
          <p style="font-size:12px;color:var(--text-dim)">All generated plumbing will live cleanly in <code>_mcide/</code> and hook directly into your hand-written <code>.mcfunction</code> code.</p>
          <button class="btn btn-primary" id="btn-back-code">Back to .mcfunction IDE</button>
        </div>
      `;
      document.getElementById("btn-back-code").onclick = () => this.setActiveView("code");
    }
  }

  // ---- Modals ----
  showModal(id) {
    document.getElementById("modal-backdrop").classList.remove("hidden");
    document.querySelectorAll(".modal").forEach((m) => m.classList.add("hidden"));
    document.getElementById(id).classList.remove("hidden");
  }

  closeModals() {
    document.getElementById("modal-backdrop").classList.add("hidden");
    document.querySelectorAll(".modal").forEach((m) => m.classList.add("hidden"));
  }

  async openDirBrowser(targetInputId, returnModalId) {
    this.dirBrowseTargetInput = targetInputId;
    this.dirBrowseReturnModal = returnModalId;
    const currentVal = document.getElementById(targetInputId).value.trim();
    this.showModal("modal-dir-browser");
    await this.loadDirBrowser(currentVal || null);
  }

  async loadDirBrowser(dir) {
    try {
      const data = await this.bridge.browseDir(dir);
      document.getElementById("db-current").value = data.current;
      const list = document.getElementById("db-list");
      list.innerHTML = "";
      document.getElementById("db-up").onclick = () => data.parent && this.loadDirBrowser(data.parent);
      document.getElementById("db-home").onclick = () => this.loadDirBrowser(data.home);
      for (const e of data.entries) {
        const row = document.createElement("div");
        row.className = "dir-item";
        row.innerHTML = `<span>📁</span><span>${e.name}</span>${e.is_pack_like ? '<span class="dir-pack-badge">PACK</span>' : ""}`;
        row.addEventListener("dblclick", () => this.loadDirBrowser(e.path));
        row.addEventListener("click", () => {
          document.getElementById("db-current").value = e.path;
        });
        list.appendChild(row);
      }
    } catch (err) {
      this.toast(`Browse error: ${err.message}`);
    }
  }

  // ---- Context Menu & File CRUD ----
  openContextMenu(x, y, node) {
    this.ctxNode = node;
    const menu = document.getElementById("ctx-menu");
    menu.style.left = `${Math.min(x, window.innerWidth - 170)}px`;
    menu.style.top = `${Math.min(y, window.innerHeight - 140)}px`;
    menu.classList.remove("hidden");
  }

  hideContextMenu() {
    document.getElementById("ctx-menu").classList.add("hidden");
  }

  async promptCreateFile(baseDir) {
    const ns = this.statusData?.meta?.namespace || "mypack";
    const suggested = baseDir === "datapack"
      ? `datapack/data/${ns}/function/new_fn.mcfunction`
      : baseDir === "resourcepack"
        ? `resourcepack/assets/${ns}/items/new_item.json`
        : `${baseDir}/new_file.mcfunction`;
    const path = prompt("New file path:", suggested);
    if (!path || !path.trim()) return;
    try {
      const starter = path.endsWith(".json") ? "{\n  \n}\n" : "# New .mcfunction\n";
      await this.bridge.createFile(path.trim(), starter);
      await this.refreshAll();
      await this.openFile(path.trim());
      this.toast(`Created ${path.trim()}`);
    } catch (err) {
      this.toast(`Create failed: ${err.message}`);
    }
  }

  async promptCreateFolder(baseDir) {
    const path = prompt("New folder path:", `${baseDir}/new_folder`);
    if (!path || !path.trim()) return;
    try {
      await this.bridge.createFolder(path.trim());
      await this.refreshAll();
      this.toast(`Created folder ${path.trim()}`);
    } catch (err) {
      this.toast(`Create folder failed: ${err.message}`);
    }
  }

  // ---- Quick Open ----
  openQuickOpen() {
    this.showModal("modal-quick-open");
    const inp = document.getElementById("qo-input");
    inp.value = "";
    this.renderQuickOpen("");
    setTimeout(() => inp.focus(), 20);
  }

  renderQuickOpen(query) {
    const q = query.trim().toLowerCase();
    const res = document.getElementById("qo-results");
    res.innerHTML = "";
    const matches = (this.treeData.all_files || [])
      .filter((f) => !q || f.toLowerCase().includes(q))
      .slice(0, 30);
    matches.forEach((f, idx) => {
      const item = document.createElement("div");
      item.className = `qo-item${idx === 0 ? " active" : ""}`;
      item.textContent = f;
      item.addEventListener("click", () => {
        this.closeModals();
        this.openFile(f);
      });
      res.appendChild(item);
    });
  }

  // ---- v0.7.0: Inline Split Code Drawer, Eject, Command Palette & Project Search ----
  async openSplitCode(path) {
    try {
      const data = await this.bridge.readFile(path);
      this._splitPath = data.path;
      this._splitSaved = data.content ?? "";
      const drawer = document.getElementById("split-code-drawer");
      const ta = document.getElementById("split-drawer-textarea");
      document.getElementById("split-drawer-path").textContent = data.path;
      document.getElementById("split-drawer-dirty").classList.add("hidden");
      ta.value = this._splitSaved;
      drawer.classList.remove("hidden");
      setTimeout(() => ta.focus(), 20);
    } catch (err) {
      this.toast(`Open hook failed: ${err.message}`);
    }
  }

  closeSplitCode() {
    const drawer = document.getElementById("split-code-drawer");
    if (drawer) drawer.classList.add("hidden");
    this._splitPath = null;
  }

  async saveSplitCode() {
    if (!this._splitPath) return;
    const ta = document.getElementById("split-drawer-textarea");
    try {
      await this.bridge.writeFile(this._splitPath, ta.value);
      this._splitSaved = ta.value;
      document.getElementById("split-drawer-dirty").classList.add("hidden");
      if (this.tabs.has(this._splitPath)) {
        const tab = this.tabs.get(this._splitPath);
        tab.content = ta.value;
        tab.savedContent = ta.value;
      }
      await this.refreshAll();
      this.toast(`Saved ${this._splitPath.split("/").pop()}`);
    } catch (err) {
      this.toast(`Save error: ${err.message}`);
    }
  }

  async ejectAssetToCode(kind, id) {
    if (!confirm(`Eject ${kind} '${id}' to raw user-owned code?\n\nPackFlux will copy its generated files into your user folders and stop managing it from the studio.`)) {
      return false;
    }
    try {
      const res = await this.bridge.ejectAsset(kind, id);
      await this.refreshAll();
      this.closeSplitCode();
      if (res.entry_file) {
        await this.openFile(res.entry_file);
      }
      this.toast(`Ejected ${kind} '${id}' (${res.files.length} raw files now user-owned)`);
      return true;
    } catch (err) {
      this.toast(`Eject error: ${err.message}`);
      return false;
    }
  }

  _getCommands() {
    const ns = this.statusData?.meta?.namespace || "mypack";
    return [
      { label: "View: Code Editor (.mcfunction IDE)", kbd: "Tab", run: () => this.setActiveView("code") },
      { label: "View: Event Listener Studio", kbd: "Tab", run: () => this.setActiveView("events") },
      { label: "View: Custom Item Studio", kbd: "Tab", run: () => this.setActiveView("items") },
      { label: "View: Custom Block Studio", kbd: "Tab", run: () => this.setActiveView("blocks") },
      { label: "View: Custom Entity Studio", kbd: "Tab", run: () => this.setActiveView("entities") },
      { label: "View: 3D Models & Keyframe Animations", kbd: "Tab", run: () => this.setActiveView("models") },
      { label: "Search Across Project", kbd: "Ctrl+Shift+F", run: () => this.openProjectSearch() },
      { label: "Quick Open File", kbd: "Ctrl+P", run: () => this.openQuickOpen() },
      { label: "Sync _mcide Plumbing", kbd: "", run: () => document.getElementById("btn-sync-plumbing").click() },
      { label: "Scan Whole Project (Diagnostics)", kbd: "", run: () => document.getElementById("btn-scan-project").click() },
      { label: "Export: Datapack ZIP (format 94)", kbd: "", run: () => this.bridge.downloadExport("datapack") },
      { label: "Export: Resourcepack ZIP (format 75)", kbd: "", run: () => this.bridge.downloadExport("resourcepack") },
      { label: "Export: Combined Bundle ZIP", kbd: "", run: () => this.bridge.downloadExport("bundle") },
      { label: "Toggle Column: Pack Explorer", kbd: "", run: () => document.querySelector('.col-toggle[data-col-toggle="explorer"]')?.click() },
      { label: "Toggle Column: Studio List", kbd: "", run: () => document.querySelector('.col-toggle[data-col-toggle="studio-list"]')?.click() },
      { label: "Toggle Column: Generated Preview", kbd: "", run: () => document.querySelector('.col-toggle[data-col-toggle="studio-preview"]')?.click() },
      {
        label: "Snippet: Insert 1.21.11 /give Custom Item",
        kbd: "Snippet",
        run: () => this._insertSnippet(`give @s minecraft:netherite_sword[minecraft:item_name={text:"Custom Blade",color:"aqua",italic:false},minecraft:custom_data={${ns}:{id:"blade"}}]\n`),
      },
      {
        label: "Snippet: Insert execute as/at Entity Loop",
        kbd: "Snippet",
        run: () => this._insertSnippet(`execute as @e[tag=${ns}.target] at @s run particle minecraft:electric_spark ~ ~1 ~ 0.3 0.3 0.3 0.05 8\n`),
      },
      {
        label: "Snippet: Insert 1.21.11 item_display Summon",
        kbd: "Snippet",
        run: () => this._insertSnippet(`summon minecraft:item_display ~ ~1 ~ {billboard:"fixed",transformation:{left_rotation:[0f,0f,0f,1f],right_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],scale:[1f,1f,1f]},item:{id:"minecraft:paper",count:1,components:{"minecraft:item_model":"${ns}:my_model"}}}\n`),
      },
    ];
  }

  _insertSnippet(text) {
    this.setActiveView("code");
    const ta = this.editor?.ta;
    if (!ta) return;
    const pos = ta.selectionStart || 0;
    const next = ta.value.slice(0, pos) + text + ta.value.slice(ta.selectionEnd || pos);
    ta.value = next;
    ta.selectionStart = ta.selectionEnd = pos + text.length;
    ta.dispatchEvent(new Event("input", { bubbles: true }));
    ta.focus();
    this.toast("Inserted 1.21.11 snippet");
  }

  openCommandPalette() {
    this.showModal("modal-cmd-palette");
    const inp = document.getElementById("cp-input");
    inp.value = "";
    this.renderCommandPalette("");
    setTimeout(() => inp.focus(), 20);
  }

  renderCommandPalette(query) {
    const q = query.trim().toLowerCase();
    const res = document.getElementById("cp-results");
    res.innerHTML = "";
    const cmds = this._getCommands().filter((c) => !q || c.label.toLowerCase().includes(q));
    cmds.forEach((c, idx) => {
      const el = document.createElement("div");
      el.className = `cp-item${idx === 0 ? " active" : ""}`;
      el.innerHTML = `<span>${c.label}</span>${c.kbd ? `<span class="cp-kbd">${c.kbd}</span>` : ""}`;
      el.onclick = () => {
        this.closeModals();
        c.run();
      };
      res.appendChild(el);
    });
  }

  openProjectSearch() {
    this.showModal("modal-search");
    const inp = document.getElementById("ps-input");
    setTimeout(() => { inp.focus(); inp.select(); }, 20);
  }

  async runProjectSearch() {
    const q = document.getElementById("ps-input").value.trim();
    const cs = document.getElementById("ps-case").checked;
    const meta = document.getElementById("ps-meta");
    const res = document.getElementById("ps-results");
    if (!q) {
      meta.textContent = "Enter a query to search.";
      res.innerHTML = "";
      return;
    }
    try {
      const data = await this.bridge.searchProject(q, cs);
      meta.textContent = `${data.total} match${data.total === 1 ? "" : "es"} for "${data.query}"`;
      res.innerHTML = "";
      for (const m of data.matches || []) {
        const el = document.createElement("div");
        el.className = "ps-item";
        el.innerHTML = `
          <div class="ps-item-top">
            <span>${m.path}:${m.line}</span>
            ${m.generated ? '<span class="gen-badge">GEN</span>' : ""}
          </div>
          <div class="ps-item-prev"></div>
        `;
        el.querySelector(".ps-item-prev").textContent = m.preview;
        el.onclick = async () => {
          this.closeModals();
          await this.openFile(m.path);
          if (this.editor && typeof this.editor.goToLine === "function") {
            this.editor.goToLine(m.line);
          }
        };
        res.appendChild(el);
      }
    } catch (err) {
      meta.textContent = `Search error: ${err.message}`;
    }
  }

  bindUI() {
    // Rail navigation
    document.querySelectorAll(".rail-btn").forEach((btn) => {
      btn.addEventListener("click", () => this.setActiveView(btn.dataset.view));
    });

    // Global shortcuts
    window.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "p") {
        e.preventDefault();
        this.openCommandPalette();
      } else if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "f") {
        e.preventDefault();
        this.openProjectSearch();
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "p") {
        e.preventDefault();
        this.openQuickOpen();
      } else if (e.key === "Escape") {
        this.closeModals();
        this.hideContextMenu();
      }
    });

    // Topbar Command Palette & Project Search buttons
    document.getElementById("btn-cmd-palette").onclick = () => this.openCommandPalette();
    document.getElementById("btn-proj-search").onclick = () => this.openProjectSearch();

    // Command Palette input
    const cpInp = document.getElementById("cp-input");
    cpInp.oninput = () => this.renderCommandPalette(cpInp.value);
    cpInp.onkeydown = (e) => {
      if (e.key === "Enter") {
        const first = document.querySelector("#cp-results .cp-item");
        if (first) first.click();
      }
    };

    // Project Search input
    const psInp = document.getElementById("ps-input");
    document.getElementById("ps-go").onclick = () => this.runProjectSearch();
    psInp.onkeydown = (e) => { if (e.key === "Enter") this.runProjectSearch(); };

    // Split Code Drawer bindings
    const splitTa = document.getElementById("split-drawer-textarea");
    splitTa.oninput = () => {
      const dirty = splitTa.value !== (this._splitSaved ?? "");
      document.getElementById("split-drawer-dirty").classList.toggle("hidden", !dirty);
    };
    splitTa.onkeydown = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        this.saveSplitCode();
      }
    };
    document.getElementById("split-drawer-save").onclick = () => this.saveSplitCode();
    document.getElementById("split-drawer-close").onclick = () => this.closeSplitCode();
    document.getElementById("split-drawer-popout").onclick = async () => {
      const p = this._splitPath;
      if (!p) return;
      if (splitTa.value !== (this._splitSaved ?? "")) await this.saveSplitCode();
      this.closeSplitCode();
      await this.openFile(p);
    };

    document.addEventListener("click", (e) => {
      if (!e.target.closest(".dropdown")) {
        document.getElementById("export-dropdown").classList.add("hidden");
      }
      if (!e.target.closest("#ctx-menu")) {
        this.hideContextMenu();
      }
    });

    // Export dropdown
    document.getElementById("btn-export-menu").onclick = () => {
      document.getElementById("export-dropdown").classList.toggle("hidden");
    };
    document.querySelectorAll("#export-dropdown button").forEach((b) => {
      b.onclick = async () => {
        document.getElementById("export-dropdown").classList.add("hidden");
        await this.bridge.downloadExport(b.dataset.export);
        this.toast(`Exported ${b.dataset.export} ZIP`);
      };
    });

    // Toolbar buttons
    document.getElementById("btn-new-project").onclick = () => this.showModal("modal-new-project");
    document.getElementById("btn-open-folder").onclick = () => this.showModal("modal-open-folder");
    document.getElementById("btn-upload-zip").onclick = () => this.showModal("modal-upload-zip");
    document.getElementById("btn-sync-plumbing").onclick = async () => {
      const res = await this.bridge.syncPlumbing();
      await this.refreshAll();
      this.toast(`Synced ${res.written.length} _mcide plumbing files`);
    };

    // Explorer controls
    document.getElementById("btn-quick-open").onclick = () => this.openQuickOpen();
    document.getElementById("btn-refresh-tree").onclick = async () => {
      await this.bridge.reindex();
      await this.refreshAll();
      this.toast("Workspace refreshed & re-indexed");
    };
    document.querySelectorAll("[data-new-file]").forEach((b) => {
      b.onclick = () => this.promptCreateFile(b.dataset.newFile);
    });
    document.querySelectorAll("[data-new-folder]").forEach((b) => {
      b.onclick = () => this.promptCreateFolder(b.dataset.newFolder);
    });
    document.querySelectorAll("[data-toggle]").forEach((b) => {
      b.onclick = () => {
        const target = document.getElementById(`tree-${b.dataset.toggle}`);
        const collapsed = target.classList.toggle("hidden");
        b.textContent = collapsed ? "▸" : "▾";
      };
    });

    // Editor toolbar
    document.getElementById("btn-save-file").onclick = () => this.saveActiveTab();
    document.getElementById("btn-goto-def").onclick = () => this.editor.triggerGoToDefinition();

    // Problems panel
    document.getElementById("btn-toggle-problems").onclick = () => {
      document.getElementById("problems-panel").classList.toggle("collapsed");
    };
    document.getElementById("btn-scan-project").onclick = async () => {
      const res = await this.bridge.diagnoseProject();
      this.renderProblems(res.diagnostics || []);
      document.getElementById("problems-panel").classList.remove("collapsed");
      this.toast(`Project scan complete (${(res.diagnostics || []).length} issues)`);
    };

    // Modal close buttons
    document.querySelectorAll(".modal-close").forEach((b) => {
      b.onclick = () => this.closeModals();
    });

    // Directory browser triggers
    document.querySelectorAll("[data-browse-target]").forEach((b) => {
      b.onclick = () => {
        const parentModal = b.closest(".modal").id;
        this.openDirBrowser(b.dataset.browseTarget, parentModal);
      };
    });
    document.getElementById("db-go").onclick = () => {
      this.loadDirBrowser(document.getElementById("db-current").value.trim());
    };
    document.getElementById("db-close").onclick = document.getElementById("db-cancel").onclick = () => {
      if (this.dirBrowseReturnModal) this.showModal(this.dirBrowseReturnModal);
      else this.closeModals();
    };
    document.getElementById("db-select").onclick = () => {
      if (this.dirBrowseTargetInput) {
        document.getElementById(this.dirBrowseTargetInput).value = document.getElementById("db-current").value;
      }
      if (this.dirBrowseReturnModal) this.showModal(this.dirBrowseReturnModal);
      else this.closeModals();
    };

    // New Project submit
    document.getElementById("np-submit").onclick = async () => {
      try {
        await this.bridge.newProject({
          name: document.getElementById("np-name").value.trim() || "My Pack",
          namespace: document.getElementById("np-namespace").value.trim() || "mypack",
          description: document.getElementById("np-desc").value.trim(),
          directory: document.getElementById("np-dir").value.trim() || null,
        });
        this.tabs.clear();
        this.activeTab = null;
        this.tree._initializedExpand = false;
        this.closeModals();
        await this.refreshAll();
        const first = (this.treeData.all_files || []).find(
          (f) => f.endsWith("/load.mcfunction") && !f.includes("/_mcide/")
        );
        if (first) await this.openFile(first);
        this.toast("Created 1.21.11 project!");
      } catch (err) {
        this.toast(`Create error: ${err.message}`);
      }
    };

    // Open Live Folder submit
    document.getElementById("of-submit").onclick = async () => {
      try {
        await this.bridge.openProject({
          project_dir: document.getElementById("of-project").value.trim() || null,
          datapack_dir: document.getElementById("of-dp").value.trim() || null,
          resourcepack_dir: document.getElementById("of-rp").value.trim() || null,
        });
        this.tabs.clear();
        this.activeTab = null;
        this.tree._initializedExpand = false;
        this.closeModals();
        await this.refreshAll();
        this.renderTabs();
        this.renderActiveTab();
        this.toast("Opened live folder!");
      } catch (err) {
        this.toast(`Open error: ${err.message}`);
      }
    };

    // Upload ZIP dropzone
    const dz = document.getElementById("zip-dropzone");
    const zipInp = document.getElementById("zip-file-input");
    const setZip = (file) => {
      this.pendingZipFile = file;
      document.getElementById("zip-drop-label").textContent = `Selected: ${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
    };
    zipInp.onchange = () => { if (zipInp.files[0]) setZip(zipInp.files[0]); };
    dz.addEventListener("dragover", (e) => { e.preventDefault(); dz.classList.add("dragover"); });
    dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
    dz.addEventListener("drop", (e) => {
      e.preventDefault();
      dz.classList.remove("dragover");
      if (e.dataTransfer.files[0]) setZip(e.dataTransfer.files[0]);
    });

    document.getElementById("zip-submit").onclick = async () => {
      if (!this.pendingZipFile) {
        this.toast("Choose a .zip file first");
        return;
      }
      try {
        const buf = await this.pendingZipFile.arrayBuffer();
        const bytes = new Uint8Array(buf);
        let bin = "";
        for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
        const b64 = btoa(bin);
        const target = document.getElementById("zip-target").value;
        const clear = document.getElementById("zip-clear").checked;
        const res = await this.bridge.importZip(b64, target, clear);
        this.tabs.clear();
        this.activeTab = null;
        this.tree._initializedExpand = false;
        this.closeModals();
        await this.refreshAll();
        this.renderTabs();
        this.renderActiveTab();
        this.toast(`Imported ${res.count} files (${res.detected} → ${res.target})`);
      } catch (err) {
        this.toast(`Import error: ${err.message}`);
      }
    };

    // Quick Open input
    const qoInp = document.getElementById("qo-input");
    qoInp.oninput = () => this.renderQuickOpen(qoInp.value);
    qoInp.onkeydown = (e) => {
      if (e.key === "Enter") {
        const first = document.querySelector("#qo-results .qo-item");
        if (first) first.click();
      }
    };

    // Context menu actions
    document.querySelectorAll("#ctx-menu button").forEach((btn) => {
      btn.onclick = async () => {
        const node = this.ctxNode;
        this.hideContextMenu();
        if (!node) return;
        const dir = node.type === "dir" ? node.path : node.path.split("/").slice(0, -1).join("/");
        if (btn.dataset.ctx === "new-file") {
          await this.promptCreateFile(dir);
        } else if (btn.dataset.ctx === "new-folder") {
          await this.promptCreateFolder(dir);
        } else if (btn.dataset.ctx === "rename") {
          const next = prompt("Rename to:", node.path);
          if (!next || next === node.path) return;
          try {
            await this.bridge.renamePath(node.path, next.trim());
            if (this.tabs.has(node.path)) this.closeTab(node.path);
            await this.refreshAll();
            this.toast("Renamed");
          } catch (err) {
            this.toast(`Rename error: ${err.message}`);
          }
        } else if (btn.dataset.ctx === "delete") {
          if (!confirm(`Delete ${node.path}?`)) return;
          try {
            await this.bridge.deletePath(node.path);
            if (this.tabs.has(node.path)) this.closeTab(node.path);
            await this.refreshAll();
            this.toast(`Deleted ${node.name}`);
          } catch (err) {
            this.toast(`Delete error: ${err.message}`);
          }
        }
      };
    });
  }
}

const app = new PackForgeApp();
app.start().catch((err) => {
  console.error("PackFlux boot error:", err);
  const el = document.getElementById("pyodide-status");
  if (el) el.textContent = `Boot failed: ${err.message}`;
});
