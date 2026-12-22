import { clientConfig } from "./config";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly requestId: string | null = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const FALLBACK: Record<string, string> = {
  UNAUTHENTICATED: "没有识别到当前身份，请检查本地演示身份配置后刷新页面。",
  FORBIDDEN: "当前身份没有权限进行这项操作。",
  NOT_FOUND: "内容不存在，或已经下架。",
  VALIDATION_FAILED: "提交的内容不符合要求，请检查后重试。",
  STALE_TARGET_VERSION: "目标数据已经变化，请刷新后再决定。",
  RATE_LIMITED: "操作太频繁，请稍等片刻再试。",
  SERVICE_UNAVAILABLE: "服务暂时不可用，请稍后重试。",
  NETWORK: "连接不上服务，请检查网络或确认服务已启动。",
};

/** 面向用户的说明。不展示服务端内部错误码或英文详情。 */
export function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    return (
      FALLBACK[error.code] ??
      (error.status >= 500 ? "服务处理失败，请稍后重试。" : "这次操作没有完成，请刷新后重试。")
    );
  }
  return FALLBACK.NETWORK!;
}

async function toApiError(response: Response): Promise<ApiError> {
  let body: Record<string, unknown> = {};
  try {
    const parsed: unknown = await response.json();
    if (parsed && typeof parsed === "object") body = parsed as Record<string, unknown>;
  } catch {
    // 网关可能返回非 JSON 错误页，按状态码处理即可。
  }
  const code =
    typeof body.code === "string"
      ? body.code
      : response.status >= 502 && response.status <= 504
        ? "SERVICE_UNAVAILABLE"
        : "INTERNAL_ERROR";
  const detail = typeof body.detail === "string" ? body.detail : response.statusText;
  const requestId =
    typeof body.requestId === "string" ? body.requestId : response.headers.get("X-Request-Id");
  return new ApiError(response.status, code, detail, requestId);
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  query?: Record<string, string | number | undefined | null>;
  idempotencyKey?: string;
  accept?: string;
  signal?: AbortSignal;
}

export async function request(
  service: "api" | "agent",
  path: string,
  options: RequestOptions = {},
): Promise<Response> {
  const { apiBase, agentBase, identityHeaders, fetch } = clientConfig();
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(options.query ?? {})) {
    if (value !== undefined && value !== null && value !== "") query.set(key, String(value));
  }
  const suffix = query.size ? `?${query}` : "";
  const headers: Record<string, string> = {
    Accept: options.accept ?? "application/json",
    ...identityHeaders(),
  };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (options.idempotencyKey) headers["Idempotency-Key"] = options.idempotencyKey;

  let response: Response;
  try {
    response = await fetch(`${service === "api" ? apiBase : agentBase}/v1${path}${suffix}`, {
      method: options.method ?? "GET",
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: options.signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(0, "NETWORK", "network failure");
  }
  if (!response.ok) throw await toApiError(response);
  return response;
}

async function json<T>(service: "api" | "agent", path: string, options?: RequestOptions): Promise<T> {
  const response = await request(service, path, options);
  const text = await response.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

export const api = <T>(path: string, options?: RequestOptions) => json<T>("api", path, options);
export const agent = <T>(path: string, options?: RequestOptions) => json<T>("agent", path, options);
