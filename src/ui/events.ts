const CHANGED = "haqgen:changed";

/** Tells an open panel that settings changed elsewhere (the settings page), so it reloads. */
export function notifyChanged(): void {
  window.dispatchEvent(new Event(CHANGED));
}

export function onChanged(listener: () => void): () => void {
  window.addEventListener(CHANGED, listener);
  return () => window.removeEventListener(CHANGED, listener);
}
