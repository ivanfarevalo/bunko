// House theme behavior, standard DOM only. Inlined in <head> before any stylesheet link: an inline script after a
// stylesheet waits for it, so a slow font server would hold everything up. The saved light/dark choice is applied
// right away, to avoid a flash; the rest binds once the page is parsed.
(() => {
  const WIDTH_KEY = "houseStyle.playerFrameWidth";
  // The same key and format as the Bunko app's own switch. Inside Bunko the document shares its origin, so the two
  // switches follow each other through the browser's storage event.
  const THEME_KEY = "bunko.theme";

  function stored(key) {
    try {
      return localStorage.getItem(key);
    } catch (_e) {
      return null;
    }
  }
  function store(key, value) {
    try {
      if (value) localStorage.setItem(key, value);
      else localStorage.removeItem(key);
    } catch (_e) {}
  }

  function applyTheme(value) {
    let mode = null;
    try {
      mode = JSON.parse(value);
    } catch (_e) {}
    if (mode === "light" || mode === "dark") document.documentElement.dataset.theme = mode;
    else delete document.documentElement.dataset.theme;
  }
  applyTheme(stored(THEME_KEY));
  window.addEventListener("storage", (event) => {
    if (event.key === THEME_KEY) applyTheme(event.newValue);
  });

  function el(tag, props, children) {
    const node = document.createElement(tag);
    Object.keys(props || {}).forEach((key) => {
      if (key === "text") node.textContent = props[key];
      else node.setAttribute(key, props[key]);
    });
    (children || []).forEach((child) => {
      node.appendChild(child);
    });
    return node;
  }
  function meta(name) {
    const tag = document.querySelector(`meta[name="bunko:${name}"]`);
    return tag ? tag.getAttribute("content") : "";
  }

  // The byline under the title: status badge, updated date, and the light/dark switch.
  function byline() {
    const line = document.querySelector("header .byline");
    if (!line) return;
    const status = (meta("status") || "").toLowerCase();
    if (status) line.appendChild(el("span", { class: `status ${status}`, text: status }));
    const updated = meta("updated");
    if (updated) {
      const date = new Date(`${updated}T00:00:00`);
      const text = Number.isNaN(date.getTime())
        ? updated
        : date.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
      line.appendChild(el("span", { class: "updated", text: `Updated ${text}` }));
    }
    const toggle = el("button", {
      type: "button",
      class: "theme-switch",
      title: "Switch light and dark",
      "aria-label": "Switch light and dark",
    });
    toggle.addEventListener("click", () => {
      const root = document.documentElement;
      const dark = root.dataset.theme
        ? root.dataset.theme === "dark"
        : matchMedia("(prefers-color-scheme: dark)").matches;
      root.dataset.theme = dark ? "light" : "dark";
      store(THEME_KEY, JSON.stringify(root.dataset.theme));
    });
    line.appendChild(toggle);
  }

  // Code blocks get a copy button.
  function codeBlocks() {
    document.querySelectorAll("main pre").forEach((pre) => {
      if (pre.closest(".no-copy") || pre.querySelector(".copy")) return;
      const button = el("button", { type: "button", class: "copy", text: "Copy" });
      button.addEventListener("click", () => {
        const text = (pre.querySelector("code") || pre).textContent;
        const done = () => {
          button.textContent = "Copied";
          setTimeout(() => {
            button.textContent = "Copy";
          }, 1200);
        };
        if (navigator.clipboard) {
          navigator.clipboard.writeText(text).then(done, () => {});
          return;
        }
        const area = el("textarea", { style: "position:fixed;opacity:0" });
        area.value = text;
        document.body.appendChild(area);
        area.select();
        document.execCommand("copy");
        area.remove();
        done();
      });
      pre.appendChild(button);
    });
  }

  // Data tables sort by a column on click: ascending, descending, then back to the original order.
  function sortableTables() {
    document.querySelectorAll("table.data:not(.no-sort)").forEach((table) => {
      const body = table.tBodies[0];
      const head = table.tHead?.rows[0];
      if (!body || !head) return;
      const original = Array.prototype.slice.call(body.rows);
      Array.prototype.forEach.call(head.cells, (cell, column) => {
        cell.tabIndex = 0;
        cell.setAttribute("aria-sort", "none");
        function sort() {
          const next = { none: "ascending", ascending: "descending", descending: "none" }[
            cell.getAttribute("aria-sort")
          ];
          Array.prototype.forEach.call(head.cells, (other) => {
            other.setAttribute("aria-sort", "none");
          });
          cell.setAttribute("aria-sort", next);
          const rows = original.slice();
          if (next !== "none") {
            const sign = next === "ascending" ? 1 : -1;
            rows.sort((a, b) => sign * compare(value(a, column), value(b, column)));
          }
          rows.forEach((row) => {
            body.appendChild(row);
          });
        }
        cell.addEventListener("click", sort);
        cell.addEventListener("keydown", (event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            sort();
          }
        });
      });
    });
  }
  function value(row, column) {
    const cell = row.cells[column];
    if (!cell) return "";
    return cell.hasAttribute("data-sort") ? cell.getAttribute("data-sort") : cell.textContent.trim();
  }
  function compare(a, b) {
    const numbers = /^[-+]?[\d.,]+%?$/;
    const x = parseFloat(String(a).replace(/[,%]/g, ""));
    const y = parseFloat(String(b).replace(/[,%]/g, ""));
    if (numbers.test(a) && numbers.test(b) && !Number.isNaN(x) && !Number.isNaN(y)) return x - y;
    if (a === "") return b === "" ? 0 : 1;
    if (b === "") return -1;
    return String(a).localeCompare(String(b), undefined, { numeric: true });
  }

  // Frames: any figure showing an image, video, chart, or embedded page can expand in place into a large overlay,
  // with side handles for its width, or open in its own tab. The figure is restyled, never moved: moving an iframe
  // reloads it. Figures built with the player-frame markup bring their own toolbar.
  const MEDIA = "img, video, svg, iframe, canvas, .chart";
  const ICON = {
    expand: "M2 6V2h4M14 6V2h-4M2 10v4h4M14 10v4h-4",
    shrink: "M6 2v4H2M10 2v4h4M6 14v-4H2M10 14v-4h4",
    tab: "M9 2h5v5M14 2 7.5 8.5M12 9.5V14H2V4h4.5",
  };
  function icon(path, className) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 16 16");
    svg.setAttribute("aria-hidden", "true");
    if (className) svg.setAttribute("class", className);
    const line = document.createElementNS("http://www.w3.org/2000/svg", "path");
    line.setAttribute("d", path);
    svg.appendChild(line);
    return svg;
  }

  function frames() {
    let backdrop = document.querySelector(".pf-backdrop");
    if (!backdrop) {
      backdrop = el("div", { class: "pf-backdrop", "aria-hidden": "true" });
      document.body.appendChild(backdrop);
    }
    let open = null;

    function clamp(width) {
      const max = window.innerWidth * 0.98;
      return Math.max(Math.min(420, max), Math.min(max, width));
    }
    function readout(figure) {
      const label = figure.querySelector(".pf-width");
      if (label) label.textContent = `${Math.round(figure.getBoundingClientRect().width)} px`;
    }
    function setWidth(figure, width) {
      if (width) figure.style.setProperty("--pf-w", `${clamp(width)}px`);
      else figure.style.removeProperty("--pf-w");
      readout(figure);
    }
    function label(figure, expanded) {
      const button = figure.querySelector("[data-pf=expand]");
      if (!button) return;
      button.setAttribute("aria-expanded", expanded ? "true" : "false");
      button.title = expanded ? "Shrink (Esc)" : "Expand";
      button.setAttribute("aria-label", button.title);
    }
    function setOpen(figure) {
      if (open) {
        open.classList.remove("expanded");
        open.style.removeProperty("--pf-w");
        label(open, false);
      }
      open = figure;
      if (figure) {
        figure.classList.add("expanded");
        setWidth(figure, parseInt(stored(WIDTH_KEY) || "", 10) || 0);
        label(figure, true);
        const button = figure.querySelector("[data-pf=expand]");
        if (button) button.focus();
      }
      backdrop.classList.toggle("on", !!figure);
      document.body.classList.toggle("pf-open", !!figure);
    }

    function openInTab(figure) {
      const inline = figure.querySelector("canvas, .chart, svg:not(.pf-tools svg)");
      const media = figure.querySelector("iframe, video, img");
      if (media && !inline) {
        const source = media.currentSrc || media.src;
        if (source) return window.open(source, "_blank", "noopener");
      }
      // Inline content, such as a chart or a diagram: a standalone page with this page's styles.
      const copy = figure.cloneNode(true);
      copy.classList.remove("expanded");
      copy.querySelectorAll(".pf-tools, .pf-handle, .pf-bar").forEach((node) => {
        node.remove();
      });
      const styles = Array.prototype.map.call(document.querySelectorAll("style"), (s) => s.textContent).join("\n");
      const page =
        '<!doctype html><meta charset="utf-8"><title>' +
        document.title +
        "</title><style>" +
        styles +
        '</style><main style="display:block;max-width:none">' +
        copy.outerHTML +
        "</main>";
      window.open(URL.createObjectURL(new Blob([page], { type: "text/html" })), "_blank", "noopener");
    }

    function toolbar(figure) {
      const tools = el("div", { class: "pf-tools float" });
      const expand = el(
        "button",
        { type: "button", "data-pf": "expand", "aria-expanded": "false", title: "Expand", "aria-label": "Expand" },
        [icon(ICON.expand, "pf-expand"), icon(ICON.shrink, "pf-shrink")],
      );
      const tab = el("button", { type: "button", title: "Open in its own tab", "aria-label": "Open in its own tab" }, [
        icon(ICON.tab),
      ]);
      tab.addEventListener("click", () => {
        openInTab(figure);
      });
      tools.appendChild(el("span", { class: "pf-width", "aria-live": "polite" }));
      tools.appendChild(expand);
      tools.appendChild(tab);
      figure.insertBefore(tools, figure.firstChild);
      ["l", "r"].forEach((side) => {
        figure.appendChild(
          el("button", {
            type: "button",
            class: `pf-handle ${side}`,
            title: "Drag to change the width (double-click: full width)",
            "aria-label": "Width (arrow keys)",
          }),
        );
      });
    }

    function bind(figure) {
      figure.classList.add("frame");
      if (!figure.querySelector("[data-pf=expand]")) toolbar(figure);
      figure.querySelector("[data-pf=expand]").addEventListener("click", () => {
        setOpen(open === figure ? null : figure);
      });
      figure.querySelectorAll(".pf-handle").forEach((handle) => {
        const left = handle.classList.contains("l");
        handle.addEventListener("pointerdown", (event) => {
          event.preventDefault();
          handle.setPointerCapture(event.pointerId);
          figure.classList.add("dragging");
          document.body.classList.add("pf-dragging");
        });
        handle.addEventListener("pointermove", (event) => {
          if (!handle.hasPointerCapture(event.pointerId)) return;
          // The frame is centered: its width is twice the pointer's distance from the middle.
          setWidth(figure, 2 * Math.abs(event.clientX - window.innerWidth / 2));
        });
        function end(event) {
          if (!handle.hasPointerCapture(event.pointerId)) return;
          handle.releasePointerCapture(event.pointerId);
          figure.classList.remove("dragging");
          document.body.classList.remove("pf-dragging");
          store(WIDTH_KEY, String(Math.round(figure.getBoundingClientRect().width)));
        }
        handle.addEventListener("pointerup", end);
        handle.addEventListener("pointercancel", end);
        handle.addEventListener("dblclick", () => {
          setWidth(figure, 0);
          store(WIDTH_KEY, null);
        });
        handle.addEventListener("keydown", (event) => {
          if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
          event.preventDefault();
          const step = event.shiftKey ? 160 : 40;
          const wider = (event.key === "ArrowRight") !== left;
          setWidth(figure, figure.getBoundingClientRect().width + (wider ? step : -step));
          store(WIDTH_KEY, String(Math.round(figure.getBoundingClientRect().width)));
        });
      });
    }

    document.querySelectorAll("main figure").forEach((figure) => {
      if (figure.classList.contains("no-frame") || figure.parentElement.closest("figure")) return;
      if (figure.classList.contains("player") || figure.querySelector(MEDIA)) bind(figure);
    });
    backdrop.addEventListener("click", () => {
      setOpen(null);
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && open) setOpen(null);
    });
    window.addEventListener("resize", () => {
      if (open) setWidth(open, parseInt(stored(WIDTH_KEY) || "", 10) || 0);
    });
  }

  function init() {
    byline();
    codeBlocks();
    sortableTables();
    frames();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
