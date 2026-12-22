/**
 * 判断输入更像关键词还是一句需求。只决定默认按钮，用户随时可以切换，
 * 所以规则保持简单、可预期。
 */
export function looksLikeNeed(text: string): boolean {
  const value = text.trim();
  if (value.length < 4) return false;
  return (
    /适合|送给|送人|礼物|推荐|预算|以内|以下|想要|想买|想给|需要|帮我|哪款|哪个|怎么|有没有|对比|比较|[？?]/.test(
      value,
    ) ||
    /\d+\s*(元|块|岁)/.test(value) ||
    value.length >= 12
  );
}
