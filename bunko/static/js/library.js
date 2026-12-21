// The library's workspaces and projects: sidebar sections like Recent and Favorites. Their groupings (a
// workspace, Projects, a project, Worktrees, Folders) are names, not folders, drawn as rows with their own icons.
// Documents, each worktree, and each folder are real folders, drawn like the file tree below them. A workspace's
// or project's folder can be made a section of its own, drawn right under its owner with its own icon.

import { API, api } from "./api.js";
import { $, h, placePopover, toast } from "./dom.js";
import { ICONS, icon } from "./icons.js";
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
function folderRow(rows, path, label, glyph, depth, { hint, title, tools } = {}) {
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
      tools && h("span", { class: "row-tools" }, tools),
    ),
  );
  if (!open) return;
  if (!tree.children.has(path)) rows.push(h("div", { class: "row empty", style: `--d:${depth + 2}` }, "Loading…"));
  else if (!tree.children.get(path).length)
    rows.push(h("div", { class: "row empty", style: `--d:${depth + 2}` }, "Empty"));
  else treeRows(path, depth + 1, rows);
}

// A project's or workspace's own things: Documents (older files at the top of its folder, if any), its
// sections, and a Folders grouping for the rest.
function ownRows(rows, owner, kind, key, inside, between) {
  if (owner.has_documents) folderRow(rows, owner.documents, "Documents", "docs", inside, { title: owner.root });
  for (const folder of owner.folders) if (folder.section) ownFolderRow(rows, owner, kind, folder, inside);
  if (between) between();
  const plain = owner.folders.filter((folder) => !folder.section);
  if (plain.length) {
    group(rows, `${key}:folders`, "Folders", inside, {
      glyph: "folder",
      count: plain.length,
      fill: (deeper) => {
        for (const folder of plain) ownFolderRow(rows, owner, kind, folder, deeper);
      },
    });
  }
}

function projectRows(rows, project, prefix, depth) {
  const key = `${prefix}p:${project.name}`;
  group(rows, key, project.name, depth, {
    glyph: "project",
    title: project.repo ? `${project.name}: ${project.repo}` : project.name,
    fill: (inside) => {
      ownRows(rows, project, "project", key, inside);
      if (project.folder)
        folderRow(rows, project.folder.path, project.folder.name, "folder", inside, { title: project.folder.root });
      if (!project.worktrees.length) return;
      group(rows, `${key}:worktrees`, "Worktrees", inside, {
        glyph: "branch",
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

// The workspace to open the first time the sidebar shows the library: the first with something in it.
function openFirstWorkspace(workspaces) {
  if (store.get("libraryOpened", false)) return;
  const first = workspaces.find((item) => item.projects.length || item.folders.length) || workspaces[0];
  if (first) groups.add(`ws:${first.name}`);
  store.set("groups", [...groups]);
  store.set("libraryOpened", true);
}

// The icons a workspace's section can have, in the order the menu offers them.
const SECTION_ICONS = ["folder", "flask", "docs", "database", "chart", "box", "star"];

export function closeFolderMenu() {
  $("#foldermenu")?.remove();
  document.removeEventListener("pointerdown", clickAway, true);
}

function clickAway(event) {
  if (!event.target.closest("#foldermenu")) closeFolderMenu();
}

async function setSection(owner, kind, folder, icon) {
  closeFolderMenu();
  let response;
  try {
    response = await fetch(`${API}library`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Bunko-Request": "1" },
      body: JSON.stringify({ op: "section", [kind]: owner.name, folder: folder.name, icon }),
    });
  } catch {
    toast("Couldn't reach the server.");
    return;
  }
  let data = {};
  try {
    data = await response.json();
  } catch {
    /* not JSON */
  }
  if (!response.ok) {
    toast(data.error || "Couldn't change it.");
    return;
  }
  state.library = data;
  renderLibrary();
}

// The menu of a project's or workspace's folder: make it a section of its own, with an icon, or put it back.
function openFolderMenu(anchor, owner, kind, folder) {
  const open = $("#foldermenu");
  closeFolderMenu();
  if (open?.anchor === anchor) return;
  const choices = SECTION_ICONS.map((name) =>
    h(
      "button",
      {
        class: `icon-choice${folder.section === name ? " sel" : ""}`,
        title: name,
        "aria-label": name,
        "data-icon": name,
        onclick: () => setSection(owner, kind, folder, name),
      },
      icon(name),
    ),
  );
  const menu = h(
    "div",
    { id: "foldermenu", class: "popover foldermenu", role: "dialog", "aria-label": `${folder.name} in the sidebar` },
    h("div", { class: "menu-title" }, folder.section ? "Section icon" : `Make a ${kind} section`),
    h(
      "p",
      null,
      folder.section
        ? `${folder.name} is shown right under ${owner.name}.`
        : `Show ${folder.name} right under ${owner.name}, with this icon:`,
    ),
    h("div", { class: "icon-choices" }, choices),
    folder.section &&
      h("button", { class: "menu-action", onclick: () => setSection(owner, kind, folder, null) }, "Back to Folders"),
  );
  menu.anchor = anchor;
  document.body.append(menu);
  placePopover(menu, anchor);
  document.addEventListener("pointerdown", clickAway, true);
}

function folderMenuButton(owner, kind, folder) {
  if (!state.config.manage) return null;
  const button = h(
    "button",
    {
      class: "row-x",
      title: "Show in the sidebar…",
      "aria-label": `${folder.name}: show in the sidebar`,
      onclick: (event) => {
        event.preventDefault();
        event.stopPropagation();
        openFolderMenu(button, owner, kind, folder);
      },
    },
    icon("more"),
  );
  return button;
}

function ownFolderRow(rows, owner, kind, folder, depth) {
  const glyph = folder.section && ICONS[folder.section] ? folder.section : "folder";
  folderRow(rows, folder.path, folder.name, glyph, depth, {
    title: folder.root,
    tools: folderMenuButton(owner, kind, folder),
  });
}

function workspaceRows(rows, workspace, byName, depth) {
  const key = `ws:${workspace.name}`;
  group(rows, key, workspace.name, depth, {
    glyph: "workspace",
    title: workspace.root,
    fill: (inside) => {
      const members = workspace.projects.map((name) => byName.get(name)).filter(Boolean);
      ownRows(rows, workspace, "workspace", key, inside, () => {
        if (!members.length) return;
        group(rows, `${key}:projects`, "Projects", inside, {
          glyph: "grid",
          count: members.length,
          fill: (deeper) => {
            for (const project of members) projectRows(rows, project, `${key}:`, deeper);
          },
        });
      });
    },
  });
}

// Each section's rows sit one level in from its heading (the CSS adds that level), and each grouping's rows one
// level in from it.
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
    openFirstWorkspace(data.workspaces);
    const rows = [];
    if (!places.collapsed.has("workspaces")) {
      for (const workspace of data.workspaces) workspaceRows(rows, workspace, byName, 0);
    }
    sections.push(
      h(
        "section",
        { class: "place library-section", "data-section-key": "workspaces" },
        sectionHead("workspaces", "Workspaces", { count: data.workspaces.length }),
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
        { class: "place library-section", "data-section-key": "projects" },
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
  if (info.kind === "workspace") {
    places.collapsed.delete("workspaces");
    groups.add(`ws:${info.owner}`);
    const workspace = state.library.workspaces.find((item) => item.name === info.owner);
    const folder = workspace?.folders.find((item) => item.path === info.root);
    if (folder && !folder.section) groups.add(`ws:${info.owner}:folders`);
  } else {
    // Under its workspace when that's open, else in Projects.
    const project = state.library.projects.find((item) => item.name === info.owner);
    const home = project?.workspace;
    const inWorkspace = home && groups.has(`ws:${home}`) && !places.collapsed.has("workspaces");
    const prefix = inWorkspace ? `ws:${home}:` : "all:";
    if (inWorkspace) groups.add(`${prefix}projects`);
    else places.collapsed.delete("projects");
    groups.add(`${prefix}p:${info.owner}`);
    if (info.part === "worktrees") groups.add(`${prefix}p:${info.owner}:worktrees`);
    const folder = project?.folders.find((item) => item.path === info.root);
    if (folder && !folder.section) groups.add(`${prefix}p:${info.owner}:folders`);
  }
  store.set("groups", [...groups]);
  store.set("placesCollapsed", [...places.collapsed]);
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
    for (const folder of project.folders) roots.push([folder.path, folder.root]);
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
