// Paths in the served workspaces, and the URLs for them. Every path starts with its workspace's name.

export const encodePath = (path) => path.split("/").map(encodeURIComponent).join("/");

export const rawUrl = (path) => `/${encodePath(path)}`;

// Paths are percent-encoded, so a literal "?" can only start the parameters:
// #/notes/plan.md?line=42&q=term or #/clips/a.mp4?t=12.5
export const appUrl = (path, params) => `#/${encodePath(path)}${params ? `?${new URLSearchParams(params)}` : ""}`;

export const baseName = (path) => path.split("/").pop();

export const parentOf = (path) => path.split("/").slice(0, -1).join("/");

export const join = (dir, name) => (dir ? `${dir}/${name}` : name);

export const extOf = (name) => (name.includes(".") ? name.split(".").pop().toLowerCase() : "");

// With one workspace, its name is left out of what people see: the tree, breadcrumbs, and lists start inside it.
let home = "";

export function setHome(name) {
  home = name || "";
}

export const homePath = () => home;

// The library's folders sit under _projects/ and _workspaces/ (see catalog.py): each is three segments
// (<kind>/<name>/documents) or four (<kind>/<name>/worktrees|folder|folders/<folder>).
export const isLibrary = (path) => /^_(projects|workspaces)\//.test(path);

export function libraryRoot(path) {
  if (!isLibrary(path)) return null;
  const parts = path.split("/");
  const size = parts[2] === "documents" ? 3 : 4;
  if (parts.length < size) return null;
  return {
    root: parts.slice(0, size).join("/"),
    rest: parts.slice(size).join("/"),
    kind: parts[0] === "_projects" ? "project" : "workspace",
    owner: parts[1],
    part: parts[2],
    folder: size === 4 ? parts[3] : null,
    label: parts[2] === "documents" ? "Documents" : parts[3],
  };
}

export function visiblePath(path) {
  if (isLibrary(path)) {
    const info = libraryRoot(path);
    if (!info) return path.split("/")[1] || "";
    return `${info.owner} › ${info.label}${info.rest ? `/${info.rest}` : ""}`;
  }
  return home && path.startsWith(`${home}/`) ? path.slice(home.length + 1) : path === home ? "" : path;
}
