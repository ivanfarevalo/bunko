// The library's workspaces and projects: sidebar sections like Recent and Favorites. Their groupings (a
// workspace, Projects, a project, Worktrees, Folders) are names, not folders, and look like headings. Documents,
// each worktree, and each folder are real folders, drawn like the file tree below them.

import { api } from "./api.js";
import { $, h, placePopover } from "./dom.js";
import { icon } from "./icons.js";
import { appUrl, libraryRoot } from "./paths.js";
import { places, renderPlaces } from "./places.js";
import { closeDrawer } from "./sidebar.js";
import { state } from "./state.js";
import { store } from "./store.js";
import { hooks, loadChildren, renderTree, saveOpen, toggleDir, tree, treeRows } from "./tree.js";

export const LIBRARY_POLL_MS = 10000;

const groups = new Set(store.get("groups", []));

export async function loadLibrary() {
  if (!state.config.library) return;
  let data = null;
  try {
    data = await api("library");
  } catch {
    /* no library: the sections stay away */
  }
  const before = JSON.stringify(state.library);
  state.library = data;
  if (JSON.stringify(data) === before) return;
  renderPlaces(); // the Files heading shows once there are sections above it
  renderTree();
}

// The workspace the section shows: the one last chosen, else the first with something in it.
function shownWorkspace() {
  const { workspaces } = state.library;
  return (
    workspaces.find((item) => item.name === store.get("workspace", null)) ||
    workspaces.find((item) => item.projects.length || item.folders.length) ||
    workspaces[0]
  );
}

function toggleGroup(key) {
  if (groups.has(key)) groups.delete(key);
  else groups.add(key);
  store.set("groups", [...groups]);
  renderLibrary();
}

function toggleCollapsed(key) {
  if (places.collapsed.has(key)) places.collapsed.delete(key);
  else places.collapsed.add(key);
  store.set("placesCollapsed", [...places.collapsed]);
  renderLibrary();
}

function chevron(open, toggle) {
  return h(
    "span",
    {
      class: `chev${open ? " open" : ""}`,
      role: "button",
      "aria-label": open ? "Collapse" : "Expand",
      onclick: (event) => {
        event.preventDefault();
        event.stopPropagation();
        toggle();
      },
    },
    icon("chevron"),
  );
}

// A grouping: a name with what's under it, not a folder.
function group(rows, key, label, depth, { count, glyph, title, fill }) {
  const open = groups.has(key);
  const toggle = () => toggleGroup(key);
  rows.push(
    h(
      "div",
      {
        class: "row group",
        role: "button",
        tabindex: 0,
        "aria-expanded": String(open),
        "data-group": key,
        style: `--d:${depth}`,
        title: title || label,
        onclick: toggle,
        onkeydown: (event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            toggle();
          }
        },
      },
      chevron(open, toggle),
      glyph && icon(glyph),
      h("span", { class: "label" }, label),
      count != null && h("span", { class: "count" }, String(count)),
    ),
  );
  if (open) fill(depth + 1);
}

// A real folder at the top of a library section, with its files below it as in the tree.
function folderRow(rows, path, label, glyph, depth, { hint, title } = {}) {
  const open = tree.open.has(path);
  rows.push(
    h(
      "a",
      {
        class: `row root${path === state.path ? " current" : ""}`,
        href: appUrl(path),
        style: `--d:${depth}`,
        title: title || label,
        "data-path": path,
        onclick: () => {
          if (!open) toggleDir(path);
          closeDrawer();
        },
      },
      chevron(open, () => toggleDir(path)),
      icon(glyph),
      h("span", { class: "label" }, label),
      hint && h("span", { class: "where-inline" }, h("bdi", null, hint)),
    ),
  );
  if (!open) return;
  if (!tree.children.has(path)) rows.push(h("div", { class: "row empty", style: `--d:${depth + 2}` }, "Loading…"));
  else if (!tree.children.get(path).length)
    rows.push(h("div", { class: "row empty", style: `--d:${depth + 2}` }, "Empty"));
  else treeRows(path, depth + 1, rows);
}

function projectRows(rows, project, prefix, depth) {
  const key = `${prefix}p:${project.name}`;
  group(rows, key, project.name, depth, {
    glyph: "project",
    title: project.repo ? `${project.name}: ${project.repo}` : project.name,
    fill: (inside) => {
      folderRow(rows, project.documents, "Documents", "docs", inside, { title: project.root });
      if (project.folder)
        folderRow(rows, project.folder.path, project.folder.name, "folder", inside, { title: project.folder.root });
      if (!project.worktrees.length) return;
      group(rows, `${key}:worktrees`, "Worktrees", inside, {
        count: project.worktrees.length,
        fill: (deeper) => {
          for (const worktree of project.worktrees) {
            const branch = worktree.branch && worktree.branch !== worktree.name ? worktree.branch : "";
            folderRow(rows, worktree.path, worktree.name, "branch", deeper, {
              hint: branch,
              title: `${worktree.root}${worktree.branch ? ` (${worktree.branch})` : ""}`,
            });
          }
        },
      });
    },
  });
}

function sectionHead(key, title, { count, tools } = {}) {
  const open = !places.collapsed.has(key);
  return h(
    "div",
    {
      class: "place-head",
      role: "button",
      tabindex: 0,
      "aria-expanded": String(open),
      "data-section": key,
      onclick: () => toggleCollapsed(key),
      onkeydown: (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          toggleCollapsed(key);
        }
      },
    },
    h("span", { class: `chev${open ? " open" : ""}` }, icon("chevron")),
    h("span", { class: "title" }, title),
    count != null && h("span", { class: "count" }, String(count)),
    tools,
  );
}

function pickWorkspace(anchor) {
  const open = $("#workspace-menu");
  if (open) {
    open.remove();
    return;
  }
  const current = shownWorkspace().name;
  const close = (event) => {
    if (event && (event.target.closest("#workspace-menu") || anchor.contains(event.target))) return;
    $("#workspace-menu")?.remove();
    document.removeEventListener("pointerdown", close, true);
  };
  const menu = h(
    "div",
    { id: "workspace-menu", class: "popover", role: "menu", "aria-label": "Workspaces" },
    h("div", { class: "pop-title" }, "Workspaces"),
    state.library.workspaces.map((workspace) =>
      h(
        "button",
        {
          class: `pick${workspace.name === current ? " sel" : ""}`,
          role: "menuitem",
          onclick: () => {
            store.set("workspace", workspace.name);
            close();
            renderLibrary();
          },
        },
        icon("workspace"),
        workspace.name,
      ),
    ),
  );
  document.body.append(menu);
  placePopover(menu, anchor);
  document.addEventListener("pointerdown", close, true);
}

export function renderLibrary() {
  const box = $("#library");
  const data = state.library;
  if (!data || (!data.workspaces.length && !data.projects.length)) {
    box.replaceChildren();
    return;
  }
  const byName = new Map(data.projects.map((project) => [project.name, project]));
  const sections = [];
  if (data.workspaces.length) {
    const workspace = shownWorkspace();
    const key = `ws:${workspace.name}`;
    const rows = [];
    if (!places.collapsed.has("workspace")) {
      folderRow(rows, workspace.documents, "Documents", "docs", 0, { title: workspace.root });
      const members = workspace.projects.map((name) => byName.get(name)).filter(Boolean);
      if (members.length) {
        group(rows, `${key}:projects`, "Projects", 0, {
          count: members.length,
          fill: (depth) => {
            for (const project of members) projectRows(rows, project, `${key}:`, depth);
          },
        });
      }
      if (workspace.folders.length) {
        group(rows, `${key}:folders`, "Folders", 0, {
          count: workspace.folders.length,
          fill: (depth) => {
            for (const folder of workspace.folders)
              folderRow(rows, folder.path, folder.name, "folder", depth, { title: folder.root });
          },
        });
      }
    }
    const several = data.workspaces.length > 1;
    const picker =
      several &&
      h(
        "button",
        {
          class: "pick-workspace",
          title: "Show another workspace",
          "aria-label": "Show another workspace",
          onclick: (event) => {
            event.stopPropagation();
            pickWorkspace(event.currentTarget);
          },
        },
        "▾",
      );
    sections.push(
      h(
        "section",
        { class: "place library-section", "data-workspace": workspace.name },
        sectionHead("workspace", [icon("workspace"), h("span", null, workspace.name)], { tools: picker }),
        rows,
      ),
    );
  }
  if (data.projects.length) {
    const rows = [];
    if (!places.collapsed.has("projects")) {
      for (const project of data.projects) projectRows(rows, project, "all:", 0);
    }
    sections.push(
      h(
        "section",
        { class: "place library-section" },
        sectionHead("projects", "Projects", { count: data.projects.length }),
        rows,
      ),
    );
  }
  box.replaceChildren(...sections);
}

// Open the groupings and folders that lead to a path in the library, and show it.
async function revealInLibrary(path, isDir, scroll) {
  const info = libraryRoot(path);
  if (!info || !state.library) return;
  const workspace = state.library.workspaces.length ? shownWorkspace() : null;
  if (info.kind === "workspace") {
    if (workspace && workspace.name !== info.owner) store.set("workspace", info.owner);
    if (info.part === "folders") groups.add(`ws:${info.owner}:folders`);
  } else {
    const inWorkspace = workspace?.projects.includes(info.owner);
    const prefix = inWorkspace ? `ws:${workspace.name}:` : "all:";
    if (inWorkspace) groups.add(`${prefix}projects`);
    groups.add(`${prefix}p:${info.owner}`);
    if (info.part === "worktrees") groups.add(`${prefix}p:${info.owner}:worktrees`);
  }
  store.set("groups", [...groups]);
  let dir = info.root;
  const parts = info.rest.split("/").filter(Boolean);
  for (const part of [null, ...(isDir ? parts : parts.slice(0, -1))]) {
    if (part) dir = `${dir}/${part}`;
    tree.open.add(dir);
    if (!tree.children.has(dir)) await loadChildren(dir);
  }
  saveOpen();
  renderTree();
  if (!scroll) return;
  const row = [...document.querySelectorAll("#library .row[data-path]")].find((node) => node.dataset.path === path);
  if (row) row.scrollIntoView({ block: "nearest" });
}

// The path on disk for a path in the library, for "Copy full path".
export function libraryReal(path) {
  const info = libraryRoot(path);
  if (!info || !state.library) return null;
  const roots = [];
  for (const project of state.library.projects) {
    roots.push([project.documents, project.root]);
    if (project.folder) roots.push([project.folder.path, project.folder.root]);
    for (const worktree of project.worktrees) roots.push([worktree.path, worktree.root]);
  }
  for (const workspace of state.library.workspaces) {
    roots.push([workspace.documents, workspace.root]);
    for (const folder of workspace.folders) roots.push([folder.path, folder.root]);
  }
  const found = roots.find(([key]) => key === info.root);
  if (!found) return null;
  return info.rest ? `${found[1]}/${info.rest}` : found[1];
}

hooks.render = renderLibrary;
hooks.reveal = revealInLibrary;
