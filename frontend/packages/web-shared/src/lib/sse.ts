export interface SseMessage {
  event: string;
  data: string;
}

/**
 * 解析 `text/event-stream`。处理任意分块（包括多字节字符中间切开）、多行 data、
 * 注释心跳和 CRLF。提前退出循环会取消底层流。
 */
export async function* parseSse(stream: ReadableStream<Uint8Array>): AsyncGenerator<SseMessage> {
  const reader = stream.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let event = "";
  let data: string[] = [];

  const consume = (line: string): SseMessage | null => {
    if (line === "") {
      const message = data.length ? { event: event || "message", data: data.join("\n") } : null;
      event = "";
      data = [];
      return message;
    }
    if (line.startsWith(":")) return null;
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    const value = colon === -1 ? "" : line.slice(colon + 1).replace(/^ /, "");
    if (field === "event") event = value;
    else if (field === "data") data.push(value);
    return null;
  };

  try {
    while (true) {
      const { done, value } = await reader.read();
      buffer += done ? decoder.decode() : decoder.decode(value, { stream: true });
      // 末尾的 \r 可能是被切开的 \r\n，留到下一块再判断。
      const ready = !done && buffer.endsWith("\r") ? buffer.length - 1 : buffer.length;
      const lines = buffer.slice(0, ready).split(/\r\n|\n|\r/);
      buffer = (lines.pop() ?? "") + buffer.slice(ready);
      for (const line of lines) {
        const message = consume(line);
        if (message) yield message;
      }
      // 规范要求：没有以空行结束的事件不派发。
      if (done) return;
    }
  } finally {
    await reader.cancel().catch(() => undefined);
  }
}
