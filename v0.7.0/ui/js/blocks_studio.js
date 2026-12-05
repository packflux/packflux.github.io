/**
 * PackFlux v0.6.0 — Custom Block Studio
 * Visual 1.21.11 custom block builder: procedural/uploaded 16x16 textures, backing block physics,
 * Survival drop loot table, interactive hitbox, and lifecycle .mcfunction hooks.
 */

const MC_COLOR_CSS = {
  white: "#f8fafc",
  gray: "#94a3b8",
  dark_gray: "#64748b",
  black: "#334155",
  gold: "#fbbf24",
  yellow: "#fde047",
  green: "#4ade80",
  dark_green: "#22c55e",
  aqua: "#38bdf8",
  dark_aqua: "#06b6d4",
  blue: "#60a5fa",
  dark_blue: "#3b82f6",
  light_purple: "#e879f9",
  dark_purple: "#a855f7",
  red: "#f87171",
  dark_red: "#ef4444",
};

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export class BlocksStudio {
  constructor(bridge, callbacks) {
    this.bridge = bridge;
    this.cb = callbacks;
    this.root = null;
    this.namespace = "mypack";
    this.schema = null;
    this.blocks = [];
    this.selectedId = null;
    this.draft = null;
    this.previewTimer = null;
    this.texCache = new Map();
  }

  async open() {
    this.root = document.getElementById("view-blocks");
    await this.refresh();
  }

  async refresh(keepSelectedId = null) {
    const data = await this.bridge.listBlocks();
    this.namespace = data.namespace || "mypack";
    this.schema = data.schema || {};
    this.blocks = data.blocks || [];

    const want = keepSelectedId ?? this.selectedId;
    if (want && this.blocks.some((b) => b.id === want)) {
      this.selectedId = want;
      this.draft = structuredClone(this.blocks.find((b) => b.id === want));
    } else if (this.blocks.length && this.selectedId !== "__new__") {
      this.selectedId = this.blocks[0].id;
      this.draft = structuredClone(this.blocks[0]);
    } else if (!this.blocks.length && !this.draft) {
      this.selectedId = null;
      this.draft = null;
    }

    await this._loadTexturePreview();
    this.render();
  }

  async _loadTexturePreview() {
    if (!this.draft?.texture || !this.draft.texture.includes(":")) return;
    const [ns, rel] = this.draft.texture.split(":", 2);
    const path = `resourcepack/assets/${ns}/textures/${rel}.png`;
    try {
      const f = await this.bridge.readFile(path);
      if (f.base64) this.texCache.set(this.draft.texture, `data:image/png;base64,${f.base64}`);
    } catch {
      this.texCache.delete(this.draft.texture);
    }
  }

  _makeDefaultDraft() {
    const n = this.blocks.length + 1;
    const id = `arcane_block_${n}`;
    return {
      id,
      name: `Arcane Block ${n}`,
      name_color: "aqua",
      name_bold: false,
      rarity: "uncommon",
      lore: ["Custom 1.21.11 Block"],
      backing_block: "minecraft:stone",
      drop_self: true,
      interactive: false,
      bright: false,
      place_sound: "minecraft:block.stone.place",
      break_sound: "minecraft:block.stone.break",
      pattern: "runes",
      base_color: "#263044",
      accent_color: "#38bdf8",
      texture: `${this.namespace}:block/${id}`,
      listeners: [
        { hook: "on_place", enabled: true, cooldown_ticks: 0, handler: `${this.namespace}:blocks/${id}/on_place` },
      ],
    };
  }

  render() {
    if (!this.root) return;
    if (!this.root.querySelector(".studio-layout")) {
      this.root.innerHTML = `
        <div class="studio-layout">
          <div class="studio-list-pane">
            <div class="studio-pane-header">
              <span>CUSTOM BLOCKS</span>
              <button class="btn btn-xs btn-primary" id="bk-btn-new">+ New Block</button>
            </div>
            <div class="studio-list" id="bk-list"></div>
          </div>
          <div class="studio-form-pane" id="bk-form-pane"></div>
          <div class="studio-preview-pane">
            <div class="studio-pane-header">
              <span>GENERATED DP + RP FILES</span>
              <span class="badge-mini">1.21.11 Vanilla</span>
            </div>
            <div class="studio-preview-body" id="bk-preview-body"></div>
          </div>
        </div>
      `;
      this.root.querySelector("#bk-btn-new").onclick = () => {
        this.selectedId = "__new__";
        this.draft = this._makeDefaultDraft();
        this.render();
      };
    }
    this._renderList();
    this._renderEditor();
  }

  _renderList() {
    const el = this.root.querySelector("#bk-list");
    if (!el) return;
    el.innerHTML = "";

    if (!this.blocks.length && this.selectedId !== "__new__") {
      el.innerHTML = `
        <div class="studio-empty-list">
          <p>No custom blocks yet.</p>
          <p class="hint">Click <strong>+ New Block</strong> to create a placeable, Survival-mineable 1.21.11 custom block with custom textures and <code>.mcfunction</code> hooks.</p>
        </div>
      `;
      return;
    }

    if (this.selectedId === "__new__" && this.draft) {
      const card = document.createElement("div");
      card.className = "ev-card selected is-draft";
      card.innerHTML = `
        <div class="ev-card-top">
          <span class="ev-card-name">${esc(this.draft.name || "New Block")}</span>
          <span class="mech-pill mech-draft">NEW</span>
        </div>
        <div class="ev-card-sub">${esc(this.draft.backing_block)}</div>
      `;
      el.appendChild(card);
    }

    for (const blk of this.blocks) {
      const col = MC_COLOR_CSS[blk.name_color] || "#e4eaf5";
      const hCount = (blk.listeners || []).length;
      const card = document.createElement("div");
      card.className = `ev-card${blk.id === this.selectedId ? " selected" : ""}`;
      card.innerHTML = `
        <div class="ev-card-top">
          <span class="ev-card-name" style="color:${col}">${esc(blk.name)}</span>
          <div style="display:flex;gap:4px">
            ${hCount ? `<span class="mech-pill mech-adv">${hCount} ⚡</span>` : ""}
            <span class="mech-pill mech-score">${blk.interactive ? "INT" : "BLK"}</span>
          </div>
        </div>
        <div class="ev-card-sub">${esc(blk.id)} · ${esc(blk.backing_block.replace("minecraft:", ""))}</div>
      `;
      card.onclick = async () => {
        this.selectedId = blk.id;
        this.draft = structuredClone(blk);
        await this._loadTexturePreview();
        this.render();
      };
      el.appendChild(card);
    }
  }

  _renderEditor() {
    const pane = this.root.querySelector("#bk-form-pane");
    if (!pane) return;

    if (!this.draft) {
      pane.innerHTML = `
        <div class="empty-state">
          <div class="empty-card">
            <span class="badge badge-mc">v0.6.0</span>
            <h2 style="margin-top:10px">Custom Block Studio</h2>
            <p>Design 100% vanilla 1.21.11 custom blocks with procedural or uploaded 16×16 textures, Survival mining &amp; self-drops, interactive right-click/punch hitboxes, and <code>.mcfunction</code> lifecycle hooks.</p>
            <button class="btn btn-primary" id="bk-empty-create">+ Create First Custom Block</button>
          </div>
        </div>
      `;
      pane.querySelector("#bk-empty-create").onclick = () => {
        this.selectedId = "__new__";
        this.draft = this._makeDefaultDraft();
        this.render();
      };
      this.root.querySelector("#bk-preview-body").innerHTML =
        `<div class="problems-empty">Select or create a custom block to inspect generated files.</div>`;
      return;
    }

    const d = this.draft;
    const sc = this.schema || {};
    const isExisting = this.selectedId !== "__new__";
    const opts = (arr, cur) =>
      (arr || []).map((v) => `<option value="${esc(v)}"${v === cur ? " selected" : ""}>${esc(v)}</option>`).join("");
    const texSrc = this.texCache.get(d.texture);
    const texImg = texSrc
      ? `<img src="${texSrc}" alt="Block texture" />`
      : `<div class="it-tex-placeholder">16×16<br/>PNG</div>`;

    const hookOpts = (cur) =>
      (sc.hook_types || [])
        .map((h) => `<option value="${esc(h.id)}"${h.id === cur ? " selected" : ""}>${esc(h.label)}</option>`)
        .join("");

    const listenersHtml = (d.listeners || [])
      .map(
        (l, i) => `
        <div class="it-listener-card" data-l-idx="${i}">
          <div class="it-listener-top">
            <select class="it-l-hook bk-l-hook">${hookOpts(l.hook)}</select>
            <input type="number" min="0" class="it-l-cd bk-l-cd" value="${esc(l.cooldown_ticks || 0)}" title="Cooldown (ticks)" />
            ${isExisting ? `<button type="button" class="btn btn-xs bk-l-open">Code →</button>` : ""}
            <button type="button" class="icon-btn bk-l-del" title="Remove hook">✕</button>
          </div>
          <div class="it-listener-bottom">
            <input type="text" class="bk-l-handler" value="${esc(l.handler)}" placeholder="${esc(this.namespace)}:blocks/${esc(d.id)}/${esc(l.hook)}" />
          </div>
        </div>`
      )
      .join("");

    pane.innerHTML = `
      <div class="ev-form-scroll">
        <div class="ev-form-header">
          <div>
            <h2>${isExisting ? esc(d.name) : "New Custom Block"}</h2>
            <p class="hint">Give: <code>function ${esc(this.namespace)}:_mcide/blocks/give_${esc(d.id)}</code> · Place: <code>function ${esc(this.namespace)}:_mcide/blocks/place_${esc(d.id)}</code></p>
          </div>
        </div>

        <!-- 1. Identity & 16x16 Texture -->
        <div class="ev-section">
          <div class="ev-section-title"><span>BLOCK IDENTITY &amp; 16×16 TEXTURE</span></div>
          <div class="it-identity-top">
            <div class="it-tex-box">
              <div class="it-tex-stage">${texImg}</div>
              <label class="btn btn-xs it-upload-lbl">Upload PNG<input type="file" accept="image/png" id="bk-tex-file" hidden /></label>
              <button type="button" class="btn btn-xs" id="bk-tex-gen">Gen 16×16</button>
            </div>
            <div class="it-identity-fields">
              <div class="ev-grid-2">
                <label class="field"><span>Display Name</span><input type="text" id="bk-f-name" value="${esc(d.name)}" /></label>
                <label class="field"><span>Block ID (lowercase)</span><input type="text" id="bk-f-id" value="${esc(d.id)}" /></label>
              </div>
              <div class="ev-grid-3">
                <label class="field"><span>Pattern</span><select id="bk-f-pat">${opts(sc.patterns, d.pattern)}</select></label>
                <label class="field"><span>Base Color</span><input type="color" id="bk-f-bcol" value="${esc(d.base_color || "#263044")}" style="height:28px;padding:2px" /></label>
                <label class="field"><span>Accent Color</span><input type="color" id="bk-f-acol" value="${esc(d.accent_color || "#38bdf8")}" style="height:28px;padding:2px" /></label>
              </div>
              <div class="ev-grid-3">
                <label class="field"><span>Name Color</span><select id="bk-f-ncol">${opts(sc.text_colors, d.name_color)}</select></label>
                <label class="field"><span>Rarity</span><select id="bk-f-rar">${opts(sc.rarities, d.rarity)}</select></label>
                <label class="checkbox-field" style="align-self:end;padding-bottom:6px"><input type="checkbox" id="bk-f-bold"${d.name_bold ? " checked" : ""} /><span>Bold Name</span></label>
              </div>
              <label class="field"><span>Lore (one line per entry)</span><textarea id="bk-f-lore" rows="2" class="ev-json-box">${esc((d.lore || []).join("\n"))}</textarea></label>
            </div>
          </div>
        </div>

        <!-- 2. Physics, Backing Block & Sounds -->
        <div class="ev-section">
          <div class="ev-section-title"><span>PHYSICS, BACKING BLOCK &amp; SOUNDS</span></div>
          <label class="field">
            <span>Backing Vanilla Block (controls collision, mining speed &amp; tool)</span>
            <select id="bk-f-backing">
              ${(sc.backing_blocks || []).map((b) => `<option value="${esc(b.id)}"${b.id === d.backing_block ? " selected" : ""}>${esc(b.label)}</option>`).join("")}
            </select>
          </label>
          <div class="ev-grid-2">
            <label class="field"><span>Place Sound</span><input type="text" id="bk-f-psnd" list="bk-psnd-list" value="${esc(d.place_sound)}" /><datalist id="bk-psnd-list">${(sc.place_sounds || []).map((s) => `<option value="${esc(s)}"></option>`).join("")}</datalist></label>
            <label class="field"><span>Break Sound</span><input type="text" id="bk-f-bsnd" list="bk-bsnd-list" value="${esc(d.break_sound)}" /><datalist id="bk-bsnd-list">${(sc.break_sounds || []).map((s) => `<option value="${esc(s)}"></option>`).join("")}</datalist></label>
          </div>
          <div class="it-checks-row">
            <label class="checkbox-field"><input type="checkbox" id="bk-f-drop"${d.drop_self ? " checked" : ""} /><span>Drop Custom Block Item on Break</span></label>
            <label class="checkbox-field"><input type="checkbox" id="bk-f-int"${d.interactive ? " checked" : ""} /><span>Interactive Hitbox (enables Right-Click &amp; Punch hooks)</span></label>
            <label class="checkbox-field"><input type="checkbox" id="bk-f-bright"${d.bright ? " checked" : ""} /><span>Fullbright (15/15)</span></label>
          </div>
        </div>

        <!-- 3. Block Lifecycle Hooks -->
        <div class="ev-section">
          <div class="ev-section-title">
            <span>BLOCK LIFECYCLE HOOKS (.mcfunction)</span>
            <button type="button" class="btn btn-xs" id="bk-btn-add-hook">+ Add Hook</button>
          </div>
          ${(d.listeners || []).length
            ? `<div class="it-listeners-list">${listenersHtml}</div>`
            : `<p class="hint">Attach <code>on_place</code>, <code>on_break</code>, <code>on_tick</code>, <code>on_interact</code>, or <code>on_attack</code> hooks wired straight to your <code>.mcfunction</code> files.</p>`}
        </div>

        <div class="ev-actions-bar">
          <button class="btn btn-primary" id="bk-btn-save">Save &amp; Generate Block</button>
          ${isExisting ? `<button class="btn" id="bk-btn-open-give">Inspect Give</button>` : ""}
          ${isExisting ? `<button class="btn" id="bk-btn-eject" title="Convert to 100% user-owned raw .mcfunction files and stop studio management">Eject to Code</button>` : ""}
          ${isExisting ? `<button class="btn btn-danger" id="bk-btn-delete">Delete Block</button>` : ""}
        </div>
      </div>
    `;

    this._bindFormEvents(pane, isExisting);
    this._schedulePreview();
  }

  _collectDraft(pane) {
    const val = (sel, fb = "") => pane.querySelector(sel)?.value ?? fb;
    const chk = (sel, fb = false) => {
      const el = pane.querySelector(sel);
      return el ? !!el.checked : fb;
    };
    const d = this.draft;
    d.name = val("#bk-f-name", d.name);
    d.id = val("#bk-f-id", d.id).trim().toLowerCase().replace(/[^a-z0-9_]+/g, "_") || d.id;
    d.texture = `${this.namespace}:block/${d.id}`;
    d.pattern = val("#bk-f-pat", d.pattern);
    d.base_color = val("#bk-f-bcol", d.base_color);
    d.accent_color = val("#bk-f-acol", d.accent_color);
    d.name_color = val("#bk-f-ncol", d.name_color);
    d.rarity = val("#bk-f-rar", d.rarity);
    d.name_bold = chk("#bk-f-bold", d.name_bold);
    d.lore = val("#bk-f-lore", "").split("\n").map((s) => s.trim()).filter(Boolean);
    d.backing_block = val("#bk-f-backing", d.backing_block);
    d.place_sound = val("#bk-f-psnd", d.place_sound);
    d.break_sound = val("#bk-f-bsnd", d.break_sound);
    d.drop_self = chk("#bk-f-drop", d.drop_self);
    d.interactive = chk("#bk-f-int", d.interactive);
    d.bright = chk("#bk-f-bright", d.bright);

    pane.querySelectorAll(".it-listener-card").forEach((card) => {
      const idx = parseInt(card.dataset.lIdx, 10);
      if (d.listeners[idx]) {
        d.listeners[idx].hook = card.querySelector(".bk-l-hook").value;
        d.listeners[idx].cooldown_ticks = parseInt(card.querySelector(".bk-l-cd").value, 10) || 0;
        d.listeners[idx].handler = card.querySelector(".bk-l-handler").value.trim();
      }
    });
  }

  _bindFormEvents(pane, isExisting) {
    const sync = () => {
      this._collectDraft(pane);
      this._schedulePreview();
    };
    pane.querySelectorAll("input, select, textarea").forEach((el) => {
      if (el.id === "bk-tex-file") return;
      el.addEventListener("input", sync);
      el.addEventListener("change", sync);
    });

    const texFile = pane.querySelector("#bk-tex-file");
    if (texFile) {
      texFile.onchange = async () => {
        const f = texFile.files[0];
        if (!f) return;
        this._collectDraft(pane);
        const buf = await f.arrayBuffer();
        const bytes = new Uint8Array(buf);
        let bin = "";
        for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
        try {
          const res = await this.bridge.uploadBlockTexture(this.draft.id, btoa(bin));
          this.draft.texture = res.id;
          await this._loadTexturePreview();
          await this.cb.onMutated();
          this._renderEditor();
          this.cb.onToast(`Uploaded block texture: ${res.id}`);
        } catch (err) {
          this.cb.onToast(`Texture upload error: ${err.message}`);
        }
      };
    }

    pane.querySelector("#bk-tex-gen").onclick = async () => {
      this._collectDraft(pane);
      try {
        const res = await this.bridge.generateBlockTexture(
          this.draft.id,
          this.draft.pattern,
          this.draft.base_color,
          this.draft.accent_color
        );
        this.draft.texture = res.id;
        await this._loadTexturePreview();
        await this.cb.onMutated();
        this._renderEditor();
        this.cb.onToast(`Generated 16×16 block texture: ${res.id}`);
      } catch (err) {
        this.cb.onToast(`Texture gen error: ${err.message}`);
      }
    };

    pane.querySelector("#bk-btn-add-hook").onclick = () => {
      this._collectDraft(pane);
      const used = new Set((this.draft.listeners || []).map((l) => l.hook));
      const avail = (this.schema?.hook_types || []).find((h) => !used.has(h.id));
      if (!avail) {
        this.cb.onToast("All block lifecycle hooks are already attached.");
        return;
      }
      if (avail.id === "on_interact" || avail.id === "on_attack") {
        this.draft.interactive = true;
      }
      this.draft.listeners.push({
        hook: avail.id,
        enabled: true,
        cooldown_ticks: 0,
        handler: `${this.namespace}:blocks/${this.draft.id}/${avail.id}`,
      });
      this._renderEditor();
    };

    pane.querySelectorAll(".bk-l-del").forEach((btn) => {
      btn.onclick = () => {
        this._collectDraft(pane);
        const idx = parseInt(btn.closest(".it-listener-card").dataset.lIdx, 10);
        this.draft.listeners.splice(idx, 1);
        this._renderEditor();
      };
    });

    pane.querySelectorAll(".bk-l-open").forEach((btn) => {
      btn.onclick = () => {
        const idx = parseInt(btn.closest(".it-listener-card").dataset.lIdx, 10);
        const l = this.draft.listeners[idx];
        if (!l) return;
        const [ns, rel] = l.handler.includes(":") ? l.handler.split(":", 2) : [this.namespace, l.handler];
        this.cb.onOpenFile(`datapack/data/${ns}/function/${rel}.mcfunction`);
      };
    });

    pane.querySelector("#bk-btn-save").onclick = async () => {
      this._collectDraft(pane);
      try {
        const res = await this.bridge.saveBlock(this.draft);
        await this.cb.onMutated();
        this.cb.onToast(`Saved block '${res.block.id}' & synced ${res.written.length} files`);
        await this.refresh(res.block.id);
      } catch (err) {
        this.cb.onToast(`Save block error: ${err.message}`);
      }
    };

    if (isExisting) {
      pane.querySelector("#bk-btn-open-give").onclick = () => {
        this.cb.onOpenFile(`datapack/data/${this.namespace}/function/_mcide/blocks/give_${this.draft.id}.mcfunction`);
      };
      pane.querySelector("#bk-btn-eject").onclick = async () => {
        if (await this.cb.onEject?.("block", this.draft.id)) {
          this.selectedId = null;
          this.draft = null;
          await this.refresh();
        }
      };
      pane.querySelector("#bk-btn-delete").onclick = async () => {
        if (!confirm(`Delete custom block '${this.draft.id}'? Your hand-written .mcfunction handlers will be preserved.`)) return;
        try {
          await this.bridge.deleteBlock(this.draft.id);
          this.selectedId = null;
          this.draft = null;
          await this.cb.onMutated();
          this.cb.onToast("Deleted custom block");
          await this.refresh();
        } catch (err) {
          this.cb.onToast(`Delete error: ${err.message}`);
        }
      };
    }
  }

  _schedulePreview() {
    clearTimeout(this.previewTimer);
    this.previewTimer = setTimeout(() => this._updatePreview(), 140);
  }

  async _updatePreview() {
    const box = this.root?.querySelector("#bk-preview-body");
    if (!box || !this.draft) return;
    try {
      const prev = await this.bridge.previewBlock(this.draft);
      const blocks = [];
      for (const [p, content] of Object.entries(prev.datapack_files || {})) {
        const shortP = p.replace(/^datapack\/data\//, "");
        blocks.push(`
          <div class="prev-block">
            <div class="prev-file"><span>DP: ${esc(shortP)}</span></div>
            <pre class="prev-code">${esc(content)}</pre>
          </div>
        `);
      }
      for (const [p, content] of Object.entries(prev.resourcepack_files || {})) {
        const shortP = p.replace(/^resourcepack\/assets\//, "");
        blocks.push(`
          <div class="prev-block prev-rp">
            <div class="prev-file"><span>RP: ${esc(shortP)}</span></div>
            <pre class="prev-code">${esc(content)}</pre>
          </div>
        `);
      }
      box.innerHTML = blocks.join("");
    } catch (err) {
      box.innerHTML = `<div class="problems-empty">Preview error: ${esc(err.message)}</div>`;
    }
  }
}
