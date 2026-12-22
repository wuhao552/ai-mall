const moneyFormatters = new Map<string, Intl.NumberFormat>();

/** 整数金额省略小数：159900 → ¥1,599；1590 → ¥15.90。 */
export function formatMoney(minor: number, currency: string): string {
  const digits = minor % 100 === 0 ? 0 : 2;
  const key = `${currency}:${digits}`;
  let formatter = moneyFormatters.get(key);
  if (!formatter) {
    formatter = new Intl.NumberFormat("zh-CN", {
      style: "currency",
      currency,
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    });
    moneyFormatters.set(key, formatter);
  }
  return formatter.format(minor / 100);
}

export function formatPriceRange(min: number, max: number, currency: string): string {
  return min === max ? formatMoney(min, currency) : `${formatMoney(min, currency)} 起`;
}

export function formatNumber(value: number): string {
  return value.toLocaleString("zh-CN");
}

export function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString("zh-CN", {
    month: "numeric",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString("zh-CN", { year: "numeric", month: "long", day: "numeric" });
}

export function formatRelative(iso: string, now = Date.now()): string {
  const minutes = Math.round((new Date(iso).getTime() - now) / 60_000);
  const abs = Math.abs(minutes);
  if (abs < 1) return "刚刚";
  const [value, unit] =
    abs < 60 ? [abs, "分钟"] : abs < 1440 ? [Math.round(abs / 60), "小时"] : [Math.round(abs / 1440), "天"];
  return `${value} ${unit}${minutes < 0 ? "前" : "后"}`;
}
