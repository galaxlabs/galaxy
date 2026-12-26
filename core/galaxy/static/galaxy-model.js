/** galaxy-model.js — Client-side metadata and document cache (Phase 1).
 *
 * Philosophical equivalent of Frappe's `model/model.js` and `locals` global.
 * Metadata is loaded once per DocType, documents are cached by identity.
 */
(() => {
  "use strict";

  const galaxy = window.galaxy || {};
  const locals = { DocType: {}, documents: {} };
  const encode = encodeURIComponent;

  /** Load DocType metadata from server, cache in locals.DocType[doctype]. */
  async function withDoctype(doctype) {
    if (locals.DocType[doctype]) return locals.DocType[doctype];
    const response = await fetch(`/api/v1/meta/doctypes/${encode(doctype)}`);
    if (!response.ok) throw new Error(`Failed to load metadata for ${doctype}`);
    const meta = await response.json();
    locals.DocType[doctype] = meta;
    return meta;
  }

  /** Load a document from server, cache in locals.documents[doctype][name]. */
  async function withDoc(doctype, name) {
    const byType = locals.documents[doctype] || {};
    if (byType[name]) return byType[name];
    const response = await fetch(`/api/v1/resource/${encode(doctype)}/${encode(name)}`);
    if (!response.ok) throw new Error(`Failed to load ${doctype} ${name}`);
    const result = await response.json();
    const doc = result.data;
    byType[name] = doc;
    locals.documents[doctype] = byType;
    return doc;
  }

  /** Create a new document shell from metadata defaults. */
  function getNewDoc(doctype) {
    const meta = locals.DocType[doctype];
    if (!meta) throw new Error(`Metadata not loaded for ${doctype}`);
    const doc = { doctype, __new: true };
    for (const field of meta.fields) {
      if (field.default !== null && field.default !== undefined) {
        doc[field.fieldname] = field.default;
      }
    }
    return doc;
  }

  /** Get cached metadata without loading. */
  function getMeta(doctype) {
    return locals.DocType[doctype] || null;
  }

  /** Get cached document without loading. */
  function getDoc(doctype, name) {
    return locals.documents[doctype]?.[name] || null;
  }

  /** Set a field value on a cached document. */
  function setDocValue(doctype, name, fieldname, value) {
    const doc = locals.documents[doctype]?.[name];
    if (!doc) return;
    doc[fieldname] = value;
  }

  /** Clear the entire client-side cache. */
  function clearCache() {
    locals.DocType = {};
    locals.documents = {};
  }

  /** Clear cache for one DocType. */
  function clearDoctypeCache(doctype) {
    delete locals.DocType[doctype];
    delete locals.documents[doctype];
  }

  galaxy.model = {
    locals,
    withDoctype,
    withDoc,
    getNewDoc,
    getMeta,
    getDoc,
    setDocValue,
    clearCache,
    clearDoctypeCache,
  };
  window.galaxy = galaxy;
})();
