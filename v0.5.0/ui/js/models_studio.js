/**
 * PackForge v0.5.0 — 3D Model & Keyframe Animation Studio
 * Zero-dependency interactive 3D viewport (quaternion hierarchical FK matching core/models_anim.py 1:1),
 * bone/cube editor, keyframe timeline & scrubber, and live 1.21.11 DP+RP preview.
 */

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// =====================================================================
// 3D Quaternion & Hierarchical FK Math (1:1 parity with core/models_anim.py)
// =====================================================================
function eulerDegToQuat(rx, ry, rz) {
  const hx = (rx * Math.PI) / 360;
  const hy = (ry * Math.PI) / 360;
  const hz = (rz * Math.PI) / 360;
  const cx = Math.cos(hx), sx = Math.sin(hx);
  const cy = Math.cos(hy), sy = Math.sin(hy);
  const cz = Math.cos(hz), sz = Math.sin(hz);
  const qx = sx * cy * cz - cx * sy * sz;
  const qy = cx * sy * cz + sx * cy * sz;
  const qz = cx * cy * sz - sx * sy * cz;
  const qw = cx * cy * cz + sx * sy * sz;
  const n = Math.hypot(qx, qy, qz, qw) || 1;
  return [qx / n, qy / n, qz / n, qw / n];
}

function quatMul(a, b) {
  const [ax, ay, az, aw] = a;
  const [bx, by, bz, bw] = b;
  const x = aw * bx + ax * bw + ay * bz - az * by;
  const y = aw * by - ax * bz + ay * bw + az * bx;
  const z = aw * bz + ax * by - ay * bx + az * bw;
  const w = aw * bw - ax * bx - ay * by - az * bz;
  const n = Math.hypot(x, y, z, w) || 1;
  return [x / n, y / n, z / n, w / n];
}

function quatRotVec(q, v) {
  const [qx, qy, qz, qw] = q;
  const [vx, vy, vz] = v;
  const tx = 2 * (qy * vz - qz * vy);
  const ty = 2 * (qz * vx - qx * vz);
  const tz = 2 * (qx * vy - qy * vx);
  return [
    vx + qw * tx + (qy * tz - qz * ty),
    vy + qw * ty + (qz * tx - qx * tz),
    vz + qw * tz + (qx * ty - qy * tx),
  ];
}

function interpKeyframes(kfs, tick) {
  if (!kfs || !kfs.length) return { pos: [0, 0, 0], rot: [0, 0, 0], scale: [1, 1, 1] };
  const sorted = [...kfs].sort((a, b) => a.tick - b.tick);
  if (tick <= sorted[0].tick) return { pos: [...sorted[0].pos], rot: [...sorted[0].rot], scale: [...sorted[0].scale] };
  const last = sorted[sorted.length - 1];
  if (tick >= last.tick) return { pos: [...last.pos], rot: [...last.rot], scale: [...last.scale] };
  let p = sorted[0], n = last;
  for (let i = 0; i < sorted.length - 1; i++) {
    if (sorted[i].tick <= tick && tick <= sorted[i + 1].tick) {
      p = sorted[i];
      n = sorted[i + 1];
      break;
    }
  }
  const span = n.tick - p.tick;
  if (span <= 1e-6) return { pos: [...n.pos], rot: [...n.rot], scale: [...n.scale] };
  let t = (tick - p.tick) / span;
  if (p.easing === "step") t = t < 1 ? 0 : 1;
  else if (p.easing === "ease") t = 0.5 - 0.5 * Math.cos(Math.PI * t);
  return {
    pos: [0, 1, 2].map((i) => p.pos[i] + (n.pos[i] - p.pos[i]) * t),
    rot: [0, 1, 2].map((i) => p.rot[i] + (n.rot[i] - p.rot[i]) * t),
    scale: [0, 1, 2].map((i) => p.scale[i] + (n.scale[i] - p.scale[i]) * t),
  };
}

function solveRigPose(model, anim, tick) {
  const bones = model.bones || [];
  const byId = Object.fromEntries(bones.map((b) => [b.id, b]));
  const kfMap = anim?.keyframes || {};
  const memo = {};
  function solve(bid, visiting) {
    if (memo[bid]) return memo[bid];
    const b = byId[bid];
    const ch = anim ? interpKeyframes(kfMap[bid], tick) : { pos: [0, 0, 0], rot: [0, 0, 0], scale: [1, 1, 1] };
    const localQ = eulerDegToQuat(
      (b.rotation[0] || 0) + ch.rot[0],
      (b.rotation[1] || 0) + ch.rot[1],
      (b.rotation[2] || 0) + ch.rot[2]
    );
    let wPos, wQ, wScl;
    if (b.parent && byId[b.parent] && !visiting.has(b.parent)) {
      visiting.add(bid);
      const p = solve(b.parent, visiting);
      const pp = byId[b.parent].pivot;
      const rel = [
        (b.pivot[0] - pp[0] + ch.pos[0]) * p.scl[0],
        (b.pivot[1] - pp[1] + ch.pos[1]) * p.scl[1],
        (b.pivot[2] - pp[2] + ch.pos[2]) * p.scl[2],
      ];
      const rRel = quatRotVec(p.q, rel);
      wPos = [p.pos[0] + rRel[0], p.pos[1] + rRel[1], p.pos[2] + rRel[2]];
      wQ = quatMul(p.q, localQ);
      wScl = [p.scl[0] * ch.scale[0], p.scl[1] * ch.scale[1], p.scl[2] * ch.scale[2]];
    } else {
      wPos = [b.pivot[0] + ch.pos[0], b.pivot[1] + ch.pos[1], b.pivot[2] + ch.pos[2]];
      wQ = localQ;
      wScl = [...ch.scale];
    }
    memo[bid] = { pos: wPos, q: wQ, scl: wScl };
    return memo[bid];
  }
  for (const b of bones) solve(b.id, new Set());
  return memo;
}

function hexToRgb(hex, fb = [56, 189, 248]) {
  const h = String(hex || "").replace("#", "");
  if (h.length === 6) {
    const n = parseInt(h, 16);
    if (!Number.isNaN(n)) return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  return fb;
}

function shadeRgb(rgb, k) {
  return `rgb(${Math.min(255, Math.round(rgb[0] * k))},${Math.min(255, Math.round(rgb[1] * k))},${Math.min(255, Math.round(rgb[2] * k))})`;
}

// =====================================================================
// ModelsStudio Controller
// =====================================================================
export class ModelsStudio {
  constructor(bridge, callbacks) {
    this.bridge = bridge;
    this.cb = callbacks;
    this.root = null;
    this.namespace = "mypack";
    this.schema = null;
    this.models = [];
    this.selectedId = null;
    this.draft = null;
    this.selectedBoneId = null;
    this.selectedAnimId = null;
    this.playhead = 0;
    this.playing = false;
    this.lastFrameTime = 0;
    this.rafId = null;
    this.previewTimer = null;

    // 3D Orbit Camera state
    this.cam = { yaw: 0.55, pitch: 0.28, dist: 58, targetY: 16, showPivots: true };
    this._dragging = false;
    this._dragX = 0;
    this._dragY = 0;
  }

  async open() {
    this.root = document.getElementById("view-models");
    await this.refresh();
    this._startLoop();
  }

  close() {
    this.playing = false;
    if (this.rafId) {
      cancelAnimationFrame(this.rafId);
      this.rafId = null;
    }
  }

  async refresh(keepSelectedId = null) {
    const data = await this.bridge.listModels();
    this.namespace = data.namespace || "mypack";
    this.schema = data.schema || {};
    this.models = data.models || [];

    const want = keepSelectedId ?? this.selectedId;
    if (want && this.models.some((m) => m.id === want)) {
      this.selectedId = want;
      this.draft = structuredClone(this.models.find((m) => m.id === want));
    } else if (this.models.length && this.selectedId !== "__new__") {
      this.selectedId = this.models[0].id;
      this.draft = structuredClone(this.models[0]);
    } else if (!this.models.length && !this.draft) {
      this.selectedId = null;
      this.draft = null;
    }
    this._ensureSelections();
    this.render();
  }

  _ensureSelections() {
    if (!this.draft) {
      this.selectedBoneId = null;
      this.selectedAnimId = null;
      return;
    }
    const bones = this.draft.bones || [];
    if (!bones.some((b) => b.id === this.selectedBoneId)) {
      this.selectedBoneId = bones[0]?.id || null;
    }
    const anims = this.draft.animations || [];
    if (!anims.some((a) => a.id === this.selectedAnimId)) {
      this.selectedAnimId = anims[0]?.id || null;
      this.playhead = 0;
    }
  }

  async _createFromPreset(presetId) {
    try {
      const res = await this.bridge.getModelPreset(presetId);
      this.selectedId = "__new__";
      this.draft = structuredClone(res.preset);
      // Avoid ID collision with existing models
      let baseId = this.draft.id;
      let idx = 2;
      while (this.models.some((m) => m.id === this.draft.id)) {
        this.draft.id = `${baseId}_${idx++}`;
      }
      this.playhead = 0;
      this.playing = true;
      this._ensureSelections();
      this.render();
      this.cb.onToast(`Loaded preset '${this.draft.name}' — press Save & Compile Rig!`);
    } catch (err) {
      this.cb.onToast(`Preset error: ${err.message}`);
    }
  }

  render() {
    if (!this.root) return;
    if (!this.root.querySelector(".models-studio")) {
      this.root.innerHTML = `
        <div class="models-studio">
          <div class="models-left-col">
            <div class="studio-list-header">
              <span>3D RIGS &amp; MODELS</span>
              <button class="btn btn-xs btn-primary" id="md-btn-new">+ Blank</button>
            </div>
            <div class="md-preset-bar">
              <button class="btn btn-xs" id="md-preset-golem" title="7-bone humanoid golem with idle/walk/attack">+ Golem Rig</button>
              <button class="btn btn-xs" id="md-preset-turret" title="3-bone rotating turret with scan/fire">+ Turret Rig</button>
            </div>
            <div class="studio-list-body md-rig-list" id="md-list"></div>
            <div class="studio-list-header" style="border-top:1px solid var(--border)">
              <span>BONE HIERARCHY</span>
              <button class="btn btn-xs" id="md-btn-add-bone">+ Bone</button>
            </div>
            <div class="md-bone-tree" id="md-bone-tree"></div>
          </div>

          <div class="models-center-col" id="md-center"></div>

          <div class="studio-preview-col">
            <div class="studio-list-header">
              <span>GENERATED 1.21.11 RIG &amp; CLIPS</span>
              <span class="gen-badge">_mcide/models/</span>
            </div>
            <div class="studio-preview-body" id="md-preview-body"></div>
          </div>
        </div>
      `;

      this.root.querySelector("#md-btn-new").onclick = () => this._createFromPreset("blank_cube");
      this.root.querySelector("#md-preset-golem").onclick = () => this._createFromPreset("golem_rig");
      this.root.querySelector("#md-preset-turret").onclick = () => this._createFromPreset("turret_rig");
      this.root.querySelector("#md-btn-add-bone").onclick = () => this._addBone();
    }

    this._renderRigList();
    this._renderBoneTree();
    this._renderCenter();
    this._schedulePreview();
  }

  _renderRigList() {
    const el = this.root.querySelector("#md-list");
    if (!el) return;
    el.innerHTML = "";
    if (!this.models.length && this.selectedId !== "__new__") {
      el.innerHTML = `<div class="studio-empty-list"><p>No 3D animated rigs yet.</p><p class="hint">Try <strong>+ Golem Rig</strong> or <strong>+ Turret Rig</strong> above!</p></div>`;
      return;
    }
    if (this.selectedId === "__new__" && this.draft) {
      const card = document.createElement("div");
      card.className = "ev-card selected is-draft";
      card.innerHTML = `
        <div class="ev-card-top">
          <span class="ev-card-name">${esc(this.draft.name)}</span>
          <span class="mech-pill mech-draft">NEW</span>
        </div>
        <div class="ev-card-sub">${this.draft.bones.length} bones · ${this.draft.animations.length} clips</div>
      `;
      el.appendChild(card);
    }
    for (const m of this.models) {
      const card = document.createElement("div");
      card.className = `ev-card${m.id === this.selectedId ? " selected" : ""}`;
      card.innerHTML = `
        <div class="ev-card-top">
          <span class="ev-card-name">${esc(m.name)}</span>
          <span class="mech-pill mech-adv">${(m.animations || []).length} ▶</span>
        </div>
        <div class="ev-card-sub">${esc(m.id)} · ${(m.bones || []).length} bones</div>
      `;
      card.onclick = () => {
        this.selectedId = m.id;
        this.draft = structuredClone(m);
        this.playhead = 0;
        this._ensureSelections();
        this.render();
      };
      el.appendChild(card);
    }
  }

  _renderBoneTree() {
    const el = this.root.querySelector("#md-bone-tree");
    if (!el) return;
    el.innerHTML = "";
    if (!this.draft) {
      el.innerHTML = `<div class="hint" style="padding:10px">Select a rig to edit bones.</div>`;
      return;
    }
    const bones = this.draft.bones || [];
    const depthOf = (b, seen = new Set()) => {
      if (!b.parent || seen.has(b.id)) return 0;
      seen.add(b.id);
      const p = bones.find((x) => x.id === b.parent);
      return p ? 1 + depthOf(p, seen) : 0;
    };
    const anim = (this.draft.animations || []).find((a) => a.id === this.selectedAnimId);

    for (const b of bones) {
      const d = depthOf(b);
      const kCount = (anim?.keyframes?.[b.id] || []).length;
      const row = document.createElement("div");
      row.className = `md-bone-item${b.id === this.selectedBoneId ? " selected" : ""}`;
      row.style.paddingLeft = `${10 + d * 14}px`;
      row.innerHTML = `
        <span class="md-bone-ic">${d > 0 ? "└" : "◆"}</span>
        <span class="md-bone-name">${esc(b.id)}</span>
        <span class="md-bone-meta">${b.cubes.length}c${kCount ? ` · ${kCount}k` : ""}</span>
      `;
      row.onclick = () => {
        this.selectedBoneId = b.id;
        this._renderBoneTree();
        this._renderInspector();
      };
      el.appendChild(row);
    }
  }

  _renderCenter() {
    const el = this.root.querySelector("#md-center");
    if (!el) return;
    if (!this.draft) {
      el.innerHTML = `
        <div class="empty-state">
          <div class="empty-card">
            <span class="badge badge-mc">v0.5.0</span>
            <h2 style="margin-top:10px">3D Model &amp; Keyframe Animation Studio</h2>
            <p>Build multi-bone hierarchical 3D rigs, scrub smooth keyframe animations in real time, and compile directly to 1.21.11 <code>item_display</code> bone models &amp; <code>_mcide/models/</code> playback functions.</p>
            <div style="display:flex;gap:8px;justify-content:center;margin-top:12px">
              <button class="btn btn-primary" id="md-empty-golem">+ Start with Golem Rig</button>
              <button class="btn" id="md-empty-turret">+ Start with Turret Rig</button>
            </div>
          </div>
        </div>
      `;
      el.querySelector("#md-empty-golem").onclick = () => this._createFromPreset("golem_rig");
      el.querySelector("#md-empty-turret").onclick = () => this._createFromPreset("turret_rig");
      this.root.querySelector("#md-preview-body").innerHTML =
        `<div class="problems-empty">Create or select a 3D rig to inspect generated DP+RP animation files.</div>`;
      return;
    }

    const d = this.draft;
    const isExisting = this.selectedId !== "__new__";
    const anims = d.animations || [];
    const curAnim = anims.find((a) => a.id === this.selectedAnimId) || null;
    const maxTick = curAnim ? curAnim.length_ticks : 20;

    el.innerHTML = `
      <div class="md-viewport-wrap">
        <canvas id="md-canvas" class="md-canvas"></canvas>
        <div class="md-vp-hud-top">
          <span class="md-vp-badge">${esc(d.name)} · ${d.bones.length} bones</span>
          <div class="md-vp-tools">
            <button class="btn btn-xs" id="md-btn-pivots">${this.cam.showPivots ? "Hide Pivots" : "Show Pivots"}</button>
            <button class="btn btn-xs" id="md-btn-reset-cam">Reset Cam</button>
            <button class="btn btn-xs btn-primary" id="md-btn-save">Save &amp; Compile Rig</button>
            ${isExisting ? `<button class="btn btn-xs btn-danger" id="md-btn-delete">Delete</button>` : ""}
          </div>
        </div>
        <div class="md-vp-hud-bot">
          <button class="btn btn-xs btn-primary" id="md-btn-play">${this.playing ? "⏸ Pause" : "▶ Play"}</button>
          <button class="btn btn-xs" id="md-btn-stop">⏹ 0</button>
          <input type="range" id="md-scrubber" min="0" max="${maxTick}" step="1" value="${Math.round(this.playhead)}" />
          <span class="md-tick-readout" id="md-tick-readout">t = ${Math.round(this.playhead)} / ${maxTick}</span>
          <button class="btn btn-xs" id="md-btn-set-kf" title="Insert or update keyframe for selected bone at current tick">◆ Keyframe</button>
        </div>
      </div>

      <div class="md-timeline-bar">
        <div class="md-clip-tabs" id="md-clip-tabs">
          ${anims.map((a) => `<button class="md-clip-tab${a.id === this.selectedAnimId ? " active" : ""}" data-anim-id="${esc(a.id)}">${esc(a.id)} <span class="md-clip-len">${a.length_ticks}t${a.loop ? " ↻" : ""}</span></button>`).join("")}
          <button class="btn btn-xs" id="md-btn-add-anim">+ Clip</button>
        </div>
        <div class="md-tracks" id="md-tracks"></div>
      </div>

      <div class="md-inspector" id="md-inspector"></div>
    `;

    this._bindViewportEvents(el);
    this._renderTracks();
    this._renderInspector();
  }

  _bindViewportEvents(el) {
    const canvas = el.querySelector("#md-canvas");
    if (canvas) {
      canvas.addEventListener("mousedown", (e) => {
        this._dragging = true;
        this._dragX = e.clientX;
        this._dragY = e.clientY;
      });
      window.addEventListener("mousemove", (e) => {
        if (!this._dragging) return;
        const dx = e.clientX - this._dragX;
        const dy = e.clientY - this._dragY;
        this._dragX = e.clientX;
        this._dragY = e.clientY;
        this.cam.yaw += dx * 0.012;
        this.cam.pitch = Math.max(-1.2, Math.min(1.2, this.cam.pitch + dy * 0.012));
      });
      window.addEventListener("mouseup", () => { this._dragging = false; });
      canvas.addEventListener("wheel", (e) => {
        e.preventDefault();
        this.cam.dist = Math.max(18, Math.min(140, this.cam.dist + e.deltaY * 0.05));
      }, { passive: false });
      canvas.addEventListener("dblclick", () => {
        this.cam = { ...this.cam, yaw: 0.55, pitch: 0.28, dist: 58, targetY: 16 };
      });
    }

    el.querySelector("#md-btn-pivots").onclick = () => {
      this.cam.showPivots = !this.cam.showPivots;
      el.querySelector("#md-btn-pivots").textContent = this.cam.showPivots ? "Hide Pivots" : "Show Pivots";
    };
    el.querySelector("#md-btn-reset-cam").onclick = () => {
      this.cam = { ...this.cam, yaw: 0.55, pitch: 0.28, dist: 58, targetY: 16 };
    };
    el.querySelector("#md-btn-play").onclick = () => {
      this.playing = !this.playing;
      this.lastFrameTime = performance.now();
      el.querySelector("#md-btn-play").textContent = this.playing ? "⏸ Pause" : "▶ Play";
    };
    el.querySelector("#md-btn-stop").onclick = () => {
      this.playing = false;
      this.playhead = 0;
      el.querySelector("#md-btn-play").textContent = "▶ Play";
      this._syncScrubberUI();
      this._renderInspector();
    };
    el.querySelector("#md-scrubber").oninput = (e) => {
      this.playing = false;
      this.playhead = parseInt(e.target.value, 10) || 0;
      el.querySelector("#md-btn-play").textContent = "▶ Play";
      this._syncScrubberUI();
      this._renderInspector();
    };
    el.querySelector("#md-btn-set-kf").onclick = () => this._upsertCurrentKeyframe();
    el.querySelector("#md-btn-save").onclick = () => this._saveModel();
    const delBtn = el.querySelector("#md-btn-delete");
    if (delBtn) delBtn.onclick = () => this._deleteModel();

    el.querySelectorAll(".md-clip-tab").forEach((btn) => {
      btn.onclick = () => {
        this.selectedAnimId = btn.dataset.animId;
        this.playhead = 0;
        this._renderBoneTree();
        this._renderCenter();
      };
    });
    el.querySelector("#md-btn-add-anim").onclick = () => this._addAnimClip();
  }

  _renderTracks() {
    const box = this.root?.querySelector("#md-tracks");
    if (!box || !this.draft) return;
    const anim = (this.draft.animations || []).find((a) => a.id === this.selectedAnimId);
    if (!anim) {
      box.innerHTML = `<div class="hint" style="padding:6px 10px">No animation clip selected. Click <strong>+ Clip</strong> to add one.</div>`;
      return;
    }
    const maxT = Math.max(1, anim.length_ticks);
    box.innerHTML = (this.draft.bones || [])
      .map((b) => {
        const kfs = anim.keyframes?.[b.id] || [];
        const dots = kfs
          .map((k) => {
            const pct = (k.tick / maxT) * 100;
            const active = b.id === this.selectedBoneId && Math.round(this.playhead) === k.tick;
            return `<button class="md-kf-dot${active ? " active" : ""}" style="left:${pct}%" data-bone="${esc(b.id)}" data-tick="${k.tick}" title="${esc(b.id)} @ tick ${k.tick}">◆</button>`;
          })
          .join("");
        return `
          <div class="md-track-row${b.id === this.selectedBoneId ? " selected" : ""}" data-track-bone="${esc(b.id)}">
            <span class="md-track-lbl">${esc(b.id)}</span>
            <div class="md-track-lane">
              <div class="md-playhead-line" style="left:${(this.playhead / maxT) * 100}%"></div>
              ${dots}
            </div>
          </div>
        `;
      })
      .join("");

    box.querySelectorAll(".md-kf-dot").forEach((dot) => {
      dot.onclick = (e) => {
        e.stopPropagation();
        this.playing = false;
        this.selectedBoneId = dot.dataset.bone;
        this.playhead = parseInt(dot.dataset.tick, 10) || 0;
        this._syncScrubberUI();
        this._renderBoneTree();
        this._renderTracks();
        this._renderInspector();
      };
    });
    box.querySelectorAll(".md-track-row").forEach((row) => {
      row.onclick = () => {
        this.selectedBoneId = row.dataset.trackBone;
        this._renderBoneTree();
        this._renderTracks();
        this._renderInspector();
      };
    });
  }

  _renderInspector() {
    const box = this.root?.querySelector("#md-inspector");
    if (!box || !this.draft) return;
    const d = this.draft;
    const bone = (d.bones || []).find((b) => b.id === this.selectedBoneId);
    const anim = (d.animations || []).find((a) => a.id === this.selectedAnimId);
    const tk = Math.round(this.playhead);
    const curPose = anim && bone ? interpKeyframes(anim.keyframes?.[bone.id], tk) : { pos: [0, 0, 0], rot: [0, 0, 0], scale: [1, 1, 1] };
    const exactKf = anim && bone ? (anim.keyframes?.[bone.id] || []).find((k) => k.tick === tk) : null;
    const mountPresets = this.schema?.mount_presets || [];

    box.innerHTML = `
      <div class="md-insp-grid">
        <!-- Keyframe Pose Card -->
        <div class="ev-section">
          <div class="ev-section-title">
            <span>KEYFRAME POSE · ${esc(bone?.id || "—")} @ t=${tk}</span>
            ${exactKf ? `<button class="btn btn-xs btn-danger" id="md-del-kf">Del KF</button>` : `<span class="hint">Interpolated</span>`}
          </div>
          ${anim && bone ? `
            <div class="ev-grid-3">
              <label class="field"><span>Rot X (°)</span><input type="number" step="5" id="md-kf-rx" value="${Math.round(curPose.rot[0] * 10) / 10}" /></label>
              <label class="field"><span>Rot Y (°)</span><input type="number" step="5" id="md-kf-ry" value="${Math.round(curPose.rot[1] * 10) / 10}" /></label>
              <label class="field"><span>Rot Z (°)</span><input type="number" step="5" id="md-kf-rz" value="${Math.round(curPose.rot[2] * 10) / 10}" /></label>
            </div>
            <div class="ev-grid-3">
              <label class="field"><span>Pos X (px)</span><input type="number" step="0.5" id="md-kf-px" value="${Math.round(curPose.pos[0] * 10) / 10}" /></label>
              <label class="field"><span>Pos Y (px)</span><input type="number" step="0.5" id="md-kf-py" value="${Math.round(curPose.pos[1] * 10) / 10}" /></label>
              <label class="field"><span>Pos Z (px)</span><input type="number" step="0.5" id="md-kf-pz" value="${Math.round(curPose.pos[2] * 10) / 10}" /></label>
            </div>
            <div class="ev-grid-3">
              <label class="field"><span>Clip Len (t)</span><input type="number" min="2" max="1200" id="md-an-len" value="${anim.length_ticks}" /></label>
              <label class="field"><span>Sample Step</span><input type="number" min="1" max="40" id="md-an-step" value="${anim.step_ticks}" /></label>
              <label class="field"><span>Easing</span>
                <select id="md-kf-ease">
                  ${["linear", "ease", "step"].map((e) => `<option value="${e}"${(exactKf?.easing || "ease") === e ? " selected" : ""}>${e}</option>`).join("")}
                </select>
              </label>
            </div>
            <div class="it-checks-row">
              <label class="checkbox-field"><input type="checkbox" id="md-an-loop"${anim.loop ? " checked" : ""} /><span>Loop Clip</span></label>
              <button class="btn btn-xs btn-primary" id="md-apply-kf">◆ Set Keyframe @ t=${tk}</button>
            </div>
          ` : `<p class="hint">Add an animation clip and select a bone to edit keyframes.</p>`}
        </div>

        <!-- Bone & Rig Settings Card -->
        <div class="ev-section">
          <div class="ev-section-title">
            <span>RIG &amp; BONE GEOMETRY</span>
            ${bone && d.bones.length > 1 ? `<button class="btn btn-xs btn-danger" id="md-del-bone">Del Bone</button>` : ""}
          </div>
          <div class="ev-grid-3">
            <label class="field"><span>Rig ID</span><input type="text" id="md-m-id" value="${esc(d.id)}" /></label>
            <label class="field"><span>Rig Name</span><input type="text" id="md-m-name" value="${esc(d.name)}" /></label>
            <label class="field"><span>Global Scale</span><input type="number" step="0.05" min="0.1" id="md-m-scale" value="${d.scale}" /></label>
          </div>
          <div class="ev-grid-2">
            <label class="field"><span>Mount Y-Offset (blocks)</span>
              <select id="md-m-mount">
                ${mountPresets.map((p) => `<option value="${p.y_offset}"${Math.abs(p.y_offset - d.mount_y_offset) < 0.01 ? " selected" : ""}>${esc(p.label)}</option>`).join("")}
              </select>
            </label>
            <label class="field"><span>Atlas Palette (Armor / Trim / Glow)</span>
              <div style="display:flex;gap:4px;align-items:center">
                <input type="color" id="md-pal-p" value="${esc(d.palette?.primary || "#222c44")}" style="width:32px;height:26px;padding:0" />
                <input type="color" id="md-pal-t" value="${esc(d.palette?.trim || "#d9a526")}" style="width:32px;height:26px;padding:0" />
                <input type="color" id="md-pal-g" value="${esc(d.palette?.glow || "#0ea5e9")}" style="width:32px;height:26px;padding:0" />
                <button class="btn btn-xs" id="md-regen-atlas" title="Regenerate 64x64 atlas PNG in Resourcepack">Regen PNG</button>
              </div>
            </label>
          </div>
          ${bone ? `
            <div class="ev-grid-3" style="border-top:1px solid var(--border);padding-top:8px">
              <label class="field"><span>Parent Bone</span>
                <select id="md-b-parent">
                  <option value="">(root)</option>
                  ${d.bones.filter((x) => x.id !== bone.id).map((x) => `<option value="${esc(x.id)}"${x.id === bone.parent ? " selected" : ""}>${esc(x.id)}</option>`).join("")}
                </select>
              </label>
              <label class="field"><span>Pivot Y (px)</span><input type="number" step="1" id="md-b-py" value="${bone.pivot[1]}" /></label>
              <div style="display:flex;align-items:end"><button class="btn btn-xs" id="md-add-cube">+ Add 3D Cube</button></div>
            </div>
            <div class="md-cube-list">
              ${(bone.cubes || []).map((c, ci) => `
                <div class="it-dyn-row md-cube-row" data-cidx="${ci}" style="display:grid;grid-template-columns:1.1fr 1.5fr 1.5fr 0.9fr 22px;gap:4px;margin-top:4px">
                  <input type="text" class="md-c-name" value="${esc(c.name)}" title="Cube name" />
                  <input type="text" class="md-c-from" value="${c.from.join(",")}" title="from x,y,z" />
                  <input type="text" class="md-c-to" value="${c.to.join(",")}" title="to x,y,z" />
                  <select class="md-c-uv">${["armor", "trim", "core", "face"].map((u) => `<option value="${u}"${c.uv === u ? " selected" : ""}>${u}</option>`).join("")}</select>
                  <button class="icon-btn md-c-del" title="Remove cube">✕</button>
                </div>
              `).join("")}
            </div>
          ` : ""}
        </div>
      </div>
    `;

    this._bindInspectorEvents(box, bone, anim);
  }

  _bindInspectorEvents(box, bone, anim) {
    const d = this.draft;
    const onRigEdit = () => {
      d.id = box.querySelector("#md-m-id")?.value.trim() || d.id;
      d.name = box.querySelector("#md-m-name")?.value || d.name;
      d.scale = parseFloat(box.querySelector("#md-m-scale")?.value) || 1.0;
      d.mount_y_offset = parseFloat(box.querySelector("#md-m-mount")?.value) || 0.0;
      d.palette = {
        primary: box.querySelector("#md-pal-p")?.value || "#222c44",
        trim: box.querySelector("#md-pal-t")?.value || "#d9a526",
        glow: box.querySelector("#md-pal-g")?.value || "#0ea5e9",
      };
      this._renderRigList();
      this._schedulePreview();
    };

    for (const id of ["#md-m-id", "#md-m-name", "#md-m-scale", "#md-m-mount", "#md-pal-p", "#md-pal-t", "#md-pal-g"]) {
      const el = box.querySelector(id);
      if (el) { el.oninput = onRigEdit; el.onchange = onRigEdit; }
    }

    const regenBtn = box.querySelector("#md-regen-atlas");
    if (regenBtn) {
      regenBtn.onclick = async () => {
        onRigEdit();
        try {
          const res = await this.bridge.regenerateModelAtlas(d.id, d.palette);
          await this.cb.onMutated();
          this.cb.onToast(`Regenerated atlas PNG: ${res.id}`);
        } catch (err) {
          this.cb.onToast(`Atlas error: ${err.message}`);
        }
      };
    }

    if (anim && bone) {
      const applyKf = () => {
        const tk = Math.round(this.playhead);
        const rot = [
          parseFloat(box.querySelector("#md-kf-rx")?.value) || 0,
          parseFloat(box.querySelector("#md-kf-ry")?.value) || 0,
          parseFloat(box.querySelector("#md-kf-rz")?.value) || 0,
        ];
        const pos = [
          parseFloat(box.querySelector("#md-kf-px")?.value) || 0,
          parseFloat(box.querySelector("#md-kf-py")?.value) || 0,
          parseFloat(box.querySelector("#md-kf-pz")?.value) || 0,
        ];
        const easing = box.querySelector("#md-kf-ease")?.value || "ease";
        anim.keyframes = anim.keyframes || {};
        anim.keyframes[bone.id] = anim.keyframes[bone.id] || [];
        const list = anim.keyframes[bone.id];
        const existing = list.find((k) => k.tick === tk);
        if (existing) {
          existing.rot = rot;
          existing.pos = pos;
          existing.easing = easing;
        } else {
          list.push({ tick: tk, pos, rot, scale: [1, 1, 1], easing });
          list.sort((a, b) => a.tick - b.tick);
        }
        this._renderBoneTree();
        this._renderTracks();
        this._schedulePreview();
      };

      for (const id of ["#md-kf-rx", "#md-kf-ry", "#md-kf-rz", "#md-kf-px", "#md-kf-py", "#md-kf-pz", "#md-kf-ease"]) {
        const el = box.querySelector(id);
        if (el) { el.oninput = applyKf; el.onchange = applyKf; }
      }
      const applyBtn = box.querySelector("#md-apply-kf");
      if (applyBtn) applyBtn.onclick = () => { applyKf(); this._renderInspector(); this.cb.onToast(`Keyframe saved @ t=${Math.round(this.playhead)}`); };

      const delKf = box.querySelector("#md-del-kf");
      if (delKf) {
        delKf.onclick = () => {
          const tk = Math.round(this.playhead);
          anim.keyframes[bone.id] = (anim.keyframes[bone.id] || []).filter((k) => k.tick !== tk);
          this._renderBoneTree();
          this._renderTracks();
          this._renderInspector();
          this._schedulePreview();
        };
      }

      const lenEl = box.querySelector("#md-an-len");
      const stepEl = box.querySelector("#md-an-step");
      const loopEl = box.querySelector("#md-an-loop");
      const syncAnimMeta = () => {
        anim.length_ticks = Math.max(2, Math.min(1200, parseInt(lenEl.value, 10) || 20));
        anim.step_ticks = Math.max(1, Math.min(anim.length_ticks, parseInt(stepEl.value, 10) || 4));
        anim.loop = !!loopEl.checked;
        const scrub = this.root.querySelector("#md-scrubber");
        if (scrub) scrub.max = String(anim.length_ticks);
        this._renderTracks();
        this._schedulePreview();
      };
      if (lenEl) lenEl.onchange = syncAnimMeta;
      if (stepEl) stepEl.onchange = syncAnimMeta;
      if (loopEl) loopEl.onchange = syncAnimMeta;
    }

    if (bone) {
      const pSel = box.querySelector("#md-b-parent");
      if (pSel) pSel.onchange = () => { bone.parent = pSel.value; this._renderBoneTree(); this._schedulePreview(); };
      const pyEl = box.querySelector("#md-b-py");
      if (pyEl) pyEl.oninput = () => { bone.pivot[1] = parseFloat(pyEl.value) || 0; this._schedulePreview(); };

      const addCube = box.querySelector("#md-add-cube");
      if (addCube) {
        addCube.onclick = () => {
          bone.cubes.push({
            name: `cube_${bone.cubes.length + 1}`,
            from: [bone.pivot[0] - 3, bone.pivot[1], bone.pivot[2] - 3],
            to: [bone.pivot[0] + 3, bone.pivot[1] + 6, bone.pivot[2] + 3],
            uv: "armor",
            front_uv: "",
          });
          this._renderBoneTree();
          this._renderInspector();
          this._schedulePreview();
        };
      }
      const delBone = box.querySelector("#md-del-bone");
      if (delBone) {
        delBone.onclick = () => {
          d.bones = d.bones.filter((x) => x.id !== bone.id);
          d.bones.forEach((x) => { if (x.parent === bone.id) x.parent = ""; });
          this._ensureSelections();
          this.render();
        };
      }

      box.querySelectorAll(".md-cube-row").forEach((row) => {
        const ci = parseInt(row.dataset.cidx, 10);
        const cube = bone.cubes[ci];
        if (!cube) return;
        const parseVec = (s, fb) => {
          const parts = s.split(",").map((x) => parseFloat(x.trim()));
          return parts.length === 3 && parts.every((n) => !Number.isNaN(n)) ? parts : fb;
        };
        row.querySelector(".md-c-name").oninput = (e) => { cube.name = e.target.value; this._schedulePreview(); };
        row.querySelector(".md-c-from").onchange = (e) => { cube.from = parseVec(e.target.value, cube.from); this._schedulePreview(); };
        row.querySelector(".md-c-to").onchange = (e) => { cube.to = parseVec(e.target.value, cube.to); this._schedulePreview(); };
        row.querySelector(".md-c-uv").onchange = (e) => { cube.uv = e.target.value; this._schedulePreview(); };
        row.querySelector(".md-c-del").onclick = () => {
          bone.cubes.splice(ci, 1);
          this._renderBoneTree();
          this._renderInspector();
          this._schedulePreview();
        };
      });
    }
  }

  _addBone() {
    if (!this.draft) return;
    const raw = prompt("New bone ID (e.g. tail, wing_l, weapon):", `bone_${this.draft.bones.length + 1}`);
    if (!raw || !raw.trim()) return;
    const bid = raw.trim().toLowerCase().replace(/[^a-z0-9_]+/g, "_");
    if (this.draft.bones.some((b) => b.id === bid)) {
      this.cb.onToast(`Bone '${bid}' already exists`);
      return;
    }
    this.draft.bones.push({
      id: bid,
      parent: this.selectedBoneId || "",
      pivot: [0, 12, 0],
      rotation: [0, 0, 0],
      cubes: [{ name: bid, from: [-2, 10, -2], to: [2, 16, 2], uv: "trim", front_uv: "" }],
    });
    this.selectedBoneId = bid;
    this.render();
  }

  _addAnimClip() {
    if (!this.draft) return;
    const raw = prompt("New animation clip name (e.g. jump, cast, spin):", "spin");
    if (!raw || !raw.trim()) return;
    const aid = raw.trim().toLowerCase().replace(/[^a-z0-9_]+/g, "_");
    if (this.draft.animations.some((a) => a.id === aid)) {
      this.cb.onToast(`Clip '${aid}' already exists`);
      return;
    }
    const b0 = this.selectedBoneId || this.draft.bones[0]?.id || "root";
    this.draft.animations.push({
      id: aid,
      name: raw.trim(),
      length_ticks: 20,
      loop: true,
      step_ticks: 5,
      keyframes: {
        [b0]: [
          { tick: 0, pos: [0, 0, 0], rot: [0, 0, 0], scale: [1, 1, 1], easing: "ease" },
          { tick: 10, pos: [0, 2, 0], rot: [0, 180, 0], scale: [1, 1, 1], easing: "ease" },
          { tick: 20, pos: [0, 0, 0], rot: [0, 360, 0], scale: [1, 1, 1], easing: "ease" },
        ],
      },
    });
    this.selectedAnimId = aid;
    this.playhead = 0;
    this.render();
  }

  _upsertCurrentKeyframe() {
    if (!this.draft || !this.selectedBoneId || !this.selectedAnimId) return;
    const anim = this.draft.animations.find((a) => a.id === this.selectedAnimId);
    if (!anim) return;
    const tk = Math.round(this.playhead);
    const cur = interpKeyframes(anim.keyframes?.[this.selectedBoneId], tk);
    anim.keyframes = anim.keyframes || {};
    anim.keyframes[this.selectedBoneId] = anim.keyframes[this.selectedBoneId] || [];
    const list = anim.keyframes[this.selectedBoneId];
    if (!list.some((k) => k.tick === tk)) {
      list.push({ tick: tk, pos: cur.pos, rot: cur.rot, scale: cur.scale, easing: "ease" });
      list.sort((a, b) => a.tick - b.tick);
    }
    this._renderBoneTree();
    this._renderTracks();
    this._renderInspector();
    this._schedulePreview();
    this.cb.onToast(`Inserted keyframe for '${this.selectedBoneId}' @ t=${tk}`);
  }

  async _saveModel() {
    if (!this.draft) return;
    try {
      const res = await this.bridge.saveModel(this.draft);
      await this.cb.onMutated();
      this.cb.onToast(`Compiled 3D rig '${res.model.id}' & synced ${res.written.length} files`);
      await this.refresh(res.model.id);
    } catch (err) {
      this.cb.onToast(`Save error: ${err.message}`);
    }
  }

  async _deleteModel() {
    if (!this.draft || this.selectedId === "__new__") return;
    if (!confirm(`Delete 3D model rig '${this.draft.id}'?`)) return;
    try {
      await this.bridge.deleteModel(this.draft.id);
      this.selectedId = null;
      this.draft = null;
      await this.cb.onMutated();
      this.cb.onToast("Deleted 3D rig");
      await this.refresh();
    } catch (err) {
      this.cb.onToast(`Delete error: ${err.message}`);
    }
  }

  _schedulePreview() {
    clearTimeout(this.previewTimer);
    this.previewTimer = setTimeout(() => this._updatePreview(), 140);
  }

  async _updatePreview() {
    const box = this.root?.querySelector("#md-preview-body");
    if (!box || !this.draft) return;
    try {
      const prev = await this.bridge.previewModel(this.draft);
      const blocks = [];
      blocks.push(`
        <div class="prev-block prev-user">
          <div class="prev-file"><span>.mcfunction API · Quick Calls</span></div>
          <pre class="prev-code"># Summon standalone 3D rig:
function ${esc(prev.summon_function_id)}

# Trigger animation clips (as rig root or bound Entity):
${(prev.animations_meta || []).map((a) => `function ${esc(a.play_fn)}`).join("\n") || "# (add a clip)"}
function ${esc(prev.stop_function_id)}</pre>
        </div>
      `);

      const dpEntries = Object.entries(prev.datapack_files || {});
      const shownDp = dpEntries.filter(([p]) =>
        p.endsWith("/summon.mcfunction") || p.endsWith("/step_root.mcfunction") || p.includes("/play_") || p.endsWith("/f_0.mcfunction")
      ).slice(0, 6);
      for (const [p, content] of shownDp) {
        const shortP = p.replace(/^datapack\/data\//, "");
        blocks.push(`
          <div class="prev-block">
            <div class="prev-file"><span>DP: ${esc(shortP)}</span></div>
            <pre class="prev-code">${esc(content.length > 700 ? content.slice(0, 700) + "\n..." : content)}</pre>
          </div>
        `);
      }
      const rpEntries = Object.entries(prev.resourcepack_files || {}).slice(0, 2);
      for (const [p, content] of rpEntries) {
        const shortP = p.replace(/^resourcepack\/assets\//, "");
        blocks.push(`
          <div class="prev-block prev-rp">
            <div class="prev-file"><span>RP: ${esc(shortP)}</span></div>
            <pre class="prev-code">${esc(content.length > 550 ? content.slice(0, 550) + "\n..." : content)}</pre>
          </div>
        `);
      }
      box.innerHTML = blocks.join("");
    } catch (err) {
      box.innerHTML = `<div class="problems-empty">Preview error: ${esc(err.message)}</div>`;
    }
  }

  _syncScrubberUI() {
    const scrub = this.root?.querySelector("#md-scrubber");
    const lbl = this.root?.querySelector("#md-tick-readout");
    const anim = (this.draft?.animations || []).find((a) => a.id === this.selectedAnimId);
    const maxT = anim ? anim.length_ticks : 20;
    if (scrub) scrub.value = String(Math.round(this.playhead));
    if (lbl) lbl.textContent = `t = ${Math.round(this.playhead)} / ${maxT}`;
    this.root?.querySelectorAll(".md-playhead-line").forEach((ln) => {
      ln.style.left = `${(this.playhead / Math.max(1, maxT)) * 100}%`;
    });
  }

  // =====================================================================
  // 60 FPS Zero-Dependency 3D Viewport Renderer
  // =====================================================================
  _startLoop() {
    if (this.rafId) cancelAnimationFrame(this.rafId);
    this.lastFrameTime = performance.now();
    const step = (now) => {
      const dt = Math.min(0.1, (now - this.lastFrameTime) / 1000);
      this.lastFrameTime = now;
      if (this.playing && this.draft) {
        const anim = (this.draft.animations || []).find((a) => a.id === this.selectedAnimId);
        if (anim) {
          this.playhead += dt * 20; // Minecraft = 20 ticks/sec!
          if (this.playhead >= anim.length_ticks) {
            if (anim.loop) {
              this.playhead = this.playhead % anim.length_ticks;
            } else {
              this.playhead = anim.length_ticks;
              this.playing = false;
              const btn = this.root?.querySelector("#md-btn-play");
              if (btn) btn.textContent = "▶ Play";
            }
          }
          this._syncScrubberUI();
        }
      }
      this._drawViewport();
      this.rafId = requestAnimationFrame(step);
    };
    this.rafId = requestAnimationFrame(step);
  }

  _drawViewport() {
    const canvas = this.root?.querySelector("#md-canvas");
    if (!canvas || !this.draft) return;
    const rect = canvas.getBoundingClientRect();
    if (rect.width < 10 || rect.height < 10) return;
    const dpr = window.devicePixelRatio || 1;
    const cw = Math.round(rect.width * dpr);
    const ch = Math.round(rect.height * dpr);
    if (canvas.width !== cw || canvas.height !== ch) {
      canvas.width = cw;
      canvas.height = ch;
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const W = rect.width;
    const H = rect.height;

    // Dark studio radial gradient background
    const bg = ctx.createLinearGradient(0, 0, 0, H);
    bg.addColorStop(0, "#0b101b");
    bg.addColorStop(1, "#121a2b");
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, W, H);

    // Camera basis (right-handed orbit around (0, targetY, 0))
    const cy = Math.cos(this.cam.yaw), sy = Math.sin(this.cam.yaw);
    const cp = Math.cos(this.cam.pitch), sp = Math.sin(this.cam.pitch);
    const camPos = [
      this.cam.dist * cp * sy,
      this.cam.targetY + this.cam.dist * sp,
      this.cam.dist * cp * cy,
    ];
    const fwd = [-cp * sy, -sp, -cp * cy];
    const right = [cy, 0, -sy];
    const up = [
      right[1] * fwd[2] - right[2] * fwd[1],
      right[2] * fwd[0] - right[0] * fwd[2],
      right[0] * fwd[1] - right[1] * fwd[0],
    ];
    const fov = H * 1.15;

    const project = (pt) => {
      const dx = pt[0] - camPos[0];
      const dy = pt[1] - camPos[1];
      const dz = pt[2] - camPos[2];
      const zc = dx * fwd[0] + dy * fwd[1] + dz * fwd[2];
      if (zc < 1.0) return null;
      const xc = dx * right[0] + dy * right[1] + dz * right[2];
      const yc = dx * up[0] + dy * up[1] + dz * up[2];
      return [W * 0.5 + (xc / zc) * fov, H * 0.5 - (yc / zc) * fov, zc];
    };

    // Ground grid (16px = 1 block)
    ctx.lineWidth = 1;
    for (let g = -32; g <= 32; g += 8) {
      ctx.strokeStyle = g === 0 ? "rgba(56,189,248,0.28)" : "rgba(148,163,184,0.12)";
      const a1 = project([g, 0, -32]), a2 = project([g, 0, 32]);
      if (a1 && a2) { ctx.beginPath(); ctx.moveTo(a1[0], a1[1]); ctx.lineTo(a2[0], a2[1]); ctx.stroke(); }
      const b1 = project([-32, 0, g]), b2 = project([32, 0, g]);
      if (b1 && b2) { ctx.beginPath(); ctx.moveTo(b1[0], b1[1]); ctx.lineTo(b2[0], b2[1]); ctx.stroke(); }
    }
    // Forward (+Z) arrow indicator on ground
    const o0 = project([0, 0.2, 0]), fz = project([0, 0.2, 22]);
    if (o0 && fz) {
      ctx.strokeStyle = "#38bdf8";
      ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(o0[0], o0[1]); ctx.lineTo(fz[0], fz[1]); ctx.stroke();
      ctx.fillStyle = "#38bdf8";
      ctx.font = "10px monospace";
      ctx.fillText("+Z FRONT", fz[0] + 4, fz[1] + 3);
    }

    // Solve hierarchical FK pose at current playhead!
    const anim = (this.draft.animations || []).find((a) => a.id === this.selectedAnimId) || null;
    const poses = solveRigPose(this.draft, anim, this.playhead);
    const pal = this.draft.palette || {};
    const uvColors = {
      armor: hexToRgb(pal.primary, [34, 44, 68]),
      trim: hexToRgb(pal.trim, [217, 165, 38]),
      core: hexToRgb(pal.glow, [14, 165, 233]),
      face: hexToRgb(pal.glow, [56, 189, 248]),
    };

    const quads = [];
    const lightDir = [0.45, 0.78, 0.42];
    const FACE_DEFS = [
      { idx: [4, 5, 6, 7], n: [0, 0, 1], isFront: true },  // +Z front
      { idx: [1, 0, 3, 2], n: [0, 0, -1], isFront: false }, // -Z back
      { idx: [5, 1, 2, 6], n: [1, 0, 0], isFront: false },  // +X left
      { idx: [0, 4, 7, 3], n: [-1, 0, 0], isFront: false }, // -X right
      { idx: [3, 7, 6, 2], n: [0, 1, 0], isFront: false },  // +Y top
      { idx: [0, 1, 5, 4], n: [0, -1, 0], isFront: false }, // -Y bottom
    ];

    for (const bone of this.draft.bones || []) {
      const pose = poses[bone.id];
      if (!pose) continue;
      const isSel = bone.id === this.selectedBoneId;
      for (const cube of bone.cubes || []) {
        const [x0, y0, z0] = cube.from;
        const [x1, y1, z1] = cube.to;
        const [px, py, pz] = bone.pivot;
        const cornersLocal = [
          [x0 - px, y0 - py, z0 - pz],
          [x1 - px, y0 - py, z0 - pz],
          [x1 - px, y1 - py, z0 - pz],
          [x0 - px, y1 - py, z0 - pz],
          [x0 - px, y0 - py, z1 - pz],
          [x1 - px, y0 - py, z1 - pz],
          [x1 - px, y1 - py, z1 - pz],
          [x0 - px, y1 - py, z1 - pz],
        ];
        const worldV = cornersLocal.map((v) => {
          const sv = [v[0] * pose.scl[0], v[1] * pose.scl[1], v[2] * pose.scl[2]];
          const rv = quatRotVec(pose.q, sv);
          return [pose.pos[0] + rv[0], pose.pos[1] + rv[1], pose.pos[2] + rv[2]];
        });
        const projV = worldV.map(project);

        for (const f of FACE_DEFS) {
          const pts = f.idx.map((i) => projV[i]);
          if (pts.some((p) => !p)) continue;
          const wn = quatRotVec(pose.q, f.n);
          const avgW = [0, 1, 2].map((k) => (worldV[f.idx[0]][k] + worldV[f.idx[1]][k] + worldV[f.idx[2]][k] + worldV[f.idx[3]][k]) * 0.25);
          // Backface cull
          const toCam = [camPos[0] - avgW[0], camPos[1] - avgW[1], camPos[2] - avgW[2]];
          if (wn[0] * toCam[0] + wn[1] * toCam[1] + wn[2] * toCam[2] <= 0) continue;

          const uvKey = (f.isFront && cube.front_uv) ? cube.front_uv : (cube.uv || "armor");
          const baseRgb = uvColors[uvKey] || uvColors.armor;
          const ndl = Math.max(0, wn[0] * lightDir[0] + wn[1] * lightDir[1] + wn[2] * lightDir[2]);
          const brightness = uvKey === "core" || uvKey === "face" ? (0.85 + 0.35 * ndl) : (0.55 + 0.6 * ndl);
          const depth = (pts[0][2] + pts[1][2] + pts[2][2] + pts[3][2]) * 0.25;
          quads.push({
            pts,
            depth,
            fill: shadeRgb(baseRgb, brightness),
            stroke: isSel ? "#38bdf8" : "rgba(10,14,24,0.55)",
            lw: isSel ? 1.5 : 0.8,
          });
        }
      }
    }

    // Painter's algorithm (back to front)
    quads.sort((a, b) => b.depth - a.depth);
    for (const q of quads) {
      ctx.beginPath();
      ctx.moveTo(q.pts[0][0], q.pts[0][1]);
      ctx.lineTo(q.pts[1][0], q.pts[1][1]);
      ctx.lineTo(q.pts[2][0], q.pts[2][1]);
      ctx.lineTo(q.pts[3][0], q.pts[3][1]);
      ctx.closePath();
      ctx.fillStyle = q.fill;
      ctx.fill();
      ctx.strokeStyle = q.stroke;
      ctx.lineWidth = q.lw;
      ctx.stroke();
    }

    // Draw bone pivots overlay
    if (this.cam.showPivots) {
      for (const bone of this.draft.bones || []) {
        const pose = poses[bone.id];
        if (!pose) continue;
        const pp = project(pose.pos);
        if (!pp) continue;
        const isSel = bone.id === this.selectedBoneId;
        ctx.beginPath();
        ctx.arc(pp[0], pp[1], isSel ? 5 : 3, 0, Math.PI * 2);
        ctx.fillStyle = isSel ? "#fbbf24" : "rgba(56,189,248,0.75)";
        ctx.fill();
        if (isSel) {
          ctx.fillStyle = "#fbbf24";
          ctx.font = "bold 11px monospace";
          ctx.fillText(bone.id, pp[0] + 7, pp[1] - 4);
        }
      }
    }
  }
}
