/**
 * Galaxy Form Event Registry & Declarative Rules Engine (CSP-safe, zero eval)
 *
 * Usage (app-bundled JS):
 *   galaxy.ui.form.on("Sales Order", {
 *     refresh(frm) { ... },
 *     validate(frm) { ... },
 *     before_save(frm) { ... },
 *     customer(frm, value) { ... }, // field change handler
 *   });
 *
 * Declarative HTML attributes on field wrappers/controls:
 *   data-depends-on="status == 'Approved'"
 *   data-mandatory-depends-on="payment_type == 'Credit'"
 *   data-readonly-depends-on="docstatus == '1'"
 *   data-fetch-from="customer.email"
 */
(() => {
  "use strict";

  const root = (window.galaxy = window.galaxy || {});
  root.ui = root.ui || {};
  root.ui.form = root.ui.form || {};

  const registry = new Map();

  /** Safe, eval-free expression evaluator supporting simple comparisons & && / ||. */
  function evalCondition(expr, values) {
    const raw = String(expr || "").trim();
    if (!raw) return true;
    // Split OR clauses
    return raw.split("||").some((orPart) =>
      orPart
        .split("&&")
        .every((andPart) => evalAtomic(andPart.trim(), values)),
    );
  }

  function evalAtomic(clause, values) {
    if (!clause) return true;
    if (clause.startsWith("!")) {
      return !evalAtomic(clause.slice(1).trim(), values);
    }
    const m = clause.match(/^([a-zA-Z_][a-zA-Z0-9_]*)\s*(===|==|!==|!=|>=|<=|>|<)\s*(.+)$/);
    if (m) {
      const [, field, op, rawRhs] = m;
      const lhs = values[field];
      const rhs = parseLiteral(rawRhs.trim());
      switch (op) {
        case "==":
        case "===":
          return String(lhs ?? "") === String(rhs ?? "");
        case "!=":
        case "!==":
          return String(lhs ?? "") !== String(rhs ?? "");
        case ">":
          return Number(lhs) > Number(rhs);
        case ">=":
          return Number(lhs) >= Number(rhs);
        case "<":
          return Number(lhs) < Number(rhs);
        case "<=":
          return Number(lhs) <= Number(rhs);
      }
    }
    // Truthiness of a single fieldname
    const val = values[clause];
    if (typeof val === "boolean") return val;
    if (val === null || val === undefined) return false;
    const s = String(val).trim().toLowerCase();
    return s !== "" && s !== "0" && s !== "false";
  }

  function parseLiteral(token) {
    if (
      (token.startsWith("'") && token.endsWith("'")) ||
      (token.startsWith('"') && token.endsWith('"'))
    ) {
      return token.slice(1, -1);
    }
    if (token === "true") return true;
    if (token === "false") return false;
    if (token === "null" || token === "undefined") return null;
    if (!Number.isNaN(Number(token)) && token !== "") return Number(token);
    return token;
  }

  function readFormValues(form) {
    const out = {};
    form.querySelectorAll("[name],[data-field]").forEach((el) => {
      const key = el.dataset.field || el.name;
      if (!key) return;
      out[key] = el.type === "checkbox" ? el.checked : el.value;
    });
    return out;
  }

  function makeFrm(form, doctype) {
    return {
      doctype,
      form,
      get doc() {
        return readFormValues(form);
      },
      get_value(field) {
        const el = form.querySelector(`[data-field="${CSS.escape(field)}"],[name="${CSS.escape(field)}"]`);
        if (!el) return undefined;
        return el.type === "checkbox" ? el.checked : el.value;
      },
      set_value(field, value) {
        const el = form.querySelector(`[data-field="${CSS.escape(field)}"],[name="${CSS.escape(field)}"]`);
        if (!el) return;
        if (el.type === "checkbox") el.checked = Boolean(value);
        else el.value = value == null ? "" : String(value);
        el.dispatchEvent(new Event("change", { bubbles: true }));
      },
      toggle_display(field, show) {
        const wrap = form.querySelector(`[data-field-wrap="${CSS.escape(field)}"]`);
        if (wrap) wrap.hidden = !show;
      },
      toggle_reqd(field, reqd) {
        const el = form.querySelector(`[data-field="${CSS.escape(field)}"],[name="${CSS.escape(field)}"]`);
        if (el) el.required = Boolean(reqd);
      },
      set_read_only(field, ro) {
        const el = form.querySelector(`[data-field="${CSS.escape(field)}"],[name="${CSS.escape(field)}"]`);
        if (!el) return;
        if (el.tagName === "SELECT" || el.type === "checkbox") el.disabled = Boolean(ro);
        else el.readOnly = Boolean(ro);
      },
      refresh_rules() {
        applyDeclarativeRules(form);
      },
    };
  }

  function applyDeclarativeRules(form) {
    const values = readFormValues(form);
    form.querySelectorAll("[data-depends-on]").forEach((el) => {
      el.hidden = !evalCondition(el.dataset.dependsOn, values);
    });
    form.querySelectorAll("[data-mandatory-depends-on]").forEach((el) => {
      const target = el.matches("input,select,textarea") ? el : el.querySelector("input,select,textarea");
      if (target) target.required = evalCondition(el.dataset.mandatoryDependsOn, values);
    });
    form.querySelectorAll("[data-readonly-depends-on]").forEach((el) => {
      const target = el.matches("input,select,textarea") ? el : el.querySelector("input,select,textarea");
      if (!target) return;
      const ro = evalCondition(el.dataset.readonlyDependsOn, values);
      if (target.tagName === "SELECT" || target.type === "checkbox") target.disabled = ro;
      else target.readOnly = ro;
    });
  }

  async function applyFetchFrom(form, changedField) {
    const targets = Array.from(form.querySelectorAll("[data-fetch-from]")).filter((el) => {
      const spec = el.dataset.fetchFrom || "";
      return spec.startsWith(`${changedField}.`);
    });
    if (targets.length === 0) return;

    const sourceEl = form.querySelector(`[data-field="${CSS.escape(changedField)}"],[name="${CSS.escape(changedField)}"]`);
    const linkVal = sourceEl?.value;
    const linkDoctype = sourceEl?.dataset.linkDoctype || sourceEl?.dataset.options;
    if (!linkVal || !linkDoctype) return;

    try {
      const resp = await fetch(
        `/api/v1/resource/${encodeURIComponent(linkDoctype)}/${encodeURIComponent(linkVal)}`,
      );
      if (!resp.ok) return;
      const json = await resp.json();
      const doc = json.data || json;
      targets.forEach((el) => {
        const remoteField = (el.dataset.fetchFrom || "").split(".")[1];
        if (!remoteField || !(remoteField in doc)) return;
        const input = el.matches("input,select,textarea") ? el : el.querySelector("input,select,textarea");
        if (input && doc[remoteField] != null) {
          input.value = String(doc[remoteField]);
        }
      });
    } catch {
      // Network fetch_from errors must never break form editing
    }
  }

  function register(doctype, handlers) {
    if (!doctype || !handlers || typeof handlers !== "object") return;
    const list = registry.get(doctype) || [];
    list.push(handlers);
    registry.set(doctype, list);
  }

  function trigger(doctype, eventName, frm, arg) {
    const list = registry.get(doctype) || [];
    for (const h of list) {
      const fn = h[eventName];
      if (typeof fn === "function") fn(frm, arg);
    }
  }

  function attach(form) {
    if (!form || form.dataset.gxEventsBound === "1") return;
    form.dataset.gxEventsBound = "1";
    const doctype = form.dataset.doctype || form.dataset.definition || "";
    const frm = makeFrm(form, doctype);
    applyDeclarativeRules(form);
    trigger(doctype, "refresh", frm);

    form.addEventListener("input", (event) => {
      const el = event.target.closest("[data-field],[name]");
      applyDeclarativeRules(form);
      if (el) {
        const key = el.dataset.field || el.name;
        trigger(doctype, key, frm, el.type === "checkbox" ? el.checked : el.value);
      }
    });

    form.addEventListener("change", (event) => {
      const el = event.target.closest("[data-field],[name]");
      applyDeclarativeRules(form);
      if (el) {
        const key = el.dataset.field || el.name;
        applyFetchFrom(form, key);
        trigger(doctype, key, frm, el.type === "checkbox" ? el.checked : el.value);
      }
    });

    form.addEventListener("submit", (event) => {
      try {
        trigger(doctype, "validate", frm);
        trigger(doctype, "before_save", frm);
      } catch (err) {
        event.preventDefault();
        // Surface validation errors cleanly via native browser alert if no custom handler exists
        window.alert(err?.message || "Validation blocked saving this record.");
      }
    });
  }

  root.ui.form.on = register;
  root.ui.form.evalCondition = evalCondition;
  root.ui.form.applyRules = applyDeclarativeRules;
  root.ui.form.attach = attach;
  root.ui.form.trigger = trigger;

  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("form[data-doctype], form[data-doctype-builder]").forEach(attach);
  });
})();
