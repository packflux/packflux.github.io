/**
 * PackFlux Milestone 2 — Event Listener Studio UI
 * Visual builder for 1.21.11 advancement, scoreboard, and tick/timer event listeners
 * with live _mcide/ plumbing preview and one-click jump into your .mcfunction handler.
 */

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function mechBadge(mech) {
  if (mech === "advancement") return { cls: "mech-adv", label: "ADV" };
  if (mech === "scoreboard") return { cls: "mech-score", label: "SCORE" };
  return { cls: "mech-tick", label: "TICK" };
}

export class EventsStudio {
  constructor(bridge, callbacks) {
    this.bridge = bridge;
    this.cb = callbacks; // { onOpenFile(path), onMutated(), onToast(msg), getIndexSummary() }
    this.root = document.getElementById("view-events");
    this.catalog = [];
    this.catalogById = new Map();
    this.events = [];
    this.namespace = "mypack";
    this.selectedId = null; // null or existing event id; "__new__" when drafting a brand new listener
    this.draft = null;
    this._previewTimer = null;
    this._rendered = false;
  }

  async open() {
    if (!this._rendered) {
      this._renderShell();
      this._rendered = true;
    }
    await this.reload();
  }

  async reload(selectId = undefined) {
    try {
      const data = await this.bridge.listEvents();
      this.namespace = data.namespace || "mypack";
      this.catalog = data.catalog || [];
      this.catalogById = new Map(this.catalog.map((c) => [c.id, c]));
      this.events = data.events || [];

      if (selectId !== undefined) {
        this.selectedId = selectId;
      } else if (this.selectedId && this.selectedId !== "__new__") {
        if (!this.events.some((e) => e.id === this.selectedId)) {
          this.selectedId = this.events.length ? this.events[0].id : null;
        }
      } else if (!this.selectedId && this.events.length) {
        this.selectedId = this.events[0].id;
      }

      if (this.selectedId && this.selectedId !== "__new__") {
        const found = this.events.find((e) => e.id === this.selectedId);
        this.draft = found ? { ...found } : null;
      } else if (this.selectedId === "__new__" && !this.draft) {
        this.draft = this._makeDefaultDraft();
      } else if (!this.selectedId) {
        this.draft = null;
      }

      this._renderList();
      this._renderEditor();
    } catch (err) {
      this.cb.onToast(`Events load error: ${err.message}`);
    }
  }

  _makeDefaultDraft() {
    const idx = this.events.length + 1;
    const id = `on_event_${idx}`;
    return {
      id,
      name: `Event ${idx}`,
      enabled: true,
      trigger: "right_click_coas",
      handler: `${this.namespace}:events/${id}`,
      item_id: "",
      item_custom_data: "",
      item_slot: "mainhand",
      entity_type: "",
      entity_tag: "",
      block_id: "",
      predicate: "",
      cooldown_ticks: 0,
      interval_ticks: 20,
      run_as: "server",
      from_dimension: "",
      to_dimension: "",
      raw_trigger: "minecraft:tick",
      raw_conditions: "{}",
      owner_type: "global",
      owner_id: "",
    };
  }

  _renderShell() {
    this.root.innerHTML = `
      <div class="studio-layout">
        <div class="studio-list-pane">
          <div class="studio-pane-header">
            <span>EVENT LISTENERS</span>
            <button class="btn btn-primary btn-xs" id="ev-btn-new">+ New Listener</button>
          </div>
          <div class="studio-list" id="ev-list"></div>
        </div>

        <div class="studio-form-pane" id="ev-form-pane"></div>

        <div class="studio-preview-pane">
          <div class="studio-pane-header">
            <span>GENERATED _mcide PLUMBING</span>
            <span class="badge-mini">1.21.11 Vanilla</span>
          </div>
          <div class="studio-preview-body" id="ev-preview-body">
            <div class="problems-empty">Select or create a listener to inspect generated files.</div>
          </div>
        </div>
      </div>
    `;

    this.root.querySelector("#ev-btn-new").onclick = () => {
      this.selectedId = "__new__";
      this.draft = this._makeDefaultDraft();
      this._renderList();
      this._renderEditor();
    };
  }

  _renderList() {
    const el = this.root.querySelector("#ev-list");
    if (!el) return;
    el.innerHTML = "";

    if (!this.events.length && this.selectedId !== "__new__") {
      el.innerHTML = `
        <div class="studio-empty-list">
          <p>No event listeners yet.</p>
          <p class="hint">Click <strong>+ New Listener</strong> to wire a right-click, combat, item, block, or timer trigger straight to a <code>.mcfunction</code>.</p>
        </div>
      `;
      return;
    }

    if (this.selectedId === "__new__" && this.draft) {
      const card = document.createElement("div");
      card.className = "ev-card selected is-draft";
      card.innerHTML = `
        <div class="ev-card-top">
          <span class="ev-card-name">${esc(this.draft.name || "New Listener")}</span>
          <span class="mech-pill mech-draft">NEW</span>
        </div>
        <div class="ev-card-sub">${esc(this.draft.trigger)}</div>
      `;
      el.appendChild(card);
    }

    for (const ev of this.events) {
      const info = this.catalogById.get(ev.trigger) || { mechanism: "tick", label: ev.trigger };
      const mb = mechBadge(info.mechanism);
      const card = document.createElement("div");
      card.className = `ev-card${ev.id === this.selectedId ? " selected" : ""}${ev.enabled ? "" : " disabled"}`;
      card.innerHTML = `
        <div class="ev-card-top">
          <span class="ev-card-name">${esc(ev.name)}</span>
          <span class="mech-pill ${mb.cls}">${mb.label}</span>
        </div>
        <div class="ev-card-sub">${esc(info.label)}</div>
        <div class="ev-card-footer">
          <span class="ev-handler-id">${esc(ev.handler)}</span>
          <button class="btn-mini ev-jump-btn" title="Open handler .mcfunction">Code →</button>
        </div>
      `;
      card.addEventListener("click", (e) => {
        if (e.target.closest(".ev-jump-btn")) {
          e.stopPropagation();
          this.cb.onOpenFile(ev.handler_path);
          return;
        }
        this.selectedId = ev.id;
        this.draft = { ...ev };
        this._renderList();
        this._renderEditor();
      });
      el.appendChild(card);
    }
  }

  _renderEditor() {
    const pane = this.root.querySelector("#ev-form-pane");
    if (!pane) return;

    if (!this.draft) {
      pane.innerHTML = `
        <div class="empty-state">
          <div class="empty-card">
            <span class="badge badge-mc">Milestone 2</span>
            <h2 style="margin-top:10px">Event Listener Studio</h2>
            <p>Wire Minecraft 1.21.11 advancement triggers, scoreboard right-clicks, timers, and entity hooks directly to your hand-written <code>.mcfunction</code> files—zero boilerplate.</p>
            <button class="btn btn-primary" id="ev-empty-create">+ Create First Event Listener</button>
          </div>
        </div>
      `;
      pane.querySelector("#ev-empty-create").onclick = () => {
        this.selectedId = "__new__";
        this.draft = this._makeDefaultDraft();
        this._renderList();
        this._renderEditor();
      };
      this.root.querySelector("#ev-preview-body").innerHTML =
        '<div class="problems-empty">Select or create a listener to inspect generated files.</div>';
      return;
    }

    const d = this.draft;
    const info = this.catalogById.get(d.trigger) || this.catalog[0] || { fields: [], desc: "", mechanism: "tick" };
    const mb = mechBadge(info.mechanism);
    const fields = new Set(info.fields || []);
    const isExisting = this.selectedId !== "__new__";
    const idxSummary = this.cb.getIndexSummary ? this.cb.getIndexSummary() : {};
    const fnOptions = (idxSummary.functions || []).filter((f) => !f.includes(":_mcide/"));

    // Build grouped trigger <optgroup>s
    const groups = new Map();
    for (const item of this.catalog) {
      if (!groups.has(item.category)) groups.set(item.category, []);
      groups.get(item.category).push(item);
    }
    let triggerOptionsHtml = "";
    for (const [cat, list] of groups.entries()) {
      triggerOptionsHtml += `<optgroup label="${esc(cat)}">`;
      for (const it of list) {
        triggerOptionsHtml += `<option value="${esc(it.id)}"${it.id === d.trigger ? " selected" : ""}>${esc(it.label)}</option>`;
      }
      triggerOptionsHtml += "</optgroup>";
    }

    const cdSeconds = ((Number(d.cooldown_ticks) || 0) / 20).toFixed(2);
    const intSeconds = ((Number(d.interval_ticks) || 20) / 20).toFixed(2);

    pane.innerHTML = `
      <div class="ev-form-scroll">
        <div class="ev-form-header">
          <div>
            <h3>${isExisting ? esc(d.name) : "New Event Listener"}</h3>
            <span class="ev-header-sub">Stores config in <code>.mcide/events/${esc(d.id)}.json</code> · Plumbing in <code>_mcide/</code></span>
          </div>
          <label class="ev-toggle">
            <input type="checkbox" id="ev-f-enabled"${d.enabled ? " checked" : ""} />
            <span>Enabled</span>
          </label>
        </div>

        <div class="ev-grid-2">
          <label class="field">
            <span>Display Name</span>
            <input type="text" id="ev-f-name" value="${esc(d.name)}" />
          </label>
          <label class="field">
            <span>Listener ID <small>(lowercase)</small></span>
            <input type="text" id="ev-f-id" value="${esc(d.id)}"${isExisting ? " readonly" : ""} />
          </label>
        </div>

        <div class="ev-section">
          <div class="ev-section-title">
            <span>TRIGGER</span>
            <span class="mech-pill ${mb.cls}">${mb.label}</span>
          </div>
          <label class="field">
            <select id="ev-f-trigger">${triggerOptionsHtml}</select>
          </label>
          <p class="hint" id="ev-trigger-desc">${esc(info.desc)}</p>
        </div>

        <div class="ev-section">
          <div class="ev-section-title">
            <span>TARGET .mcfunction HANDLER</span>
          </div>
          <div class="input-with-btn">
            <input type="text" id="ev-f-handler" list="ev-fn-datalist" value="${esc(d.handler)}" placeholder="${esc(this.namespace)}:events/${esc(d.id)}" />
            <datalist id="ev-fn-datalist">
              ${fnOptions.map((fn) => `<option value="${esc(fn)}"></option>`).join("")}
            </datalist>
            ${isExisting ? '<button class="btn" type="button" id="ev-btn-open-handler">Open Handler →</button>' : ""}
          </div>
          <p class="hint">PackFlux stubs this file once if missing and <strong>never overwrites</strong> your code inside it.</p>
        </div>

        <div class="ev-section">
          <div class="ev-section-title"><span>CONDITIONS &amp; FILTERS</span></div>
          <div class="ev-filters-grid">
            ${fields.has("item_id") ? `
              <label class="field">
                <span>Item ID <small>(optional)</small></span>
                <input type="text" id="ev-f-item-id" value="${esc(d.item_id)}" placeholder="e.g. minecraft:diamond_sword" />
              </label>
            ` : ""}

            ${fields.has("item_custom_data") ? `
              <label class="field">
                <span>Item custom_data Match <small>(SNBT/JSON, optional)</small></span>
                <input type="text" id="ev-f-item-cd" value="${esc(d.item_custom_data)}" placeholder='{${esc(this.namespace)}:{id:"fire_wand"}}' />
              </label>
            ` : ""}

            ${fields.has("item_slot") ? `
              <label class="field">
                <span>Item Slot</span>
                <select id="ev-f-item-slot">
                  ${["mainhand", "offhand", "head", "chest", "legs", "feet", "body"]
                    .map((s) => `<option value="${s}"${d.item_slot === s ? " selected" : ""}>${s}</option>`)
                    .join("")}
                </select>
              </label>
            ` : ""}

            ${fields.has("entity_type") ? `
              <label class="field">
                <span>Entity Type <small>(optional)</small></span>
                <input type="text" id="ev-f-ent-type" value="${esc(d.entity_type)}" placeholder="e.g. minecraft:zombie" />
              </label>
            ` : ""}

            ${fields.has("entity_tag") ? `
              <label class="field">
                <span>Entity Scoreboard Tag <small>(optional)</small></span>
                <input type="text" id="ev-f-ent-tag" value="${esc(d.entity_tag)}" placeholder="e.g. custom_boss" />
              </label>
            ` : ""}

            ${fields.has("block_id") ? `
              <label class="field">
                <span>Block ID <small>(optional)</small></span>
                <input type="text" id="ev-f-block-id" value="${esc(d.block_id)}" placeholder="e.g. minecraft:diamond_ore" />
              </label>
            ` : ""}

            ${fields.has("from_dimension") ? `
              <label class="field">
                <span>From Dimension <small>(optional)</small></span>
                <input type="text" id="ev-f-from-dim" value="${esc(d.from_dimension)}" placeholder="e.g. minecraft:overworld" />
              </label>
            ` : ""}

            ${fields.has("to_dimension") ? `
              <label class="field">
                <span>To Dimension <small>(optional)</small></span>
                <input type="text" id="ev-f-to-dim" value="${esc(d.to_dimension)}" placeholder="e.g. minecraft:the_nether" />
              </label>
            ` : ""}

            ${fields.has("interval_ticks") ? `
              <label class="field">
                <span>Interval (ticks) <small id="ev-int-sec">(${intSeconds}s)</small></span>
                <input type="number" min="1" id="ev-f-interval" value="${esc(d.interval_ticks)}" />
              </label>
            ` : ""}

            ${fields.has("run_as") ? `
              <label class="field">
                <span>Run Context</span>
                <select id="ev-f-run-as">
                  <option value="server"${d.run_as === "server" ? " selected" : ""}>Once globally (server)</option>
                  <option value="players"${d.run_as === "players" ? " selected" : ""}>As every player (@a at @s)</option>
                </select>
              </label>
            ` : ""}

            ${fields.has("predicate") ? `
              <label class="field">
                <span>Extra Predicate Filter <small>(optional)</small></span>
                <input type="text" id="ev-f-predicate" value="${esc(d.predicate)}" placeholder="e.g. ${esc(this.namespace)}:is_in_arena" />
              </label>
            ` : ""}

            ${fields.has("cooldown_ticks") ? `
              <label class="field">
                <span>Auto Cooldown (ticks) <small id="ev-cd-sec">(${cdSeconds}s · 0 = off)</small></span>
                <input type="number" min="0" id="ev-f-cooldown" value="${esc(d.cooldown_ticks)}" />
              </label>
            ` : ""}

            ${fields.has("raw_trigger") ? `
              <label class="field ev-span-2">
                <span>Raw 1.21.11 Advancement Trigger ID</span>
                <input type="text" id="ev-f-raw-trig" value="${esc(d.raw_trigger)}" placeholder="e.g. minecraft:hero_of_the_village" />
              </label>
            ` : ""}

            ${fields.has("raw_conditions") ? `
              <label class="field ev-span-2">
                <span>Raw Conditions JSON</span>
                <textarea id="ev-f-raw-cond" rows="5" class="ev-json-box">${esc(d.raw_conditions)}</textarea>
              </label>
            ` : ""}
          </div>
        </div>

        <div class="ev-actions-bar">
          <button class="btn btn-primary" id="ev-btn-save">Save &amp; Generate Plumbing</button>
          <button class="btn" id="ev-btn-save-open">Save &amp; Open Handler →</button>
          ${isExisting ? '<button class="btn" id="ev-btn-eject" title="Convert to 100% user-owned raw .mcfunction files and stop studio management">Eject to Code</button>' : ""}
          ${isExisting ? '<button class="btn btn-danger" id="ev-btn-delete" title="Deletes listener &amp; _mcide plumbing; keeps your handler .mcfunction safe">Delete Listener</button>' : ""}
        </div>
      </div>
    `;

    this._bindFormEvents(pane, isExisting);
    this._schedulePreview();
  }

  _collectDraftFromForm(pane) {
    const val = (sel, fallback = "") => {
      const el = pane.querySelector(sel);
      return el ? el.value : fallback;
    };
    this.draft.enabled = !!pane.querySelector("#ev-f-enabled")?.checked;
    this.draft.name = val("#ev-f-name", this.draft.name);
    this.draft.id = val("#ev-f-id", this.draft.id);
    this.draft.trigger = val("#ev-f-trigger", this.draft.trigger);
    this.draft.handler = val("#ev-f-handler", this.draft.handler);
    this.draft.item_id = val("#ev-f-item-id", this.draft.item_id);
    this.draft.item_custom_data = val("#ev-f-item-cd", this.draft.item_custom_data);
    this.draft.item_slot = val("#ev-f-item-slot", this.draft.item_slot);
    this.draft.entity_type = val("#ev-f-ent-type", this.draft.entity_type);
    this.draft.entity_tag = val("#ev-f-ent-tag", this.draft.entity_tag);
    this.draft.block_id = val("#ev-f-block-id", this.draft.block_id);
    this.draft.predicate = val("#ev-f-predicate", this.draft.predicate);
    this.draft.cooldown_ticks = parseInt(val("#ev-f-cooldown", String(this.draft.cooldown_ticks || 0)), 10) || 0;
    this.draft.interval_ticks = parseInt(val("#ev-f-interval", String(this.draft.interval_ticks || 20)), 10) || 20;
    this.draft.run_as = val("#ev-f-run-as", this.draft.run_as);
    this.draft.from_dimension = val("#ev-f-from-dim", this.draft.from_dimension);
    this.draft.to_dimension = val("#ev-f-to-dim", this.draft.to_dimension);
    this.draft.raw_trigger = val("#ev-f-raw-trig", this.draft.raw_trigger);
    this.draft.raw_conditions = val("#ev-f-raw-cond", this.draft.raw_conditions);
  }

  _bindFormEvents(pane, isExisting) {
    const syncField = () => {
      this._collectDraftFromForm(pane);
      const cdEl = pane.querySelector("#ev-cd-sec");
      if (cdEl) cdEl.textContent = `(${((this.draft.cooldown_ticks || 0) / 20).toFixed(2)}s · 0 = off)`;
      const intEl = pane.querySelector("#ev-int-sec");
      if (intEl) intEl.textContent = `(${((this.draft.interval_ticks || 20) / 20).toFixed(2)}s)`;
      this._schedulePreview();
    };

    // Auto-derive ID + default handler while typing Name on brand-new listeners
    const nameInp = pane.querySelector("#ev-f-name");
    const idInp = pane.querySelector("#ev-f-id");
    const handlerInp = pane.querySelector("#ev-f-handler");
    if (!isExisting && nameInp && idInp) {
      nameInp.addEventListener("input", () => {
        const slug = nameInp.value.toLowerCase().replace(/[^a-z0-9_.-]+/g, "_").replace(/^_+|_+$/g, "") || "new_event";
        const oldSlug = idInp.value;
        idInp.value = slug;
        if (handlerInp && handlerInp.value === `${this.namespace}:events/${oldSlug}`) {
          handlerInp.value = `${this.namespace}:events/${slug}`;
        }
        syncField();
      });
    }

    // Re-render form fields when trigger type changes
    const trigSel = pane.querySelector("#ev-f-trigger");
    if (trigSel) {
      trigSel.addEventListener("change", () => {
        this._collectDraftFromForm(pane);
        this._renderEditor();
      });
    }

    pane.querySelectorAll("input, select, textarea").forEach((el) => {
      if (el.id === "ev-f-trigger") return;
      el.addEventListener("input", syncField);
      el.addEventListener("change", syncField);
    });

    const saveAndMaybeOpen = async (openAfter) => {
      this._collectDraftFromForm(pane);
      try {
        const res = await this.bridge.saveEvent(this.draft);
        await this.cb.onMutated();
        await this.reload(res.event.id);
        this.cb.onToast(`Saved listener '${res.event.id}' & synced ${res.written.length} plumbing files`);
        if (openAfter && res.event.handler_path) {
          await this.cb.onOpenFile(res.event.handler_path);
        }
      } catch (err) {
        this.cb.onToast(`Save error: ${err.message}`);
      }
    };

    pane.querySelector("#ev-btn-save").onclick = () => saveAndMaybeOpen(false);
    pane.querySelector("#ev-btn-save-open").onclick = () => saveAndMaybeOpen(true);

    const openBtn = pane.querySelector("#ev-btn-open-handler");
    if (openBtn) {
      openBtn.onclick = () => {
        const h = this.draft.handler_path || `datapack/data/${this.namespace}/function/events/${this.draft.id}.mcfunction`;
        this.cb.onOpenFile(h);
      };
    }

    const delBtn = pane.querySelector("#ev-btn-delete");
    const ejectBtn = pane.querySelector("#ev-btn-eject");
    if (ejectBtn) {
      ejectBtn.onclick = async () => {
        if (await this.cb.onEject?.("event", this.draft.id)) {
          this.selectedId = null;
          this.draft = null;
          await this.refresh();
        }
      };
    }
    if (delBtn) {
      delBtn.onclick = async () => {
        if (!confirm(`Delete listener '${this.draft.id}'?\n\nPackFlux will remove its _mcide plumbing files, but your handler .mcfunction will NOT be deleted.`)) {
          return;
        }
        try {
          await this.bridge.deleteEvent(this.draft.id);
          this.selectedId = null;
          this.draft = null;
          await this.cb.onMutated();
          await this.reload(null);
          this.cb.onToast("Deleted listener & cleaned up _mcide plumbing");
        } catch (err) {
          this.cb.onToast(`Delete error: ${err.message}`);
        }
      };
    }
  }

  _schedulePreview() {
    clearTimeout(this._previewTimer);
    this._previewTimer = setTimeout(() => this._refreshPreview(), 80);
  }

  async _refreshPreview() {
    const body = this.root.querySelector("#ev-preview-body");
    if (!body || !this.draft) return;
    try {
      const prev = await this.bridge.previewEvent(this.draft);
      let html = "";

      if (prev.load_lines && prev.load_lines.length) {
        html += `
          <div class="prev-block">
            <div class="prev-file">_mcide/load.mcfunction <span class="gen-tag">HOOK</span></div>
            <pre class="prev-code">${esc(prev.load_lines.join("\n"))}</pre>
          </div>
        `;
      }
      if (prev.tick_lines && prev.tick_lines.length) {
        html += `
          <div class="prev-block">
            <div class="prev-file">_mcide/tick.mcfunction <span class="gen-tag">HOOK</span></div>
            <pre class="prev-code">${esc(prev.tick_lines.join("\n"))}</pre>
          </div>
        `;
      }
      for (const [fpath, content] of Object.entries(prev.files || {})) {
        const shortPath = fpath.replace(/^datapack\/data\//, "");
        html += `
          <div class="prev-block">
            <div class="prev-file">${esc(shortPath)}</div>
            <pre class="prev-code">${esc(content.trim())}</pre>
          </div>
        `;
      }
      html += `
        <div class="prev-block prev-user">
          <div class="prev-file">User Handler (YOUR CODE)</div>
          <pre class="prev-code">${esc(prev.handler_path)}</pre>
        </div>
      `;
      body.innerHTML = html;
    } catch (err) {
      body.innerHTML = `<div class="problems-empty">Preview error: ${esc(err.message)}</div>`;
    }
  }
}
