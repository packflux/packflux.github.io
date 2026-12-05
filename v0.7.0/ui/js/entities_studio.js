/**
 * PackFlux Milestone 4 — Custom Entity Studio UI
 * Supports Living Mob & Display+Interaction Rig modes, 1.21.11 attributes,
 * 1.21.5+ equipment (including PackFlux Custom Items), custom display-model rigs,
 * spawn eggs, and lifecycle .mcfunction hooks (on_spawn, on_tick, on_interact, on_hurt, on_death).
 */

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

const MC_COLOR_CSS = {
  white: "#ffffff",
  gold: "#ffaa00",
  yellow: "#ffff55",
  aqua: "#55ffff",
  green: "#55ff55",
  light_purple: "#ff55ff",
  red: "#ff5555",
  blue: "#5555ff",
  dark_aqua: "#00aaaa",
  dark_green: "#00aa00",
  dark_purple: "#aa00aa",
  dark_red: "#aa0000",
  gray: "#aaaaaa",
  dark_gray: "#555555",
};

export class EntitiesStudio {
  constructor(bridge, callbacks) {
    this.bridge = bridge;
    this.cb = callbacks; // { onOpenFile(path), onMutated(), onToast(msg) }
    this.root = document.getElementById("view-entities");
    this.namespace = "mypack";
    this.schema = null;
    this.entities = [];
    this.textures = [];
    this.selectedId = null;
    this.draft = null;
    this.lastPreview = null;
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
      const data = await this.bridge.listEntities();
      this.namespace = data.namespace || "mypack";
      this.schema = data.schema || {};
      this.entities = data.entities || [];
      this.textures = data.textures || [];

      if (selectId !== undefined) {
        this.selectedId = selectId;
      } else if (this.selectedId && this.selectedId !== "__new__") {
        if (!this.entities.some((e) => e.id === this.selectedId)) {
          this.selectedId = this.entities.length ? this.entities[0].id : null;
        }
      } else if (!this.selectedId && this.entities.length) {
        this.selectedId = this.entities[0].id;
      }

      if (this.selectedId && this.selectedId !== "__new__") {
        const found = this.entities.find((e) => e.id === this.selectedId);
        this.draft = found ? structuredClone(found) : null;
      } else if (this.selectedId === "__new__" && !this.draft) {
        this.draft = this._makeDefaultDraft();
      } else if (!this.selectedId) {
        this.draft = null;
      }

      this._renderList();
      this._renderEditor();
    } catch (err) {
      this.cb.onToast(`Entities load error: ${err.message}`);
    }
  }

  _makeDefaultDraft() {
    const idx = this.entities.length + 1;
    const id = `custom_mob_${idx}`;
    return {
      id,
      name: `Custom Mob ${idx}`,
      name_color: "aqua",
      name_bold: true,
      name_visible: true,
      mode: "mob",
      base_entity: "minecraft:zombie",
      entity_tag: `${this.namespace}.ent.${id}`,
      extra_tags: [],
      no_ai: false,
      silent: false,
      invulnerable: false,
      no_gravity: false,
      glowing: false,
      persistent: true,
      invisible: false,
      death_loot_table: "",
      attributes: [
        { id: "minecraft:max_health", base: 60.0 },
        { id: "minecraft:scale", base: 1.25 },
      ],
      equipment: [],
      display_rig: {
        enabled: false,
        use_custom_model: true,
        texture: `${this.namespace}:item/entity_${id}`,
        block_state: "minecraft:diamond_block",
        display_text: `Custom Mob ${idx}`,
        billboard: "center",
        scale_x: 1.5,
        scale_y: 1.5,
        scale_z: 1.5,
        trans_y: 0.5,
        bright: true,
        hide_base_mob: false,
      },
      interaction: {
        enabled: false,
        width: 1.0,
        height: 1.5,
        response: true,
      },
      generate_spawn_item: true,
      spawn_egg_base: "minecraft:zombie_spawn_egg",
      listeners: [],
    };
  }

  _findTextureB64(texId) {
    const found = this.textures.find((t) => t.id === texId);
    return found ? found.base64 : "";
  }

  _renderShell() {
    this.root.innerHTML = `
      <div class="studio-layout">
        <div class="studio-list-pane">
          <div class="studio-pane-header">
            <span>CUSTOM ENTITIES</span>
            <button class="btn btn-primary btn-xs" id="en-btn-new">+ New Entity</button>
          </div>
          <div class="studio-list" id="en-list"></div>
        </div>

        <div class="studio-form-pane" id="en-form-pane"></div>

        <div class="studio-preview-pane">
          <div class="studio-pane-header">
            <span>GENERATED DP + RP FILES</span>
            <span class="badge-mini">1.21.11 Vanilla</span>
          </div>
          <div class="studio-preview-body" id="en-preview-body">
            <div class="problems-empty">Select or create a custom entity to inspect generated files.</div>
          </div>
        </div>
      </div>
    `;

    this.root.querySelector("#en-btn-new").onclick = () => {
      this.selectedId = "__new__";
      this.draft = this._makeDefaultDraft();
      this._renderList();
      this._renderEditor();
    };
  }

  _renderList() {
    const el = this.root.querySelector("#en-list");
    if (!el) return;
    el.innerHTML = "";

    if (!this.entities.length && this.selectedId !== "__new__") {
      el.innerHTML = `
        <div class="studio-empty-list">
          <p>No custom entities yet.</p>
          <p class="hint">Click <strong>+ New Entity</strong> to configure a custom boss mob or Display+Interaction rig with attributes, equipment, spawn eggs, and lifecycle <code>.mcfunction</code> hooks.</p>
        </div>
      `;
      return;
    }

    if (this.selectedId === "__new__" && this.draft) {
      const card = document.createElement("div");
      card.className = "ev-card selected is-draft";
      card.innerHTML = `
        <div class="ev-card-top">
          <span class="ev-card-name">${esc(this.draft.name || "New Entity")}</span>
          <span class="mech-pill mech-draft">NEW</span>
        </div>
        <div class="ev-card-sub">${esc(this.draft.base_entity)}</div>
      `;
      el.appendChild(card);
    }

    for (const ent of this.entities) {
      const nameColor = MC_COLOR_CSS[ent.name_color] || "#e4eaf5";
      const hookCount = (ent.listeners || []).length;
      const modePill = ent.mode === "display" ? '<span class="mech-pill mech-tick">RIG</span>' : '<span class="mech-pill mech-score">MOB</span>';

      const card = document.createElement("div");
      card.className = `ev-card${ent.id === this.selectedId ? " selected" : ""}`;
      card.innerHTML = `
        <div class="ev-card-top">
          <span class="ev-card-name" style="color:${nameColor}">${esc(ent.name)}</span>
          <div style="display:flex;gap:4px">
            ${hookCount ? `<span class="mech-pill mech-adv">${hookCount} ⚡</span>` : ""}
            ${modePill}
          </div>
        </div>
        <div class="ev-card-sub">${esc(ent.base_entity.replace("minecraft:", ""))} · tag: ${esc(ent.entity_tag)}</div>
      `;
      card.addEventListener("click", () => {
        this.selectedId = ent.id;
        this.draft = structuredClone(ent);
        this._renderList();
        this._renderEditor();
      });
      el.appendChild(card);
    }
  }

  _renderEditor() {
    const pane = this.root.querySelector("#en-form-pane");
    if (!pane) return;

    if (!this.draft) {
      pane.innerHTML = `
        <div class="empty-state">
          <div class="empty-card">
            <span class="badge badge-mc">Milestone 4</span>
            <h2 style="margin-top:10px">Custom Entity Studio</h2>
            <p>Build custom mobs or Display+Interaction rigs with 1.21.11 attributes, custom-item equipment, display-model attachments, spawn eggs, and lifecycle <code>.mcfunction</code> hooks (<code>on_spawn</code>, <code>on_tick</code>, <code>on_interact</code>, <code>on_hurt</code>, <code>on_death</code>).</p>
            <button class="btn btn-primary" id="en-empty-create">+ Create First Custom Entity</button>
          </div>
        </div>
      `;
      pane.querySelector("#en-empty-create").onclick = () => {
        this.selectedId = "__new__";
        this.draft = this._makeDefaultDraft();
        this._renderList();
        this._renderEditor();
      };
      this.root.querySelector("#en-preview-body").innerHTML =
        '<div class="problems-empty">Select or create a custom entity to inspect generated files.</div>';
      return;
    }

    const d = this.draft;
    const sc = this.schema || {};
    const isExisting = this.selectedId !== "__new__";
    const opts = (arr, cur) =>
      (arr || []).map((v) => `<option value="${esc(v)}"${v === cur ? " selected" : ""}>${esc(v)}</option>`).join("");

    // Equipment item options: PackFlux custom items + vanilla items
    const equipItemOpts = (cur) => {
      let html = "";
      if ((sc.custom_items || []).length) {
        html += `<optgroup label="PackFlux Custom Items">`;
        for (const ci of sc.custom_items) {
          html += `<option value="${esc(ci.id)}"${ci.id === cur ? " selected" : ""}>${esc(ci.label)}</option>`;
        }
        html += `</optgroup>`;
      }
      html += `<optgroup label="Vanilla Items">`;
      for (const vi of sc.vanilla_items || []) {
        html += `<option value="${esc(vi)}"${vi === cur ? " selected" : ""}>${esc(vi)}</option>`;
      }
      html += `</optgroup>`;
      return html;
    };

    const attrRowsHtml = (d.attributes || [])
      .map(
        (a, i) => `
        <div class="it-dyn-row en-attr-row" data-attr-idx="${i}" style="display:grid;grid-template-columns:2fr 1fr 24px;gap:6px;margin-top:5px">
          <select class="en-am-id">${opts(sc.attributes, a.id)}</select>
          <input type="number" step="0.05" class="en-am-base" value="${esc(a.base)}" />
          <button type="button" class="icon-btn en-am-del" title="Remove">✕</button>
        </div>`
      )
      .join("");

    const equipRowsHtml = (d.equipment || [])
      .map(
        (eq, i) => `
        <div class="it-dyn-row en-eq-row" data-eq-idx="${i}" style="display:grid;grid-template-columns:0.9fr 2fr 0.7fr 24px;gap:6px;margin-top:5px">
          <select class="en-eq-slot">${opts(sc.equip_slots, eq.slot)}</select>
          <select class="en-eq-item">${equipItemOpts(eq.item)}</select>
          <input type="number" min="0" max="1" step="0.05" class="en-eq-drop" value="${esc(eq.drop_chance)}" title="Drop chance 0.0..1.0" />
          <button type="button" class="icon-btn en-eq-del" title="Remove">✕</button>
        </div>`
      )
      .join("");

    const hookOpts = (cur) =>
      (sc.hook_types || [])
        .map((h) => `<option value="${esc(h.id)}"${h.id === cur ? " selected" : ""}>${esc(h.label)}</option>`)
        .join("");

    const listenerRowsHtml = (d.listeners || [])
      .map(
        (l, i) => `
        <div class="it-listener-card" data-l-idx="${i}">
          <div class="it-listener-top">
            <select class="en-l-hook">${hookOpts(l.hook)}</select>
            ${l.hook !== "on_spawn" && l.hook !== "on_tick" ? `<input type="number" min="0" class="en-l-cd" value="${esc(l.cooldown_ticks || 0)}" placeholder="CD ticks" title="Cooldown ticks" />` : ""}
            ${isExisting ? `<button type="button" class="btn-mini en-l-open" title="Open .mcfunction handler">Code →</button>` : ""}
            <button type="button" class="icon-btn en-l-del" title="Remove hook">✕</button>
          </div>
          <div class="it-listener-bottom">
            <input type="text" class="en-l-handler" value="${esc(l.handler)}" />
          </div>
        </div>`
      )
      .join("");

    const texB64 = this._findTextureB64(d.display_rig.texture);
    const texImg = texB64
      ? `<img src="data:image/png;base64,${texB64}" alt="Model texture" />`
      : `<div class="it-tex-placeholder">16×16<br/><small>Auto PNG</small></div>`;

    pane.innerHTML = `
      <div class="ev-form-scroll">
        <div class="ev-form-header">
          <div>
            <h3 style="color:${MC_COLOR_CSS[d.name_color] || "#e4eaf5"}">${isExisting ? esc(d.name) : "New Custom Entity"}</h3>
            <span class="ev-header-sub">Summon: <code>function ${esc(this.namespace)}:_mcide/entities/summon_${esc(d.id)}</code> · Tag: <code>${esc(this.namespace)}.ent.${esc(d.id)}</code></span>
          </div>
          <button type="button" class="btn btn-xs" id="en-btn-copy-summon">Copy /summon</button>
        </div>

        <!-- 1. Identity & Mode -->
        <div class="ev-section">
          <div class="ev-section-title"><span>ENTITY IDENTITY &amp; ARCHITECTURE</span></div>
          <div class="ev-grid-2">
            <label class="field">
              <span>Entity Mode</span>
              <select id="en-f-mode">
                <option value="mob"${d.mode === "mob" ? " selected" : ""}>Living Mob / Boss (AI, attributes, equipment)</option>
                <option value="display"${d.mode === "display" ? " selected" : ""}>Display + Interaction Rig (custom prop / turret / NPC)</option>
              </select>
            </label>
            <label class="field">
              <span>Base Vanilla Entity</span>
              ${d.mode === "display"
                ? `<select id="en-f-base">${opts(sc.display_types, d.base_entity)}</select>`
                : `<input type="text" id="en-f-base" list="en-base-datalist" value="${esc(d.base_entity)}" />
                   <datalist id="en-base-datalist">${(sc.entity_types || []).map((e) => `<option value="${esc(e)}"></option>`).join("")}</datalist>`}
            </label>
            <label class="field">
              <span>Display Name</span>
              <input type="text" id="en-f-name" value="${esc(d.name)}" />
            </label>
            <label class="field">
              <span>Entity ID <small>(lowercase)</small></span>
              <input type="text" id="en-f-id" value="${esc(d.id)}"${isExisting ? " readonly" : ""} />
            </label>
          </div>
          <div class="ev-grid-3">
            <label class="field">
              <span>Name Color</span>
              <select id="en-f-name-color">${opts(sc.text_colors, d.name_color)}</select>
            </label>
            <label class="field">
              <span>Extra Scoreboard Tags <small>(comma-sep)</small></span>
              <input type="text" id="en-f-tags" value="${esc((d.extra_tags || []).join(", "))}" placeholder="boss, arena" />
            </label>
            <label class="field">
              <span>Death Loot Table <small>(optional)</small></span>
              <input type="text" id="en-f-loot" value="${esc(d.death_loot_table)}" placeholder="${esc(this.namespace)}:..." />
            </label>
          </div>
          <div class="it-checks-row">
            <label class="checkbox-field"><input type="checkbox" id="en-f-bold"${d.name_bold ? " checked" : ""} /><span>Bold Name</span></label>
            <label class="checkbox-field"><input type="checkbox" id="en-f-namevis"${d.name_visible ? " checked" : ""} /><span>Always Show Name</span></label>
            ${d.mode === "mob" ? `<label class="checkbox-field"><input type="checkbox" id="en-f-noai"${d.no_ai ? " checked" : ""} /><span>NoAI</span></label>` : ""}
            ${d.mode === "mob" ? `<label class="checkbox-field"><input type="checkbox" id="en-f-persist"${d.persistent ? " checked" : ""} /><span>PersistenceRequired</span></label>` : ""}
            <label class="checkbox-field"><input type="checkbox" id="en-f-silent"${d.silent ? " checked" : ""} /><span>Silent</span></label>
            <label class="checkbox-field"><input type="checkbox" id="en-f-invuln"${d.invulnerable ? " checked" : ""} /><span>Invulnerable</span></label>
            <label class="checkbox-field"><input type="checkbox" id="en-f-nograv"${d.no_gravity ? " checked" : ""} /><span>NoGravity</span></label>
            <label class="checkbox-field"><input type="checkbox" id="en-f-glow"${d.glowing ? " checked" : ""} /><span>Glowing</span></label>
            ${d.mode === "mob" ? `<label class="checkbox-field"><input type="checkbox" id="en-f-invis"${d.invisible ? " checked" : ""} /><span>Invisible</span></label>` : ""}
          </div>
        </div>

        ${d.mode === "mob" ? `
          <!-- 2. Base Attributes -->
          <div class="ev-section">
            <div class="ev-section-title">
              <span>1.21.11 BASE ATTRIBUTES <small>(Health auto-syncs to max_health)</small></span>
              <button type="button" class="btn btn-xs" id="en-btn-add-attr">+ Add Attribute</button>
            </div>
            ${(d.attributes || []).length
              ? `<div class="it-attr-list">${attrRowsHtml}</div>`
              : `<p class="hint">No custom attributes. Add <code>minecraft:max_health</code>, <code>minecraft:scale</code>, <code>minecraft:movement_speed</code>, etc.</p>`}
          </div>

          <!-- 3. Equipment (Supports PackFlux Custom Items!) -->
          <div class="ev-section">
            <div class="ev-section-title">
              <span>1.21.5+ EQUIPMENT &amp; DROP CHANCES</span>
              <button type="button" class="btn btn-xs" id="en-btn-add-eq">+ Add Equipment</button>
            </div>
            ${(d.equipment || []).length
              ? `<div style="display:grid;grid-template-columns:0.9fr 2fr 0.7fr 24px;gap:6px;font-size:10px;color:var(--text-dim)"><span>SLOT</span><span>ITEM (CUSTOM OR VANILLA)</span><span>DROP</span><span></span></div><div>${equipRowsHtml}</div>`
              : `<p class="hint">Equip vanilla gear OR any Custom Item you built in the <strong>Items Studio</strong>.</p>`}
          </div>
        ` : ""}

        <!-- 4. Animated 3D Model Rig & Display/Hitbox -->
        <div class="ev-section">
          <div class="ev-section-title">
            <span>3D MODEL RIG &amp; ANIMATION BINDING</span>
            ${d.mode === "mob" && !d.animated_model ? `<label class="ev-toggle"><input type="checkbox" id="en-f-rig-en"${d.display_rig.enabled ? " checked" : ""} /><span>Static Model Passenger</span></label>` : ""}
          </div>
          <div class="ev-grid-2">
            <label class="field">
              <span>Animated 3D Rig (from 3D Models Studio)</span>
              <select id="en-f-anim-model">
                <option value="">— None (Vanilla / Static Display) —</option>
                ${(sc.animated_models || []).map((m) => `<option value="${esc(m.id)}"${m.id === (d.animated_model || "") ? " selected" : ""}>${esc(m.name)} (${esc(m.id)})</option>`).join("")}
              </select>
            </label>
            <label class="field">
              <span>Default Auto-Play Animation</span>
              <select id="en-f-def-anim"${d.animated_model ? "" : " disabled"}>
                <option value="">— None (Rest Pose) —</option>
                ${((sc.animated_models || []).find((m) => m.id === d.animated_model)?.animations || []).map((a) => `<option value="${esc(a)}"${a === (d.default_anim || "") ? " selected" : ""}>${esc(a)}</option>`).join("")}
              </select>
            </label>
          </div>
          ${d.animated_model ? `<p class="hint">Multi-bone animated rig <code>${esc(d.animated_model)}</code> bound! Base mob is auto-hidden, bones yaw-sync automatically, and any hook can call <code>function ${esc(this.namespace)}:_mcide/models/${esc(d.animated_model)}/play_&lt;clip&gt;</code>.</p>` : (d.display_rig.enabled || d.mode === "display" ? `
            <div class="it-identity-top">
              ${!(d.mode === "display" && (d.base_entity === "minecraft:block_display" || d.base_entity === "minecraft:text_display")) ? `
                <div class="it-tex-box">
                  <div class="it-tex-stage">${texImg}</div>
                  <button type="button" class="btn btn-xs" id="en-tex-gen">Gen 16×16</button>
                </div>
              ` : ""}
              <div class="it-identity-fields">
                <div class="ev-grid-3">
                  <label class="field"><span>Scale X</span><input type="number" step="0.1" id="en-f-sx" value="${esc(d.display_rig.scale_x)}" /></label>
                  <label class="field"><span>Scale Y</span><input type="number" step="0.1" id="en-f-sy" value="${esc(d.display_rig.scale_y)}" /></label>
                  <label class="field"><span>Scale Z</span><input type="number" step="0.1" id="en-f-sz" value="${esc(d.display_rig.scale_z)}" /></label>
                </div>
                <div class="ev-grid-2">
                  <label class="field"><span>Y Translation</span><input type="number" step="0.1" id="en-f-ty" value="${esc(d.display_rig.trans_y)}" /></label>
                  <label class="field"><span>Billboard</span><select id="en-f-bb">${opts(sc.billboard_modes, d.display_rig.billboard)}</select></label>
                </div>
                ${d.mode === "display" && d.base_entity === "minecraft:block_display" ? `
                  <label class="field"><span>Block State ID</span><input type="text" id="en-f-bstate" value="${esc(d.display_rig.block_state)}" /></label>
                ` : d.mode === "display" && d.base_entity === "minecraft:text_display" ? `
                  <label class="field"><span>Hologram Text</span><input type="text" id="en-f-dtext" value="${esc(d.display_rig.display_text)}" /></label>
                ` : `
                  <label class="field"><span>Model Texture ID</span><input type="text" id="en-f-rtex" value="${esc(d.display_rig.texture)}" /></label>
                `}
                <div class="it-checks-row">
                  <label class="checkbox-field"><input type="checkbox" id="en-f-bright"${d.display_rig.bright ? " checked" : ""} /><span>Fullbright (15/15)</span></label>
                  ${d.mode === "mob" ? `<label class="checkbox-field"><input type="checkbox" id="en-f-hidebase"${d.display_rig.hide_base_mob ? " checked" : ""} /><span>Hide Base Mob (Invisible)</span></label>` : ""}
                </div>
              </div>
            </div>
          ` : `<p class="hint">Optionally attach a custom <code>item_display</code> model passenger to give this mob a custom Resourcepack look.</p>`)}

          <div style="border-top:1px solid var(--border);padding-top:8px;margin-top:4px">
            <label class="checkbox-field">
              <input type="checkbox" id="en-f-int-en"${d.interaction.enabled ? " checked" : ""} />
              <span>Attach <code>minecraft:interaction</code> Hitbox Passenger (for right-click / attack on Display rigs)</span>
            </label>
            ${d.interaction.enabled ? `
              <div class="ev-grid-3" style="margin-top:8px">
                <label class="field"><span>Hitbox Width</span><input type="number" step="0.1" min="0.1" id="en-f-iw" value="${esc(d.interaction.width)}" /></label>
                <label class="field"><span>Hitbox Height</span><input type="number" step="0.1" min="0.1" id="en-f-ih" value="${esc(d.interaction.height)}" /></label>
                <label class="checkbox-field" style="align-self:end;padding-bottom:6px"><input type="checkbox" id="en-f-iresp"${d.interaction.response ? " checked" : ""} /><span>Hand Swing Response</span></label>
              </div>
            ` : ""}
          </div>
        </div>

        <!-- 5. Spawn Egg -->
        <div class="ev-section">
          <div class="ev-section-title">
            <span>SPAWN EGG / SUMMONER</span>
            <label class="ev-toggle">
              <input type="checkbox" id="en-f-egg-en"${d.generate_spawn_item ? " checked" : ""} />
              <span>Generate Spawn Egg Function</span>
            </label>
          </div>
          ${d.generate_spawn_item ? `
            <label class="field">
              <span>Base Spawn Egg</span>
              <input type="text" id="en-f-egg-base" list="en-egg-list" value="${esc(d.spawn_egg_base)}" />
              <datalist id="en-egg-list">${(sc.spawn_egg_bases || []).map((e) => `<option value="${esc(e)}"></option>`).join("")}</datalist>
            </label>
          ` : ""}
        </div>

        <!-- 6. Lifecycle Event Listeners -->
        <div class="ev-section">
          <div class="ev-section-title">
            <span>LIFECYCLE EVENT LISTENERS (WIRED TO .mcfunction)</span>
            <button type="button" class="btn btn-xs" id="en-btn-add-listener">+ Add Hook</button>
          </div>
          ${(d.listeners || []).length
            ? `<div class="it-listeners-list">${listenerRowsHtml}</div>`
            : `<p class="hint">Attach <code>on_spawn</code>, <code>on_tick</code>, <code>on_interact</code>, <code>on_hurt</code>, or <code>on_death</code> hooks pre-filtered to this custom entity.</p>`}
        </div>

        <div class="ev-actions-bar">
          <button class="btn btn-primary" id="en-btn-save">Save &amp; Generate Entity</button>
          ${isExisting ? `<button class="btn" id="en-btn-open-summon">Inspect Summon</button>` : ""}
          ${isExisting ? `<button class="btn" id="en-btn-eject" title="Convert to 100% user-owned raw .mcfunction files and stop studio management">Eject to Code</button>` : ""}
          ${isExisting ? `<button class="btn btn-danger" id="en-btn-delete">Delete Entity</button>` : ""}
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
    d.mode = val("#en-f-mode", d.mode);
    d.base_entity = val("#en-f-base", d.base_entity);
    d.name = val("#en-f-name", d.name);
    d.id = val("#en-f-id", d.id);
    d.name_color = val("#en-f-name-color", d.name_color);
    d.name_bold = chk("#en-f-bold", d.name_bold);
    d.name_visible = chk("#en-f-namevis", d.name_visible);
    d.extra_tags = val("#en-f-tags", (d.extra_tags || []).join(", "))
      .split(",")
      .map((t) => t.trim())
      .filter(Boolean);
    d.death_loot_table = val("#en-f-loot", d.death_loot_table);
    d.no_ai = chk("#en-f-noai", d.no_ai);
    d.persistent = chk("#en-f-persist", d.persistent);
    d.silent = chk("#en-f-silent", d.silent);
    d.invulnerable = chk("#en-f-invuln", d.invulnerable);
    d.no_gravity = chk("#en-f-nograv", d.no_gravity);
    d.glowing = chk("#en-f-glow", d.glowing);
    d.invisible = chk("#en-f-invis", d.invisible);

    d.animated_model = val("#en-f-anim-model", d.animated_model || "");
    d.default_anim = d.animated_model ? val("#en-f-def-anim", d.default_anim || "") : "";

    if (d.mode === "mob") {
      d.display_rig.enabled = chk("#en-f-rig-en", d.display_rig.enabled);
    } else {
      d.display_rig.enabled = true;
    }
    if (d.display_rig.enabled) {
      d.display_rig.scale_x = parseFloat(val("#en-f-sx", String(d.display_rig.scale_x))) || 1;
      d.display_rig.scale_y = parseFloat(val("#en-f-sy", String(d.display_rig.scale_y))) || 1;
      d.display_rig.scale_z = parseFloat(val("#en-f-sz", String(d.display_rig.scale_z))) || 1;
      d.display_rig.trans_y = parseFloat(val("#en-f-ty", String(d.display_rig.trans_y))) || 0;
      d.display_rig.billboard = val("#en-f-bb", d.display_rig.billboard);
      d.display_rig.block_state = val("#en-f-bstate", d.display_rig.block_state);
      d.display_rig.display_text = val("#en-f-dtext", d.display_rig.display_text);
      d.display_rig.texture = val("#en-f-rtex", d.display_rig.texture);
      d.display_rig.bright = chk("#en-f-bright", d.display_rig.bright);
      d.display_rig.hide_base_mob = chk("#en-f-hidebase", d.display_rig.hide_base_mob);
    }

    d.interaction.enabled = chk("#en-f-int-en", d.interaction.enabled);
    if (d.interaction.enabled) {
      d.interaction.width = parseFloat(val("#en-f-iw", String(d.interaction.width))) || 1;
      d.interaction.height = parseFloat(val("#en-f-ih", String(d.interaction.height))) || 1.5;
      d.interaction.response = chk("#en-f-iresp", d.interaction.response);
    }

    d.generate_spawn_item = chk("#en-f-egg-en", d.generate_spawn_item);
    if (d.generate_spawn_item) {
      d.spawn_egg_base = val("#en-f-egg-base", d.spawn_egg_base);
    }

    pane.querySelectorAll(".en-attr-row").forEach((row) => {
      const idx = parseInt(row.dataset.attrIdx, 10);
      if (d.attributes[idx]) {
        d.attributes[idx].id = row.querySelector(".en-am-id").value;
        d.attributes[idx].base = parseFloat(row.querySelector(".en-am-base").value) || 0;
      }
    });

    pane.querySelectorAll(".en-eq-row").forEach((row) => {
      const idx = parseInt(row.dataset.eqIdx, 10);
      if (d.equipment[idx]) {
        d.equipment[idx].slot = row.querySelector(".en-eq-slot").value;
        d.equipment[idx].item = row.querySelector(".en-eq-item").value;
        d.equipment[idx].drop_chance = parseFloat(row.querySelector(".en-eq-drop").value) || 0;
      }
    });

    pane.querySelectorAll(".it-listener-card").forEach((row) => {
      const idx = parseInt(row.dataset.lIdx, 10);
      if (d.listeners[idx]) {
        d.listeners[idx].hook = row.querySelector(".en-l-hook").value;
        const cdEl = row.querySelector(".en-l-cd");
        if (cdEl) d.listeners[idx].cooldown_ticks = parseInt(cdEl.value, 10) || 0;
        d.listeners[idx].handler = row.querySelector(".en-l-handler").value.trim();
      }
    });
  }

  _bindFormEvents(pane, isExisting) {
    const sync = () => {
      this._collectDraft(pane);
      this._schedulePreview();
    };

    const nameInp = pane.querySelector("#en-f-name");
    const idInp = pane.querySelector("#en-f-id");
    if (!isExisting && nameInp && idInp) {
      nameInp.addEventListener("input", () => {
        const slug = nameInp.value.toLowerCase().replace(/[^a-z0-9_.-]+/g, "_").replace(/^_+|_+$/g, "") || "custom_entity";
        const oldSlug = idInp.value;
        idInp.value = slug;
        if (this.draft.display_rig.texture === `${this.namespace}:item/entity_${oldSlug}`) {
          this.draft.display_rig.texture = `${this.namespace}:item/entity_${slug}`;
        }
        sync();
      });
    }

    // Mode change switches default base_entity & re-renders form
    const modeSel = pane.querySelector("#en-f-mode");
    if (modeSel) {
      modeSel.addEventListener("change", () => {
        this._collectDraft(pane);
        if (this.draft.mode === "display") {
          this.draft.base_entity = "minecraft:item_display";
          this.draft.display_rig.enabled = true;
          this.draft.interaction.enabled = true;
        } else {
          this.draft.base_entity = "minecraft:zombie";
        }
        this._renderEditor();
      });
    }

    for (const tid of ["#en-f-rig-en", "#en-f-int-en", "#en-f-egg-en", "#en-f-anim-model"]) {
      const el = pane.querySelector(tid);
      if (el) {
        el.addEventListener("change", () => {
          this._collectDraft(pane);
          this._renderEditor();
        });
      }
    }

    const baseSel = pane.querySelector("#en-f-base");
    if (baseSel && this.draft.mode === "display") {
      baseSel.addEventListener("change", () => {
        this._collectDraft(pane);
        this._renderEditor();
      });
    }

    pane.querySelectorAll("input, select, textarea").forEach((el) => {
      if (["en-f-mode", "en-f-rig-en", "en-f-int-en", "en-f-egg-en", "en-f-anim-model"].includes(el.id)) return;
      el.addEventListener("input", sync);
      el.addEventListener("change", sync);
    });

    const texGen = pane.querySelector("#en-tex-gen");
    if (texGen) {
      texGen.onclick = async () => {
        this._collectDraft(pane);
        try {
          const res = await this.bridge.generatePlaceholderTexture(`entity_${this.draft.id || "mob"}`, "");
          this.textures = res.textures || this.textures;
          this.draft.display_rig.texture = res.id;
          await this.cb.onMutated();
          this._renderEditor();
          this.cb.onToast(`Generated 16×16 model texture ${res.id}`);
        } catch (err) {
          this.cb.onToast(`Generate failed: ${err.message}`);
        }
      };
    }

    const addAttr = pane.querySelector("#en-btn-add-attr");
    if (addAttr) {
      addAttr.onclick = () => {
        this._collectDraft(pane);
        this.draft.attributes.push({ id: "minecraft:attack_damage", base: 8.0 });
        this._renderEditor();
      };
    }
    pane.querySelectorAll(".en-am-del").forEach((btn) => {
      btn.onclick = () => {
        this._collectDraft(pane);
        const idx = parseInt(btn.closest(".en-attr-row").dataset.attrIdx, 10);
        this.draft.attributes.splice(idx, 1);
        this._renderEditor();
      };
    });

    const addEq = pane.querySelector("#en-btn-add-eq");
    if (addEq) {
      addEq.onclick = () => {
        this._collectDraft(pane);
        const used = new Set((this.draft.equipment || []).map((e) => e.slot));
        const nextSlot = (this.schema.equip_slots || []).find((s) => !used.has(s));
        if (!nextSlot) {
          this.cb.onToast("All equipment slots already assigned!");
          return;
        }
        const defaultItem = this.schema.custom_items?.[0]?.id || "minecraft:diamond_sword";
        this.draft.equipment.push({ slot: nextSlot, item: defaultItem, drop_chance: 0.0 });
        this._renderEditor();
      };
    }
    pane.querySelectorAll(".en-eq-del").forEach((btn) => {
      btn.onclick = () => {
        this._collectDraft(pane);
        const idx = parseInt(btn.closest(".en-eq-row").dataset.eqIdx, 10);
        this.draft.equipment.splice(idx, 1);
        this._renderEditor();
      };
    });

    pane.querySelector("#en-btn-add-listener").onclick = () => {
      this._collectDraft(pane);
      const used = new Set((this.draft.listeners || []).map((l) => l.hook));
      const nextHook = (this.schema.hook_types || []).find((h) => !used.has(h.id))?.id;
      if (!nextHook) {
        this.cb.onToast("All entity lifecycle hooks already attached!");
        return;
      }
      this.draft.listeners.push({
        hook: nextHook,
        enabled: true,
        cooldown_ticks: 0,
        handler: `${this.namespace}:entities/${this.draft.id}/${nextHook}`,
      });
      this._renderEditor();
    };

    pane.querySelectorAll(".en-l-hook").forEach((sel) => {
      sel.addEventListener("change", () => {
        this._collectDraft(pane);
        const idx = parseInt(sel.closest(".it-listener-card").dataset.lIdx, 10);
        const l = this.draft.listeners[idx];
        if (l) l.handler = `${this.namespace}:entities/${this.draft.id}/${l.hook}`;
        this._renderEditor();
      });
    });

    pane.querySelectorAll(".en-l-del").forEach((btn) => {
      btn.onclick = () => {
        this._collectDraft(pane);
        const idx = parseInt(btn.closest(".it-listener-card").dataset.lIdx, 10);
        this.draft.listeners.splice(idx, 1);
        this._renderEditor();
      };
    });

    pane.querySelectorAll(".en-l-open").forEach((btn) => {
      btn.onclick = () => {
        const idx = parseInt(btn.closest(".it-listener-card").dataset.lIdx, 10);
        const l = this.draft.listeners[idx];
        if (l && l.handler_path) this.cb.onOpenFile(l.handler_path);
      };
    });

    pane.querySelector("#en-btn-copy-summon").onclick = async () => {
      const cmd = this.lastPreview?.summon_command || "";
      if (!cmd) return;
      try {
        await navigator.clipboard.writeText("/" + cmd);
        this.cb.onToast("Copied /summon command to clipboard!");
      } catch {
        this.cb.onToast(cmd);
      }
    };

    pane.querySelector("#en-btn-save").onclick = async () => {
      this._collectDraft(pane);
      try {
        const res = await this.bridge.saveEntity(this.draft);
        await this.cb.onMutated();
        await this.reload(res.entity.id);
        this.cb.onToast(`Saved entity '${res.entity.id}' & synced ${res.written.length} files`);
      } catch (err) {
        this.cb.onToast(`Save entity error: ${err.message}`);
      }
    };

    const openSummon = pane.querySelector("#en-btn-open-summon");
    if (openSummon) {
      openSummon.onclick = () => {
        this.cb.onOpenFile(`datapack/data/${this.namespace}/function/_mcide/entities/summon_${this.draft.id}.mcfunction`);
      };
    }
    const ejectBtn = pane.querySelector("#en-btn-eject");
    if (ejectBtn) {
      ejectBtn.onclick = async () => {
        if (await this.cb.onEject?.("entity", this.draft.id)) {
          this.selectedId = null;
          this.draft = null;
          await this.refresh();
        }
      };
    }

    const delBtn = pane.querySelector("#en-btn-delete");
    if (delBtn) {
      delBtn.onclick = async () => {
        if (!confirm(`Delete custom entity '${this.draft.id}'?\n\nRemoves _mcide/entities/ plumbing & lifecycle event wiring; keeps your .mcfunction handlers safe.`)) {
          return;
        }
        try {
          await this.bridge.deleteEntity(this.draft.id);
          this.selectedId = null;
          this.draft = null;
          await this.cb.onMutated();
          await this.reload(null);
          this.cb.onToast("Deleted custom entity");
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
    const body = this.root.querySelector("#en-preview-body");
    if (!body || !this.draft) return;
    try {
      const prev = await this.bridge.previewEntity(this.draft);
      this.lastPreview = prev;
      let html = "";
      for (const [fpath, content] of Object.entries(prev.datapack_files || {})) {
        const shortPath = fpath.replace(/^datapack\/data\//, "DP: ");
        html += `
          <div class="prev-block">
            <div class="prev-file">${esc(shortPath)} <span class="gen-tag">DP</span></div>
            <pre class="prev-code">${esc(content.trim())}</pre>
          </div>
        `;
      }
      for (const [fpath, content] of Object.entries(prev.resourcepack_files || {})) {
        const shortPath = fpath.replace(/^resourcepack\/assets\//, "RP: ");
        html += `
          <div class="prev-block prev-rp">
            <div class="prev-file">${esc(shortPath)} <span class="mech-pill mech-tick">RP</span></div>
            <pre class="prev-code">${esc(content.trim())}</pre>
          </div>
        `;
      }
      body.innerHTML = html;
    } catch (err) {
      body.innerHTML = `<div class="problems-empty">Preview error: ${esc(err.message)}</div>`;
    }
  }
}
