import { formatMoney, type MemoryFact } from "web-shared";

/** 把一条记忆写成用户看得懂的短句。 */
export function describeFact(fact: MemoryFact): string {
  const { value } = fact;
  if (
    fact.factKey === "budget_max_minor" &&
    typeof value.amountMinor === "number" &&
    typeof value.currency === "string"
  )
    return `预算在 ${formatMoney(value.amountMinor, value.currency)} 以内`;
  if (fact.factKey === "preferred_category" && typeof value.category === "string")
    return `对${value.category}感兴趣`;
  const readable = Object.values(value).filter(
    (item) => typeof item === "string" || typeof item === "number",
  );
  return readable.length ? readable.join("、") : "一条购物偏好";
}
