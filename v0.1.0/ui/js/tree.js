/**
 * Dual-pack (Datapack + Resourcepack) file tree renderer with _mcide generated badges
 * and right-click context actions.
 */

export class PackTree {
  constructor(callbacks) {
    this.cb = callbacks;
    this.dpContainer = document.getElementById("tree-datapack");
    this.rpContainer = document.getElementById("tree-resourcepack");
    this.expanded = new Set();
    this.selectedPath = null;
    this._initializedExpand = false;
  }

  setSelected(path) {
    this.selectedPath = path;
    document.querySelectorAll(".tree-row").forEach((el) => {
      el.classList.toggle("selected", el.dataset.path === path);
    });
  }

  _autoExpandDefaults(nodes) {
    for (const n of nodes) {
      if (n.type === "dir") {
        // Expand primary structure paths so user immediately sees their .mcfunction files
        if (
          n.name === "data" ||
          n.name === "assets" ||
          n.name === "function" ||
          n.name === "items" ||
          !n.generated
        ) {
          if (n.path.split("/").length <= 5) {
            this.expanded.add(n.path);
          }
        }
        this._autoExpandDefaults(n.children || []);
      }
    }
  }

  render(treeData) {
    if (!this._initializedExpand) {
      this._autoExpandDefaults(treeData.datapack || []);
      this._autoExpandDefaults(treeData.resourcepack || []);
      this._initializedExpand = true;
    }
    this.dpContainer.innerHTML = "";
    this.rpContainer.innerHTML = "";
    this._renderList(this.dpContainer, treeData.datapack || [], 0);
    this._renderList(this.rpContainer, treeData.resourcepack || [], 0);
  }

  _fileIcon(node) {
    if (node.type === "dir") return { glyph: "▸", cls: "dir" };
    if (node.name.endsWith(".mcfunction")) return { glyph: "ƒ", cls: "fn" };
    if (node.name.endsWith(".json") || node.name.endsWith(".mcmeta")) return { glyph: "{}", cls: "json" };
    if (node.kind === "image") return { glyph: "▣", cls: "img" };
    return { glyph: "·", cls: "" };
  }

  _renderList(container, nodes, depth) {
    if (!nodes.length && depth === 0) {
      const empty = document.createElement("div");
      empty.className = "problems-empty";
      empty.style.paddingLeft = "24px";
      empty.textContent = "(empty)";
      container.appendChild(empty);
      return;
    }

    for (const node of nodes) {
      const row = document.createElement("div");
      row.className = "tree-row";
      if (node.generated) row.classList.add("is-gen");
      if (node.path === this.selectedPath) row.classList.add("selected");
      row.dataset.path = node.path;
      row.dataset.type = node.type;
      row.style.paddingLeft = `${10 + depth * 14}px`;

      const isOpen = node.type === "dir" && this.expanded.has(node.path);
      const caret = document.createElement("span");
      caret.className = "tree-caret";
      caret.textContent = node.type === "dir" ? (isOpen ? "▾" : "▸") : "";
      row.appendChild(caret);

      const iconInfo = this._fileIcon(node);
      if (node.type === "file") {
        const icon = document.createElement("span");
        icon.className = `tree-icon ${iconInfo.cls}`;
        icon.textContent = iconInfo.glyph;
        row.appendChild(icon);
      }

      const name = document.createElement("span");
      name.className = "tree-name";
      name.textContent = node.name;
      row.appendChild(name);

      if (node.generated && node.name === "_mcide") {
        const badge = document.createElement("span");
        badge.className = "gen-tag";
        badge.textContent = "GEN";
        row.appendChild(badge);
      }

      row.addEventListener("click", () => {
        if (node.type === "dir") {
          if (this.expanded.has(node.path)) this.expanded.delete(node.path);
          else this.expanded.add(node.path);
          this.cb.onToggle();
        } else {
          this.setSelected(node.path);
          this.cb.onOpenFile(node.path);
        }
      });

      row.addEventListener("contextmenu", (e) => {
        e.preventDefault();
        this.cb.onContextMenu(e.clientX, e.clientY, node);
      });

      container.appendChild(row);

      if (node.type === "dir" && isOpen) {
        this._renderList(container, node.children || [], depth + 1);
      }
    }
  }
}
