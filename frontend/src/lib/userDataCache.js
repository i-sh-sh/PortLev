// In-memory data for one authenticated session. Old requests cannot publish into a new one.
export function createUserDataCache(request, changed = () => {}) {
  let owner = null;
  let generation = 0;
  let entries = {};
  const publish = () => changed({ uid: owner, resources: { ...entries } });
  function reset(uid = null) {
    owner = uid;
    generation++;
    entries = {};
    publish();
  }
  function set(uid, key, data) {
    if (owner !== uid) return;
    entries[key] = { data, ready: true, loading: false, error: null };
    publish();
  }
  function load(uid, key, path, force = false) {
    if (!uid || uid !== owner) return Promise.resolve(null);
    const previous = entries[key];
    if (!force && previous?.loading) return previous.promise;
    if (!force && previous?.ready) return Promise.resolve(previous.data);
    const epoch = generation;
    const entry = { data: previous?.data ?? null, ready: previous?.ready ?? false, loading: true, error: null };
    entries[key] = entry;
    const current = () => owner === uid && generation === epoch && entries[key] === entry;
    entry.promise = Promise.resolve().then(() => request(path)).then(data => {
      if (!current()) return owner === uid && generation === epoch ? entries[key]?.data ?? null : null;
      entries[key] = { data, ready: true, loading: false, error: null };
      publish();
      return data;
    }, error => {
      if (current()) {
        entries[key] = { data: entry.data, ready: entry.ready, loading: false, error };
        publish();
      }
      throw error;
    });
    publish();
    return entry.promise;
  }
  return { reset, set, load };
}
