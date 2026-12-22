export const DEMO_STORAGE_PREFIX = "proactive-commerce-demo:";

export function resetDemo() {
  for (const key of Object.keys(localStorage)) {
    if (key.startsWith(DEMO_STORAGE_PREFIX)) localStorage.removeItem(key);
  }
  window.location.reload();
}
