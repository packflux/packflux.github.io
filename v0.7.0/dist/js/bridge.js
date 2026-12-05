/**
 * PackFlux API Bridge
 * Runs seamlessly against either:
 *  1) Local Python desktop server (Windows & Linux via `python run.py`)
 *  2) In-browser Pyodide runtime (`ui/browser.html`) loading the exact same `core/*.py`
 */

const CORE_PY_FILES = [
  "__init__.py",
  "constants.py",
  "vfs.py",
  "pack_io.py",
  "project.py",
  "mc121_data.py",
  "nbt_schemas.py",
  "events.py",
  "items.py",
  "blocks.py",
  "models_anim.py",
  "entities.py",
  "indexer.py",
  "mcfunction_lang.py",
  "api.py",
];

class DesktopBridge {
  constructor() {
    this.mode = "desktop";
    this.supportsHostBrowse = true;
  }

  async init() {
    return true;
  }

  async _get(url) {
    const res = await fetch(url);
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  async _post(url, body) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  status() { return this._get("/api/status"); }
  getTree() { return this._get("/api/tree"); }
  readFile(path) { return this._get(`/api/file?path=${encodeURIComponent(path)}`); }
  writeFile(path, content, is_base64 = false) { return this._post("/api/file/write", { path, content, is_base64 }); }
  createFile(path, content = "") { return this._post("/api/file/create", { path, content }); }
  createFolder(path) { return this._post("/api/folder/create", { path }); }
  renamePath(old_path, new_path) { return this._post("/api/file/rename", { old_path, new_path }); }
  deletePath(path) { return this._post("/api/file/delete", { path }); }
  complete(path, text, line, col) { return this._post("/api/complete", { path, text, line, col }); }
  definition(path, text, line, col) { return this._post("/api/definition", { path, text, line, col }); }
  diagnose(path, text) { return this._post("/api/diagnose", { path, text }); }
  diagnoseProject() { return this._get("/api/diagnose/project"); }
  syncPlumbing() { return this._post("/api/project/sync", {}); }
  reindex() { return this._post("/api/project/reindex", {}); }
  newProject(opts) { return this._post("/api/project/new", opts); }
  openProject(opts) { return this._post("/api/project/open", opts); }
  importZip(base64, target = "auto", clear_target = false) {
    return this._post("/api/import/zip", { base64, target, clear_target });
  }
  browseDir(dir) {
    const q = dir ? `?dir=${encodeURIComponent(dir)}` : "";
    return this._get(`/api/fs/browse${q}`);
  }
  listEvents() { return this._get("/api/events"); }
  saveEvent(event) { return this._post("/api/events/save", event); }
  deleteEvent(id) { return this._post("/api/events/delete", { id }); }
  previewEvent(event) { return this._post("/api/events/preview", event); }
  listItems() { return this._get("/api/items"); }
  saveItem(item) { return this._post("/api/items/save", item); }
  deleteItem(id) { return this._post("/api/items/delete", { id }); }
  previewItem(item) { return this._post("/api/items/preview", item); }
  uploadItemTexture(name, base64) { return this._post("/api/items/texture", { name, base64 }); }
  generatePlaceholderTexture(name, color = "") { return this._post("/api/items/texture/placeholder", { name, color }); }
  listEntities() { return this._get("/api/entities"); }
  saveEntity(entity) { return this._post("/api/entities/save", entity); }
  deleteEntity(id) { return this._post("/api/entities/delete", { id }); }
  previewEntity(entity) { return this._post("/api/entities/preview", entity); }
  listModels() { return this._get("/api/models"); }
  getModelPreset(id) { return this._get(`/api/models/preset?id=${encodeURIComponent(id)}`); }
  saveModel(model) { return this._post("/api/models/save", model); }
  deleteModel(id) { return this._post("/api/models/delete", { id }); }
  previewModel(model) { return this._post("/api/models/preview", model); }
  regenerateModelAtlas(id, palette) { return this._post("/api/models/atlas", { id, palette }); }
  listBlocks() { return this._get("/api/blocks"); }
  saveBlock(block) { return this._post("/api/blocks/save", block); }
  deleteBlock(id) { return this._post("/api/blocks/delete", { id }); }
  previewBlock(block) { return this._post("/api/blocks/preview", block); }
  uploadBlockTexture(name, base64) { return this._post("/api/blocks/texture", { name, base64 }); }
  generateBlockTexture(id, pattern, base_color, accent_color) {
    return this._post("/api/blocks/texture/generate", { id, pattern, base_color, accent_color });
  }
  searchProject(query, case_sensitive = false) { return this._post("/api/search", { query, case_sensitive }); }
  ejectAsset(kind, id) { return this._post("/api/eject", { kind, id }); }

  async downloadExport(kind) {
    const a = document.createElement("a");
    a.href = `/api/export?kind=${encodeURIComponent(kind)}`;
    a.download = "";
    document.body.appendChild(a);
    a.click();
    a.remove();
  }
}

class PyodideBridge {
  constructor() {
    this.mode = "pyodide";
    this.supportsHostBrowse = false;
    this.pyodide = null;
  }

  async init() {
    const statusEl = document.getElementById("pyodide-status");
    if (statusEl) statusEl.textContent = "Booting Pyodide Python 3 runtime…";
    this.pyodide = await window.loadPyodide();

    if (statusEl) statusEl.textContent = "Loading PackFlux Python core modules…";
    this.pyodide.FS.mkdirTree("/packforge/core");
    for (const file of CORE_PY_FILES) {
      const resp = await fetch(`py/core/${file}`);
      if (!resp.ok) throw new Error(`Failed to fetch py/core/${file}`);
      const src = await resp.text();
      this.pyodide.FS.writeFile(`/packforge/core/${file}`, src);
    }

    await this.pyodide.runPythonAsync(`
import sys, json
if "/packforge" not in sys.path:
    sys.path.insert(0, "/packforge")
from core.api import PackForgeEngine
_ENGINE = PackForgeEngine()

def _pf_call(method, args_json):
    args = json.loads(args_json)
    fn = getattr(_ENGINE, method)
    res = fn(**args)
    return json.dumps(res, ensure_ascii=False)
`);
    const loader = document.getElementById("pyodide-loader");
    if (loader) loader.classList.add("hidden");
    return true;
  }

  async _call(method, args = {}) {
    const fn = this.pyodide.globals.get("_pf_call");
    const out = fn(method, JSON.stringify(args));
    return JSON.parse(out);
  }

  status() { return this._call("status"); }
  getTree() { return this._call("get_tree"); }
  readFile(path) { return this._call("read_file", { path }); }
  writeFile(path, content, is_base64 = false) { return this._call("write_file", { path, content, is_base64 }); }
  createFile(path, content = "") { return this._call("create_file", { path, content }); }
  createFolder(path) { return this._call("create_folder", { path }); }
  renamePath(old_path, new_path) { return this._call("rename_path", { old_path, new_path }); }
  deletePath(path) { return this._call("delete_path", { path }); }
  complete(path, text, line, col) { return this._call("complete", { path, text, line, col }); }
  definition(path, text, line, col) { return this._call("definition", { path, text, line, col }); }
  diagnose(path, text) { return this._call("diagnose", { path, text }); }
  diagnoseProject() { return this._call("diagnose_project"); }
  syncPlumbing() { return this._call("sync_plumbing"); }
  reindex() { return this._call("reindex"); }
  newProject(opts) { return this._call("new_project", { name: opts.name, namespace: opts.namespace, description: opts.description || "" }); }
  openProject() { throw new Error("Direct OS paths require Desktop mode (run `python run.py`). Use Upload ZIP in browser mode."); }
  importZip(base64, target = "auto", clear_target = false) {
    return this._call("import_zip_b64", { zip_b64: base64, target, clear_target });
  }
  listEvents() { return this._call("list_events"); }
  saveEvent(event) { return this._call("save_event", { event }); }
  deleteEvent(id) { return this._call("delete_event", { event_id: id }); }
  previewEvent(event) { return this._call("preview_event", { event }); }
  listItems() { return this._call("list_items"); }
  saveItem(item) { return this._call("save_item", { item }); }
  deleteItem(id) { return this._call("delete_item", { item_id: id }); }
  previewItem(item) { return this._call("preview_item", { item }); }
  uploadItemTexture(name, base64) { return this._call("upload_item_texture", { name, base64_png: base64 }); }
  generatePlaceholderTexture(name, color = "") { return this._call("generate_placeholder_texture", { name, accent_hex: color }); }
  listEntities() { return this._call("list_entities"); }
  saveEntity(entity) { return this._call("save_entity", { entity }); }
  deleteEntity(id) { return this._call("delete_entity", { entity_id: id }); }
  previewEntity(entity) { return this._call("preview_entity", { entity }); }
  listModels() { return this._call("list_models"); }
  getModelPreset(id) { return this._call("get_model_preset", { preset_id: id }); }
  saveModel(model) { return this._call("save_model", { model }); }
  deleteModel(id) { return this._call("delete_model", { model_id: id }); }
  previewModel(model) { return this._call("preview_model", { model }); }
  regenerateModelAtlas(id, palette) { return this._call("regenerate_model_atlas", { model_id: id, palette }); }
  listBlocks() { return this._call("list_blocks"); }
  saveBlock(block) { return this._call("save_block", { block }); }
  deleteBlock(id) { return this._call("delete_block", { block_id: id }); }
  previewBlock(block) { return this._call("preview_block", { block }); }
  uploadBlockTexture(name, base64) { return this._call("upload_block_texture", { name, base64_png: base64 }); }
  generateBlockTexture(id, pattern, base_color, accent_color) {
    return this._call("generate_block_texture", { block_id: id, pattern, base_color, accent_color });
  }
  searchProject(query, case_sensitive = false) { return this._call("search_project", { query, case_sensitive }); }
  ejectAsset(kind, id) { return this._call("eject_asset", { kind, asset_id: id }); }

  async downloadExport(kind) {
    const res = await this._call("export_zip_b64", { kind });
    const bin = atob(res.base64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    const blob = new Blob([bytes], { type: "application/zip" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = res.filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}

export function createBridge() {
  return window.PACKFLUX_MODE === "pyodide" ? new PyodideBridge() : new DesktopBridge();
}
