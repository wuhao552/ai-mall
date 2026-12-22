import { Fragment, type ReactNode } from "react";
import { cn } from "../../lib/utils";

function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, index) =>
    part.startsWith("**") && part.endsWith("**") && part.length > 4 ? (
      <strong key={index} className="font-semibold">
        {part.slice(2, -2)}
      </strong>
    ) : (
      <Fragment key={index}>{part}</Fragment>
    ),
  );
}

/** 只识别段落、列表和加粗；其余内容一律按纯文本显示，不解析 HTML 或链接。 */
export function RichText({ text, writing = false }: { text: string; writing?: boolean }) {
  const blocks: { list: boolean; lines: string[] }[] = [];
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line) {
      blocks.push({ list: false, lines: [] });
      continue;
    }
    const bullet = /^(?:[-*•]|\d+[.、])\s+/.exec(line);
    const last = blocks.at(-1);
    const content = bullet ? line.slice(bullet[0].length) : line.replace(/^#{1,4}\s+/, "");
    if (last && last.lines.length > 0 && last.list === Boolean(bullet)) last.lines.push(content);
    else blocks.push({ list: Boolean(bullet), lines: [content] });
  }
  return (
    <div
      className={cn(
        "max-w-[68ch] space-y-2 wrap-anywhere",
        writing &&
          "[&>:last-child]:after:ml-0.5 [&>:last-child]:after:animate-pulse [&>:last-child]:after:text-ai [&>:last-child]:after:content-['▎']",
      )}
    >
      {blocks
        .filter((block) => block.lines.length > 0)
        .map((block, index) =>
          block.list ? (
            <ul key={index} className="list-disc space-y-1 pl-5 marker:text-muted-foreground">
              {block.lines.map((line, i) => (
                <li key={i}>{inline(line)}</li>
              ))}
            </ul>
          ) : (
            <p key={index} className="whitespace-pre-line">
              {inline(block.lines.join("\n"))}
            </p>
          ),
        )}
    </div>
  );
}
