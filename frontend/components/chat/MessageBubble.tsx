import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

import type { Message } from "@/lib/types";

type Props = { message: Message };

export default function MessageBubble({ message }: Props) {
  const isUser = message.role === "user";

  if (isUser) {
    return (
      <article className="flex justify-end">
        <div className="max-w-[85%]">
          <h2 className="mb-1.5 text-right text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            You
          </h2>
          <div className="rounded-2xl rounded-br-md bg-slate-900 px-4 py-2.5 text-[15px] leading-relaxed text-white">
            <p className="whitespace-pre-wrap break-words">{message.content}</p>
          </div>
        </div>
      </article>
    );
  }

  return (
    <article className="flex gap-3">
      <span
        aria-hidden="true"
        className="mt-6 grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-slate-900 text-[10px] font-semibold text-white"
      >
        CS
      </span>
      <div className="min-w-0 flex-1">
        <h2 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
          Close Sales Assistant
        </h2>
        <div className="rounded-2xl rounded-tl-md border border-slate-200 bg-white px-4 py-3 text-[15px] leading-relaxed text-slate-800 shadow-sm">
          <div className="prose-chat break-words">
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              components={{
                a: (props) => (
                  <a
                    {...props}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="font-medium text-blue-600 underline underline-offset-2"
                  />
                ),
              }}
            >
              {message.content}
            </ReactMarkdown>
          </div>
        </div>
      </div>
    </article>
  );
}
