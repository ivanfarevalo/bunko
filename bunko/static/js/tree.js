// The folder tree in the sidebar.

import { API, api } from "./api.js";
import { $, h, toast } from "./dom.js";
import { icon } from "./icons.js";
import { iconFor, kindOf } from "./kinds.js";
import { appUrl, baseName, homePath, isLibrary, join, parentOf } from "./paths.js";
import { closeDrawer } from "./sidebar.js";
import { state } from "./state.js";
import { store } from "./store.js";

export const TREE_PAGE = 300; // children drawn per folder before "Show more"

export const tree = { children: new Map(), open: new Set(store.get("open", [])), limit: new Map() };

// The library's sections (library.js) draw and reveal their own folders, with the rows below.
export const hooks = { render: null, reveal: null };

export async function loadChildren(path) {
  try {
    const { entries } = await api("list", { path });
    tree.children.set(path, entries);
    return entries;
  } catch {
    tree.children.set(path, []);
    tree.open.delete(path);
    return [];
  }
}

export function saveOpen() {
  store.set("open", [...tree.open]);
}

export function treeRows(dir, depth, rows) {
  const entries = tree.children.get(dir) || [];
  const limit = tree.limit.get(dir) || TREE_PAGE;
  for (const entry of entries.slice(0, limit)) {
    const path = join(dir, entry.name);
    const isOpen = entry.dir && tree.open.has(path);
    // At the top, above the workspaces, each row is one: the folder it serves shows on hover.
    const workspace = !dir && state.config.workspaces.find((item) => item.name === entry.name);
    const chevron = h(
      "span",
      {
        class: `chev${isOpen ? " open" : ""}${entry.dir ? "" : " none"}`,
        role: "button",
        "aria-label": isOpen ? "Collapse" : "Expand",
        onclick: (event) => {
          event.preventDefault();
          event.stopPropagation();
          toggleDir(path);
        },
      },
      icon("chevron"),
    );
    rows.push(
      h(
        "a",
        {
          class: `row${path === state.path ? " current" : ""}`,
          href: appUrl(path),
          style: `--d:${depth}`,
          title: workspace ? `${entry.name}: ${workspace.root}` : entry.name,
          "data-path": path,
          onclick: () => {
            if (entry.dir && !isOpen) toggleDir(path);
            closeDrawer();
          },
        },
        chevron,
        icon(workspace ? "folder" : iconFor(entry)),
        h("span", { class: "label" }, entry.name),
        workspace && state.config.manage && h("span", { class: "row-tools" }, stopButton(entry.name)),
      ),
    );
    if (isOpen) {
      if (!tree.children.has(path)) rows.push(h("div", { class: "row empty", style: `--d:${depth + 2}` }, "Loading…"));
      else if (!tree.children.get(path).length)
        rows.push(h("div", { class: "row empty", style: `--d:${depth + 2}` }, "Empty"));
      else treeRows(path, depth + 1, rows);
    }
  }
  if (entries.length > limit) {
    rows.push(
      h(
        "div",
        {
          class: "row more",
          style: `--d:${depth + 1}`,
          onclick: () => {
            tree.limit.set(dir, limit + TREE_PAGE * 3);
            renderTree();
          },
        },
        `Show ${Math.min(TREE_PAGE * 3, entries.length - limit).toLocaleString()} more of ${(entries.length - limit).toLocaleString()}`,
      ),
    );
  }
}

export function renderTree() {
  const rows = [];
  treeRows(homePath(), 0, rows);
  $("#tree").replaceChildren(...rows);
  hooks.render?.();
}

export async function toggleDir(path) {
  if (tree.open.has(path)) {
    tree.open.delete(path);
    saveOpen();
    renderTree();
    return;
  }
  tree.open.add(path);
  saveOpen();
  renderTree();
  await loadChildren(path);
  renderTree();
}

export async function revealInTree(path, isDir, scroll = true) {
  if (isLibrary(path)) return hooks.reveal?.(path, isDir, scroll);
  const top = homePath();
  const inside = top && path.startsWith(`${top}/`) ? path.slice(top.length + 1) : path;
  const parts = inside.split("/").filter(Boolean);
  let dir = top && inside !== path ? top : "";
  for (const part of isDir ? parts : parts.slice(0, -1)) {
    dir = join(dir, part);
    tree.open.add(dir);
    if (!tree.children.has(dir)) await loadChildren(dir);
  }
  // A deep link can land past the "Show more" cut-off.
  const siblings = tree.children.get(parentOf(path)) || [];
  const position = siblings.findIndex((entry) => entry.name === baseName(path));
  if (position >= (tree.limit.get(parentOf(path)) || TREE_PAGE)) tree.limit.set(parentOf(path), position + 50);
  saveOpen();
  renderTree();
  const row = [...document.querySelectorAll("#tree .row[data-path]")].find((node) => node.dataset.path === path);
  if (row && scroll) row.scrollIntoView({ block: "nearest" });
}

export async function refreshOpenFolders() {
  await Promise.all([homePath(), ...tree.open].map(loadChildren));
  renderTree();
}

export async function siblings(path, kinds) {
  const dir = parentOf(path);
  const entries = tree.children.get(dir) || (await loadChildren(dir));
  return entries
    .filter((entry) => !entry.dir && kinds.includes(kindOf(entry.name)))
    .map((entry) => join(dir, entry.name));
}

// Stop serving a workspace, from its row: a second click within a few seconds confirms. Its files stay on disk.
function stopButton(name) {
  let armed = null;
  const button = h(
    "button",
    {
      class: "row-x",
      title: `Stop serving ${name}`,
      "aria-label": `Stop serving ${name}`,
      onclick: async (event) => {
        event.preventDefault();
        event.stopPropagation();
        if (!armed) {
          button.textContent = "Stop serving?";
          button.classList.add("confirm");
          armed = setTimeout(() => {
            armed = null;
            button.textContent = "×";
            button.classList.remove("confirm");
          }, 4000);
          return;
        }
        clearTimeout(armed);
        await stopServing(name);
      },
    },
    "×",
  );
  return button;
}

async function stopServing(name) {
  let response;
  try {
    response = await fetch(`${API}workspaces`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Bunko-Request": "1" },
      body: JSON.stringify({ op: "remove", name }),
    });
  } catch {
    toast("Couldn't reach the server.");
    return;
  }
  if (!response.ok) {
    let reason = "Couldn't stop serving it.";
    try {
      reason = (await response.json()).error || reason;
    } catch {
      /* not JSON */
    }
    toast(reason);
    return;
  }
  if ((state.path || "").split("/", 1)[0] === name) location.hash = "#/";
  location.reload();
}
