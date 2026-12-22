import { resetDemo } from "../../lib/demo-flag";

/** 演示模式的固定标识，避免把脚本回复误认为真实的 AI 结果。 */
export function DemoNotice() {
  if (!__DEMO_MODE__) return null;
  return (
    <div
      data-demo-notice
      className="sticky top-0 z-40 flex h-(--notice) items-center justify-center gap-x-3 bg-foreground px-4 whitespace-nowrap text-[13px] text-background"
    >
      <span>
        演示模式：数据为虚构<span className="max-sm:hidden">，助手回复来自脚本</span>
      </span>
      <button type="button" className="underline underline-offset-2 outline-offset-0!" onClick={resetDemo}>
        重置数据
      </button>
    </div>
  );
}
