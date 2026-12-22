import { api, type BehaviorEvent } from "web-shared";

const SESSION_KEY = "behavior-session";

function sessionId(): string {
  let id = sessionStorage.getItem(SESSION_KEY);
  if (!id) {
    id = crypto.randomUUID();
    sessionStorage.setItem(SESSION_KEY, id);
  }
  return id;
}

/** 上报白名单行为事件。失败不影响用户操作，也不提示。 */
export function track(event: BehaviorEvent) {
  api("/events", {
    method: "POST",
    body: { eventId: crypto.randomUUID(), sessionId: sessionId(), ...event },
  }).catch(() => undefined);
}
