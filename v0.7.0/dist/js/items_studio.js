/**
 * PackFlux Milestone 3 — Custom Item Studio UI
 * Texture upload/picker + 16x16 placeholder generator, 1.21.11 item components,
 * attribute modifiers, equippable/slot selection menus, per-item event listeners,
 * and live DP+RP generated file preview.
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

export class ItemsStudio {
  constructor(bridge, callbacks) {
    this.bridge = bridge;
    this.cb = callbacks; // { onOpenFile(path), onMutated(), onToast(msg) }
    this.root = document.getElementById("view-items");
    this.namespace = "mypack";
    this.schema = null;
    this.items = [];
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
      const data = await this.bridge.listItems();
      this.namespace = data.namespace || "mypack";
      this.schema = data.schema || {};
      this.items = data.items || [];
      this.textures = data.textures || [];

      if (selectId !== undefined) {
        this.selectedId = selectId;
      } else if (this.selectedId && this.selectedId !== "__new__") {
        if (!this.items.some((i) => i.id === this.selectedId)) {
          this.selectedId = this.items.length ? this.items[0].id : null;
        }
      } else if (!this.selectedId && this.items.length) {
        this.selectedId = this.items[0].id;
      }

      if (this.selectedId && this.selectedId !== "__new__") {
        const found = this.items.find((i) => i.id === this.selectedId);
        this.draft = found ? structuredClone(found) : null;
      } else if (this.selectedId === "__new__" && !this.draft) {
        this.draft = this._makeDefaultDraft();
      } else if (!this.selectedId) {
        this.draft = null;
      }

      this._renderList();
      this._renderEditor();
    } catch (err) {
      this.cb.onToast(`Items load error: ${err.message}`);
    }
  }

  _makeDefaultDraft() {
    const idx = this.items.length + 1;
    const id = `custom_item_${idx}`;
    return {
      id,
      name: `Custom Item ${idx}`,
      name_color: "gold",
      name_bold: false,
      lore: ["Forged with PackFlux 1.21.11"],
      lore_color: "gray",
      base_item: "minecraft:carrot_on_a_stick",
      rarity: "rare",
      use_custom_model: true,
      texture: `${this.namespace}:item/${id}`,
      model_parent: "minecraft:item/handheld",
      max_stack_size: 1,
      max_damage: 0,
      unbreakable: false,
      glint: "default",
      glider: false,
      hide_tooltip: false,
      use_cooldown_seconds: 0,
      use_cooldown_group: `${this.namespace}:${id}`,
      extra_custom_data: "",
      attribute_modifiers: [],
      equippable: {
        enabled: false,
        slot: "head",
        equip_sound: "minecraft:item.armor.equip_diamond",
        asset_id: "",
        camera_overlay: "",
        dispensable: true,
        swappable: true,
        damage_on_hurt: true,
        equip_on_interact: false,
      },
      consumable: {
        enabled: false,
        consume_seconds: 1.6,
        animation: "eat",
        has_consume_particles: true,
        food_enabled: false,
        nutrition: 4,
        saturation: 2.4,
        can_always_eat: true,
      },
      combat: {
        weapon_enabled: false,
        item_damage_per_attack: 1,
        disable_blocking_for_seconds: 0,
        swing_type: "",
        swing_duration: 6,
        attack_range_enabled: false,
        min_reach: 0,
        max_reach: 4.5,
        hitbox_margin: 0.3,
      },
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
            <span>CUSTOM ITEMS</span>
            <button class="btn btn-primary btn-xs" id="it-btn-new">+ New Item</button>
          </div>
          <div class="studio-list" id="it-list"></div>
        </div>

        <div class="studio-form-pane" id="it-form-pane"></div>

        <div class="studio-preview-pane">
          <div class="studio-pane-header">
            <span>GENERATED DP + RP FILES</span>
            <span class="badge-mini">1.21.11 Vanilla</span>
          </div>
          <div class="studio-preview-body" id="it-preview-body">
            <div class="problems-empty">Select or create a custom item to inspect generated files.</div>
          </div>
        </div>
      </div>
    `;

    this.root.querySelector("#it-btn-new").onclick = () => {
      this.selectedId = "__new__";
      this.draft = this._makeDefaultDraft();
      this._renderList();
      this._renderEditor();
    };
  }

  _renderList() {
    const el = this.root.querySelector("#it-list");
    if (!el) return;
    el.innerHTML = "";

    if (!this.items.length && this.selectedId !== "__new__") {
      el.innerHTML = `
        <div class="studio-empty-list">
          <p>No custom items yet.</p>
          <p class="hint">Click <strong>+ New Item</strong> to wire a texture, 1.21.11 item components, attribute modifiers, equippable slot, and per-item <code>.mcfunction</code> hooks.</p>
        </div>
      `;
      return;
    }

    if (this.selectedId === "__new__" && this.draft) {
      const card = document.createElement("div");
      card.className = "ev-card selected is-draft";
      card.innerHTML = `
        <div class="ev-card-top">
          <span class="ev-card-name">${esc(this.draft.name || "New Item")}</span>
          <span class="mech-pill mech-draft">NEW</span>
        </div>
        <div class="ev-card-sub">${esc(this.draft.base_item)}</div>
      `;
      el.appendChild(card);
    }

    for (const it of this.items) {
      const b64 = this._findTextureB64(it.texture);
      const thumbHtml = b64
        ? `<img class="item-thumb" src="data:image/png;base64,${b64}" alt="" />`
        : `<div class="item-thumb item-thumb-empty">?</div>`;
      const nameColor = MC_COLOR_CSS[it.name_color] || "#e4eaf5";
      const hookCount = (it.listeners || []).length;

      const card = document.createElement("div");
      card.className = `ev-card${it.id === this.selectedId ? " selected" : ""}`;
      card.innerHTML = `
        <div class="it-card-row">
          ${thumbHtml}
          <div class="it-card-info">
            <div class="ev-card-top">
              <span class="ev-card-name" style="color:${nameColor}">${esc(it.name)}</span>
              ${hookCount ? `<span class="mech-pill mech-adv">${hookCount} ⚡</span>` : ""}
            </div>
            <div class="ev-card-sub">${esc(this.namespace)}:${esc(it.id)}</div>
            <div class="ev-handler-id">${esc(it.base_item.replace("minecraft:", ""))}</div>
          </div>
        </div>
      `;
      card.addEventListener("click", () => {
        this.selectedId = it.id;
        this.draft = structuredClone(it);
        this._renderList();
        this._renderEditor();
      });
      el.appendChild(card);
    }
  }

  _renderEditor() {
    const pane = this.root.querySelector("#it-form-pane");
    if (!pane) return;

    if (!this.draft) {
      pane.innerHTML = `
        <div class="empty-state">
          <div class="empty-card">
            <span class="badge badge-mc">Milestone 3</span>
            <h2 style="margin-top:10px">Custom Item Studio</h2>
            <p>Upload or pick a texture, configure 1.21.11 item components, attribute modifiers, equippable slots, and attach per-item <code>.mcfunction</code> event listeners—generating clean DP + RP boilerplate automatically.</p>
            <button class="btn btn-primary" id="it-empty-create">+ Create First Custom Item</button>
          </div>
        </div>
      `;
      pane.querySelector("#it-empty-create").onclick = () => {
        this.selectedId = "__new__";
        this.draft = this._makeDefaultDraft();
        this._renderList();
        this._renderEditor();
      };
      this.root.querySelector("#it-preview-body").innerHTML =
        '<div class="problems-empty">Select or create a custom item to inspect generated files.</div>';
      return;
    }

    const d = this.draft;
    const sc = this.schema || {};
    const isExisting = this.selectedId !== "__new__";
    const texB64 = this._findTextureB64(d.texture);
    const texImg = texB64
      ? `<img id="it-tex-img" src="data:image/png;base64,${texB64}" alt="Item texture" />`
      : `<div class="it-tex-placeholder" id="it-tex-img">16×16<br/><small>Auto PNG on save</small></div>`;

    const opts = (arr, cur) =>
      (arr || []).map((v) => `<option value="${esc(v)}"${v === cur ? " selected" : ""}>${esc(v)}</option>`).join("");

    // Render Attribute Modifiers rows
    const attrRowsHtml = (d.attribute_modifiers || [])
      .map(
        (am, i) => `
        <div class="it-dyn-row it-attr-row" data-attr-idx="${i}">
          <select class="it-am-type">${opts(sc.attributes, am.type)}</select>
          <input type="number" step="0.1" class="it-am-amount" value="${esc(am.amount)}" placeholder="Amt" />
          <select class="it-am-op">${opts(sc.attr_operations, am.operation)}</select>
          <select class="it-am-slot">${opts(sc.attr_slots, am.slot)}</select>
          <button type="button" class="icon-btn it-am-del" title="Remove modifier">✕</button>
        </div>`
      )
      .join("");

    // Render Per-Item Event Listeners rows
    const hookOpts = (cur) =>
      (sc.hook_types || [])
        .map((h) => `<option value="${esc(h.id)}"${h.id === cur ? " selected" : ""}>${esc(h.label)}</option>`)
        .join("");

    const listenerRowsHtml = (d.listeners || [])
      .map(
        (l, i) => `
        <div class="it-listener-card" data-l-idx="${i}">
          <div class="it-listener-top">
            <select class="it-l-hook">${hookOpts(l.hook)}</select>
            ${l.hook === "on_tick" || l.hook === "on_use" ? `<select class="it-l-slot" title="Item slot">${opts(["mainhand", "offhand", "head", "chest", "legs", "feet", "body"], l.slot || "mainhand")}</select>` : ""}
            <input type="number" min="0" class="it-l-cd" value="${esc(l.cooldown_ticks || 0)}" title="Cooldown ticks" placeholder="CD ticks" />
            ${isExisting ? `<button type="button" class="btn-mini it-l-open" title="Open .mcfunction handler">Code →</button>` : ""}
            <button type="button" class="icon-btn it-l-del" title="Remove listener">✕</button>
          </div>
          <div class="it-listener-bottom">
            <input type="text" class="it-l-handler" value="${esc(l.handler)}" placeholder="${esc(this.namespace)}:items/${esc(d.id)}/${esc(l.hook)}" />
          </div>
        </div>`
      )
      .join("");

    pane.innerHTML = `
      <div class="ev-form-scroll">
        <div class="ev-form-header">
          <div>
            <h3 style="color:${MC_COLOR_CSS[d.name_color] || "#e4eaf5"}">${isExisting ? esc(d.name) : "New Custom Item"}</h3>
            <span class="ev-header-sub">Give: <code>function ${esc(this.namespace)}:_mcide/items/give_${esc(d.id)}</code></span>
          </div>
          <button type="button" class="btn btn-xs" id="it-btn-copy-give" title="Copy raw /give command">Copy /give</button>
        </div>

        <!-- 1. Identity & Texture -->
        <div class="ev-section">
          <div class="ev-section-title"><span>IDENTITY &amp; TEXTURE (RESOURCEPACK)</span></div>
          <div class="it-identity-top">
            <div class="it-tex-box">
              <div class="it-tex-stage">${texImg}</div>
              <label class="btn btn-xs it-upload-lbl">
                Upload PNG
                <input type="file" id="it-tex-upload" accept=".png" class="hidden" />
              </label>
              <button type="button" class="btn btn-xs" id="it-tex-gen">Gen 16×16</button>
            </div>
            <div class="it-identity-fields">
              <div class="ev-grid-2">
                <label class="field">
                  <span>Display Name</span>
                  <input type="text" id="it-f-name" value="${esc(d.name)}" />
                </label>
                <label class="field">
                  <span>Item ID <small>(lowercase)</small></span>
                  <input type="text" id="it-f-id" value="${esc(d.id)}"${isExisting ? " readonly" : ""} />
                </label>
                <label class="field">
                  <span>Base Vanilla Item</span>
                  <input type="text" id="it-f-base" list="it-base-datalist" value="${esc(d.base_item)}" />
                  <datalist id="it-base-datalist">
                    ${(sc.base_items || []).map((b) => `<option value="${esc(b)}"></option>`).join("")}
                  </datalist>
                </label>
                <label class="field">
                  <span>Rarity</span>
                  <select id="it-f-rarity">${opts(sc.rarities, d.rarity)}</select>
                </label>
              </div>
              <div class="ev-grid-3">
                <label class="field">
                  <span>Name Color</span>
                  <select id="it-f-name-color">${opts(sc.text_colors, d.name_color)}</select>
                </label>
                <label class="field">
                  <span>Model Parent</span>
                  <select id="it-f-parent">
                    <option value="minecraft:item/handheld"${d.model_parent === "minecraft:item/handheld" ? " selected" : ""}>handheld (sword/tool)</option>
                    <option value="minecraft:item/generated"${d.model_parent === "minecraft:item/generated" ? " selected" : ""}>generated (flat item)</option>
                  </select>
                </label>
                <label class="checkbox-field" style="align-self:end;padding-bottom:6px">
                  <input type="checkbox" id="it-f-bold"${d.name_bold ? " checked" : ""} />
                  <span>Bold Name</span>
                </label>
              </div>
            </div>
          </div>

          <div class="ev-grid-2">
            <label class="field">
              <span>Texture Resource ID <small>(pick existing or upload)</small></span>
              <input type="text" id="it-f-texture" list="it-tex-datalist" value="${esc(d.texture)}" />
              <datalist id="it-tex-datalist">
                ${this.textures.map((t) => `<option value="${esc(t.id)}"></option>`).join("")}
              </datalist>
            </label>
            <label class="checkbox-field" style="align-self:end;padding-bottom:6px">
              <input type="checkbox" id="it-f-custom-model"${d.use_custom_model ? " checked" : ""} />
              <span>Generate RP <code>items/${esc(d.id)}.json</code> + model</span>
            </label>
          </div>

          <div class="ev-grid-2">
            <label class="field">
              <span>Lore Lines <small>(one per line)</small></span>
              <textarea id="it-f-lore" rows="2" class="ev-json-box">${esc((d.lore || []).join("\n"))}</textarea>
            </label>
            <label class="field">
              <span>Lore Color</span>
              <select id="it-f-lore-color">${opts(sc.text_colors, d.lore_color)}</select>
            </label>
          </div>
        </div>

        <!-- 2. Core 1.21.11 Item Components -->
        <div class="ev-section">
          <div class="ev-section-title"><span>ITEM ATTRIBUTES &amp; COMPONENTS (1.21.11)</span></div>
          <div class="ev-grid-3">
            <label class="field">
              <span>Max Stack Size <small>(1..99)</small></span>
              <input type="number" min="1" max="99" id="it-f-stack" value="${esc(d.max_stack_size)}" />
            </label>
            <label class="field">
              <span>Max Durability <small>(0 = none)</small></span>
              <input type="number" min="0" id="it-f-damage" value="${esc(d.max_damage)}" />
            </label>
            <label class="field">
              <span>Enchantment Glint</span>
              <select id="it-f-glint">
                <option value="default"${d.glint === "default" ? " selected" : ""}>Default</option>
                <option value="on"${d.glint === "on" ? " selected" : ""}>Force Glint On</option>
                <option value="off"${d.glint === "off" ? " selected" : ""}>Force Glint Off</option>
              </select>
            </label>
          </div>
          <div class="ev-grid-2">
            <label class="field">
              <span>Use Cooldown (sec) <small>(0 = none)</small></span>
              <input type="number" min="0" step="0.1" id="it-f-ucd" value="${esc(d.use_cooldown_seconds)}" />
            </label>
            <label class="field">
              <span>Cooldown Group ID</span>
              <input type="text" id="it-f-ucd-group" value="${esc(d.use_cooldown_group)}" />
            </label>
          </div>
          <div class="it-checks-row">
            <label class="checkbox-field"><input type="checkbox" id="it-f-unbreakable"${d.unbreakable ? " checked" : ""} /><span>Unbreakable</span></label>
            <label class="checkbox-field"><input type="checkbox" id="it-f-glider"${d.glider ? " checked" : ""} /><span>Elytra Glider</span></label>
            <label class="checkbox-field"><input type="checkbox" id="it-f-hidetip"${d.hide_tooltip ? " checked" : ""} /><span>Hide Tooltip</span></label>
          </div>

          <!-- 1.21.11 Combat / Swing / Reach -->
          <div class="ev-grid-3">
            <label class="field">
              <span>1.21.11 Swing Animation</span>
              <select id="it-f-swing">
                <option value=""${!d.combat.swing_type ? " selected" : ""}>Default</option>
                ${opts(sc.swing_types, d.combat.swing_type)}
              </select>
            </label>
            <label class="field">
              <span>Swing Duration (ticks)</span>
              <input type="number" min="1" id="it-f-swing-dur" value="${esc(d.combat.swing_duration)}" />
            </label>
            <label class="checkbox-field" style="align-self:end;padding-bottom:6px">
              <input type="checkbox" id="it-f-range-en"${d.combat.attack_range_enabled ? " checked" : ""} />
              <span>Custom Attack Reach</span>
            </label>
          </div>
          ${d.combat.attack_range_enabled ? `
            <div class="ev-grid-3">
              <label class="field"><span>Min Reach</span><input type="number" step="0.1" id="it-f-min-reach" value="${esc(d.combat.min_reach)}" /></label>
              <label class="field"><span>Max Reach</span><input type="number" step="0.1" id="it-f-max-reach" value="${esc(d.combat.max_reach)}" /></label>
              <label class="field"><span>Hitbox Margin</span><input type="number" step="0.05" id="it-f-hitbox" value="${esc(d.combat.hitbox_margin)}" /></label>
            </div>
          ` : ""}
        </div>

        <!-- 3. Attribute Modifiers Menu -->
        <div class="ev-section">
          <div class="ev-section-title">
            <span>ATTRIBUTE MODIFIERS</span>
            <button type="button" class="btn btn-xs" id="it-btn-add-attr">+ Add Modifier</button>
          </div>
          ${(d.attribute_modifiers || []).length ? `
            <div class="it-attr-head"><span>Attribute</span><span>Amount</span><span>Operation</span><span>Slot</span><span></span></div>
            <div id="it-attr-list">${attrRowsHtml}</div>
          ` : `<p class="hint">No attribute modifiers. Click <strong>+ Add Modifier</strong> for custom damage, speed, max health, scale, reach, armor, etc.</p>`}
        </div>

        <!-- 4. Equippable & Slot Selection Menu -->
        <div class="ev-section">
          <div class="ev-section-title">
            <span>EQUIPPABLE &amp; SLOT MENU</span>
            <label class="ev-toggle">
              <input type="checkbox" id="it-f-eq-en"${d.equippable.enabled ? " checked" : ""} />
              <span>Enable Equippable</span>
            </label>
          </div>
          ${d.equippable.enabled ? `
            <div class="ev-grid-2">
              <label class="field">
                <span>Equipment Slot</span>
                <select id="it-f-eq-slot">${opts(sc.equip_slots, d.equippable.slot)}</select>
              </label>
              <label class="field">
                <span>Equip Sound</span>
                <input type="text" id="it-f-eq-sound" list="it-eq-sound-list" value="${esc(d.equippable.equip_sound)}" />
                <datalist id="it-eq-sound-list">${(sc.equip_sounds || []).map((s) => `<option value="${esc(s)}"></option>`).join("")}</datalist>
              </label>
              <label class="field">
                <span>Armor Asset ID <small>(optional)</small></span>
                <input type="text" id="it-f-eq-asset" value="${esc(d.equippable.asset_id)}" placeholder="${esc(this.namespace)}:custom_armor" />
              </label>
              <label class="field">
                <span>Camera Overlay Texture <small>(head slot, optional)</small></span>
                <input type="text" id="it-f-eq-overlay" value="${esc(d.equippable.camera_overlay)}" placeholder="${esc(this.namespace)}:misc/visor" />
              </label>
            </div>
            <div class="it-checks-row">
              <label class="checkbox-field"><input type="checkbox" id="it-f-eq-disp"${d.equippable.dispensable ? " checked" : ""} /><span>Dispensable</span></label>
              <label class="checkbox-field"><input type="checkbox" id="it-f-eq-swap"${d.equippable.swappable ? " checked" : ""} /><span>Right-Click Swappable</span></label>
              <label class="checkbox-field"><input type="checkbox" id="it-f-eq-dmg"${d.equippable.damage_on_hurt ? " checked" : ""} /><span>Damage on Hurt</span></label>
              <label class="checkbox-field"><input type="checkbox" id="it-f-eq-int"${d.equippable.equip_on_interact ? " checked" : ""} /><span>Equip on Mob Interact</span></label>
            </div>
          ` : `<p class="hint">Enable to make any item wearable in Head, Chest, Legs, Feet, Body, or Saddle slots.</p>`}
        </div>

        <!-- 5. Consumable & Food Menu -->
        <div class="ev-section">
          <div class="ev-section-title">
            <span>CONSUMABLE &amp; FOOD</span>
            <label class="ev-toggle">
              <input type="checkbox" id="it-f-cons-en"${d.consumable.enabled ? " checked" : ""} />
              <span>Enable Consumable</span>
            </label>
          </div>
          ${d.consumable.enabled ? `
            <div class="ev-grid-3">
              <label class="field">
                <span>Consume Seconds</span>
                <input type="number" min="0.05" step="0.1" id="it-f-cons-sec" value="${esc(d.consumable.consume_seconds)}" />
              </label>
              <label class="field">
                <span>Animation</span>
                <select id="it-f-cons-anim">${opts(sc.consume_animations, d.consumable.animation)}</select>
              </label>
              <label class="checkbox-field" style="align-self:end;padding-bottom:6px">
                <input type="checkbox" id="it-f-cons-part"${d.consumable.has_consume_particles ? " checked" : ""} />
                <span>Particles</span>
              </label>
            </div>
            <label class="checkbox-field">
              <input type="checkbox" id="it-f-food-en"${d.consumable.food_enabled ? " checked" : ""} />
              <span>Also restore Hunger / Saturation (<code>minecraft:food</code>)</span>
            </label>
            ${d.consumable.food_enabled ? `
              <div class="ev-grid-3">
                <label class="field"><span>Nutrition</span><input type="number" min="0" id="it-f-food-nut" value="${esc(d.consumable.nutrition)}" /></label>
                <label class="field"><span>Saturation</span><input type="number" min="0" step="0.1" id="it-f-food-sat" value="${esc(d.consumable.saturation)}" /></label>
                <label class="checkbox-field" style="align-self:end;padding-bottom:6px"><input type="checkbox" id="it-f-food-always"${d.consumable.can_always_eat ? " checked" : ""} /><span>Can Always Eat</span></label>
              </div>
            ` : ""}
          ` : `<p class="hint">Enable to make any item edible or drinkable (pairs great with the <strong>On Consume</strong> event listener below).</p>`}
        </div>

        <!-- 6. Per-Item Event Listeners -->
        <div class="ev-section">
          <div class="ev-section-title">
            <span>ITEM EVENT LISTENERS (WIRED TO .mcfunction)</span>
            <button type="button" class="btn btn-xs" id="it-btn-add-listener">+ Add Listener</button>
          </div>
          ${(d.listeners || []).length
            ? `<div id="it-listeners-list" class="it-listeners-list">${listenerRowsHtml}</div>`
            : `<p class="hint">Attach right-click, consume, attack, kill, block-use, or held-tick listeners pre-filtered to <code>{${esc(this.namespace)}:{id:"${esc(d.id)}"}}</code>.</p>`}
        </div>

        <div class="ev-actions-bar">
          <button class="btn btn-primary" id="it-btn-save">Save &amp; Generate Item</button>
          ${isExisting ? `<button class="btn" id="it-btn-open-give">Inspect Give</button>` : ""}
          ${isExisting ? `<button class="btn" id="it-btn-eject" title="Convert to 100% user-owned raw .mcfunction files and stop studio management">Eject to Code</button>` : ""}
          ${isExisting ? `<button class="btn btn-danger" id="it-btn-delete">Delete Item</button>` : ""}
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
    d.name = val("#it-f-name", d.name);
    d.id = val("#it-f-id", d.id);
    d.base_item = val("#it-f-base", d.base_item);
    d.rarity = val("#it-f-rarity", d.rarity);
    d.name_color = val("#it-f-name-color", d.name_color);
    d.name_bold = chk("#it-f-bold", d.name_bold);
    d.model_parent = val("#it-f-parent", d.model_parent);
    d.texture = val("#it-f-texture", d.texture);
    d.use_custom_model = chk("#it-f-custom-model", d.use_custom_model);
    const loreRaw = val("#it-f-lore", (d.lore || []).join("\n"));
    d.lore = loreRaw.split("\n").filter((l) => l.trim());
    d.lore_color = val("#it-f-lore-color", d.lore_color);
    d.max_stack_size = parseInt(val("#it-f-stack", String(d.max_stack_size)), 10) || 1;
    d.max_damage = parseInt(val("#it-f-damage", String(d.max_damage)), 10) || 0;
    d.glint = val("#it-f-glint", d.glint);
    d.use_cooldown_seconds = parseFloat(val("#it-f-ucd", String(d.use_cooldown_seconds))) || 0;
    d.use_cooldown_group = val("#it-f-ucd-group", d.use_cooldown_group);
    d.unbreakable = chk("#it-f-unbreakable", d.unbreakable);
    d.glider = chk("#it-f-glider", d.glider);
    d.hide_tooltip = chk("#it-f-hidetip", d.hide_tooltip);

    d.combat.swing_type = val("#it-f-swing", d.combat.swing_type);
    d.combat.swing_duration = parseInt(val("#it-f-swing-dur", String(d.combat.swing_duration)), 10) || 6;
    d.combat.attack_range_enabled = chk("#it-f-range-en", d.combat.attack_range_enabled);
    if (d.combat.attack_range_enabled) {
      d.combat.min_reach = parseFloat(val("#it-f-min-reach", String(d.combat.min_reach))) || 0;
      d.combat.max_reach = parseFloat(val("#it-f-max-reach", String(d.combat.max_reach))) || 4.5;
      d.combat.hitbox_margin = parseFloat(val("#it-f-hitbox", String(d.combat.hitbox_margin))) || 0.3;
    }

    d.equippable.enabled = chk("#it-f-eq-en", d.equippable.enabled);
    if (d.equippable.enabled) {
      d.equippable.slot = val("#it-f-eq-slot", d.equippable.slot);
      d.equippable.equip_sound = val("#it-f-eq-sound", d.equippable.equip_sound);
      d.equippable.asset_id = val("#it-f-eq-asset", d.equippable.asset_id);
      d.equippable.camera_overlay = val("#it-f-eq-overlay", d.equippable.camera_overlay);
      d.equippable.dispensable = chk("#it-f-eq-disp", d.equippable.dispensable);
      d.equippable.swappable = chk("#it-f-eq-swap", d.equippable.swappable);
      d.equippable.damage_on_hurt = chk("#it-f-eq-dmg", d.equippable.damage_on_hurt);
      d.equippable.equip_on_interact = chk("#it-f-eq-int", d.equippable.equip_on_interact);
    }

    d.consumable.enabled = chk("#it-f-cons-en", d.consumable.enabled);
    if (d.consumable.enabled) {
      d.consumable.consume_seconds = parseFloat(val("#it-f-cons-sec", String(d.consumable.consume_seconds))) || 1.6;
      d.consumable.animation = val("#it-f-cons-anim", d.consumable.animation);
      d.consumable.has_consume_particles = chk("#it-f-cons-part", d.consumable.has_consume_particles);
      d.consumable.food_enabled = chk("#it-f-food-en", d.consumable.food_enabled);
      if (d.consumable.food_enabled) {
        d.consumable.nutrition = parseInt(val("#it-f-food-nut", String(d.consumable.nutrition)), 10) || 4;
        d.consumable.saturation = parseFloat(val("#it-f-food-sat", String(d.consumable.saturation))) || 2.4;
        d.consumable.can_always_eat = chk("#it-f-food-always", d.consumable.can_always_eat);
      }
    }

    // Collect dynamic attribute rows
    pane.querySelectorAll(".it-attr-row").forEach((row) => {
      const idx = parseInt(row.dataset.attrIdx, 10);
      if (d.attribute_modifiers[idx]) {
        d.attribute_modifiers[idx].type = row.querySelector(".it-am-type").value;
        d.attribute_modifiers[idx].amount = parseFloat(row.querySelector(".it-am-amount").value) || 0;
        d.attribute_modifiers[idx].operation = row.querySelector(".it-am-op").value;
        d.attribute_modifiers[idx].slot = row.querySelector(".it-am-slot").value;
      }
    });

    // Collect dynamic listener rows
    pane.querySelectorAll(".it-listener-card").forEach((row) => {
      const idx = parseInt(row.dataset.lIdx, 10);
      if (d.listeners[idx]) {
        d.listeners[idx].hook = row.querySelector(".it-l-hook").value;
        const slotEl = row.querySelector(".it-l-slot");
        if (slotEl) d.listeners[idx].slot = slotEl.value;
        d.listeners[idx].cooldown_ticks = parseInt(row.querySelector(".it-l-cd").value, 10) || 0;
        d.listeners[idx].handler = row.querySelector(".it-l-handler").value.trim();
      }
    });
  }

  _bindFormEvents(pane, isExisting) {
    const sync = () => {
      this._collectDraft(pane);
      this._schedulePreview();
    };

    // Auto-derive ID + texture + cooldown group while typing name on new items
    const nameInp = pane.querySelector("#it-f-name");
    const idInp = pane.querySelector("#it-f-id");
    const texInp = pane.querySelector("#it-f-texture");
    const ucdGrp = pane.querySelector("#it-f-ucd-group");
    if (!isExisting && nameInp && idInp) {
      nameInp.addEventListener("input", () => {
        const slug = nameInp.value.toLowerCase().replace(/[^a-z0-9_.-]+/g, "_").replace(/^_+|_+$/g, "") || "custom_item";
        const oldSlug = idInp.value;
        idInp.value = slug;
        if (texInp && texInp.value === `${this.namespace}:item/${oldSlug}`) {
          texInp.value = `${this.namespace}:item/${slug}`;
        }
        if (ucdGrp && ucdGrp.value === `${this.namespace}:${oldSlug}`) {
          ucdGrp.value = `${this.namespace}:${slug}`;
        }
        sync();
      });
    }

    // Structural toggles re-render form sections
    for (const toggleId of ["#it-f-eq-en", "#it-f-cons-en", "#it-f-food-en", "#it-f-range-en"]) {
      const el = pane.querySelector(toggleId);
      if (el) {
        el.addEventListener("change", () => {
          this._collectDraft(pane);
          this._renderEditor();
        });
      }
    }

    pane.querySelectorAll("input, select, textarea").forEach((el) => {
      if (["it-f-eq-en", "it-f-cons-en", "it-f-food-en", "it-f-range-en", "it-tex-upload"].includes(el.id)) return;
      el.addEventListener("input", sync);
      el.addEventListener("change", sync);
    });

    // Texture upload (PNG -> resourcepack/assets/<ns>/textures/item/<stem>.png)
    const texUpload = pane.querySelector("#it-tex-upload");
    if (texUpload) {
      texUpload.onchange = async () => {
        const file = texUpload.files[0];
        if (!file) return;
        this._collectDraft(pane);
        try {
          const buf = await file.arrayBuffer();
          const bytes = new Uint8Array(buf);
          let bin = "";
          for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
          const res = await this.bridge.uploadItemTexture(file.name, btoa(bin));
          this.textures = res.textures || this.textures;
          this.draft.texture = res.id;
          await this.cb.onMutated();
          this._renderList();
          this._renderEditor();
          this.cb.onToast(`Uploaded texture ${res.id}`);
        } catch (err) {
          this.cb.onToast(`Texture upload failed: ${err.message}`);
        }
      };
    }

    // Generate 16x16 placeholder PNG
    pane.querySelector("#it-tex-gen").onclick = async () => {
      this._collectDraft(pane);
      try {
        const res = await this.bridge.generatePlaceholderTexture(this.draft.id || "custom_item", "");
        this.textures = res.textures || this.textures;
        this.draft.texture = res.id;
        await this.cb.onMutated();
        this._renderList();
        this._renderEditor();
        this.cb.onToast(`Generated 16×16 placeholder ${res.id}`);
      } catch (err) {
        this.cb.onToast(`Generate failed: ${err.message}`);
      }
    };

    // Add/Remove Attribute Modifiers
    pane.querySelector("#it-btn-add-attr").onclick = () => {
      this._collectDraft(pane);
      this.draft.attribute_modifiers.push({
        type: "minecraft:attack_damage",
        amount: 6.0,
        operation: "add_value",
        slot: "mainhand",
      });
      this._renderEditor();
    };
    pane.querySelectorAll(".it-am-del").forEach((btn) => {
      btn.onclick = () => {
        this._collectDraft(pane);
        const idx = parseInt(btn.closest(".it-attr-row").dataset.attrIdx, 10);
        this.draft.attribute_modifiers.splice(idx, 1);
        this._renderEditor();
      };
    });

    // Add/Remove/Open Per-Item Event Listeners
    pane.querySelector("#it-btn-add-listener").onclick = () => {
      this._collectDraft(pane);
      const used = new Set((this.draft.listeners || []).map((l) => l.hook));
      const nextHook = (this.schema.hook_types || []).find((h) => !used.has(h.id))?.id || "on_use";
      if (used.has(nextHook)) {
        this.cb.onToast("All item hook types already attached!");
        return;
      }
      this.draft.listeners.push({
        hook: nextHook,
        enabled: true,
        slot: "mainhand",
        cooldown_ticks: 0,
        handler: `${this.namespace}:items/${this.draft.id}/${nextHook}`,
      });
      this._renderEditor();
    };

    pane.querySelectorAll(".it-l-hook").forEach((sel) => {
      sel.addEventListener("change", () => {
        this._collectDraft(pane);
        const idx = parseInt(sel.closest(".it-listener-card").dataset.lIdx, 10);
        const l = this.draft.listeners[idx];
        if (l) l.handler = `${this.namespace}:items/${this.draft.id}/${l.hook}`;
        this._renderEditor();
      });
    });

    pane.querySelectorAll(".it-l-del").forEach((btn) => {
      btn.onclick = () => {
        this._collectDraft(pane);
        const idx = parseInt(btn.closest(".it-listener-card").dataset.lIdx, 10);
        this.draft.listeners.splice(idx, 1);
        this._renderEditor();
      };
    });

    pane.querySelectorAll(".it-l-open").forEach((btn) => {
      btn.onclick = () => {
        const idx = parseInt(btn.closest(".it-listener-card").dataset.lIdx, 10);
        const l = this.draft.listeners[idx];
        if (l && l.handler_path) this.cb.onOpenFile(l.handler_path);
      };
    });

    // Copy raw /give command
    pane.querySelector("#it-btn-copy-give").onclick = async () => {
      const cmd = this.lastPreview?.give_command || "";
      if (!cmd) return;
      try {
        await navigator.clipboard.writeText("/" + cmd);
        this.cb.onToast("Copied /give command to clipboard!");
      } catch {
        this.cb.onToast(cmd);
      }
    };

    // Save & Generate Item
    pane.querySelector("#it-btn-save").onclick = async () => {
      this._collectDraft(pane);
      try {
        const res = await this.bridge.saveItem(this.draft);
        await this.cb.onMutated();
        await this.reload(res.item.id);
        this.cb.onToast(`Saved item '${res.item.id}' & synced ${res.written.length} DP+RP files`);
      } catch (err) {
        this.cb.onToast(`Save item error: ${err.message}`);
      }
    };

    const openGive = pane.querySelector("#it-btn-open-give");
    if (openGive) {
      openGive.onclick = () => {
        this.cb.onOpenFile(`datapack/data/${this.namespace}/function/_mcide/items/give_${this.draft.id}.mcfunction`);
      };
    }
    const ejectBtn = pane.querySelector("#it-btn-eject");
    if (ejectBtn) {
      ejectBtn.onclick = async () => {
        if (await this.cb.onEject?.("item", this.draft.id)) {
          this.selectedId = null;
          this.draft = null;
          await this.refresh();
        }
      };
    }

    const delBtn = pane.querySelector("#it-btn-delete");
    if (delBtn) {
      delBtn.onclick = async () => {
        if (!confirm(`Delete custom item '${this.draft.id}'?\n\nRemoves _mcide/items/ plumbing & item event wiring; keeps your .mcfunction handlers and PNG textures safe.`)) {
          return;
        }
        try {
          await this.bridge.deleteItem(this.draft.id);
          this.selectedId = null;
          this.draft = null;
          await this.cb.onMutated();
          await this.reload(null);
          this.cb.onToast("Deleted custom item");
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
    const body = this.root.querySelector("#it-preview-body");
    if (!body || !this.draft) return;
    try {
      const prev = await this.bridge.previewItem(this.draft);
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
