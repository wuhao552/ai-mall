/**
 * 把服务端给出的链接收敛为站内路径。只接受 `/` 开头的路径或同源地址，
 * 其他一律返回 null（外链、协议相对地址、javascript: 等）。
 */
export function toInternalPath(url: string | null | undefined, basename = ""): string | null {
  if (!url || /[\\\s]/.test(url) || [...url].some((char) => char.charCodeAt(0) < 32)) return null;
  if (!url.startsWith("/") && !/^https?:\/\//i.test(url)) return null;
  let parsed: URL;
  try {
    parsed = new URL(url, window.location.origin);
  } catch {
    return null;
  }
  if (parsed.origin !== window.location.origin) return null;
  let path = parsed.pathname;
  if (basename) {
    if (path !== basename && !path.startsWith(`${basename}/`)) return null;
    path = path.slice(basename.length) || "/";
  }
  return path + parsed.search + parsed.hash;
}

/** 商品图片只从本站 `/media/` 加载。 */
export function toMediaUrl(url: string | null | undefined): string | null {
  const path = toInternalPath(url);
  return path?.startsWith("/media/") ? path : null;
}
