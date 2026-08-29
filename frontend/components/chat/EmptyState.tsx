const SUGGESTED_PROMPTS = [
  "Show me my recent leads",
  "What opportunities are currently open?",
  "Summarize my sales pipeline",
  "Which leads need follow-up?",
];

type Props = { onSelect: (prompt: string) => void };

export default function EmptyState({ onSelect }: Props) {
  return (
    <div className="flex flex-col items-center px-1 py-10 text-center sm:py-16">
      <span
        aria-hidden="true"
        className="grid h-12 w-12 place-items-center rounded-2xl border border-slate-200 bg-white shadow-sm"
      >
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="h-5 w-5 text-slate-700"
        >
          <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
        </svg>
      </span>

      <h2 className="mt-5 text-xl font-semibold tracking-tight text-slate-900 sm:text-2xl">
        Ask about your sales data
      </h2>
      <p className="mt-2 max-w-md text-[15px] leading-relaxed text-slate-500">
        Ask questions about leads, opportunities and pipeline. Answers come from
        your live Close CRM.
      </p>

      <ul className="mt-8 grid w-full max-w-xl gap-2.5 sm:grid-cols-2">
        {SUGGESTED_PROMPTS.map((prompt) => (
          <li key={prompt}>
            <button
              type="button"
              onClick={() => onSelect(prompt)}
              className="group flex w-full items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 text-left text-sm text-slate-700 shadow-sm transition hover:-translate-y-px hover:border-slate-300 hover:shadow-md focus:outline-none focus-visible:ring-2 focus-visible:ring-slate-900 focus-visible:ring-offset-2"
            >
              <span>{prompt}</span>
              <svg
                aria-hidden="true"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="h-4 w-4 shrink-0 text-slate-300 transition group-hover:translate-x-0.5 group-hover:text-slate-500"
              >
                <path d="M5 12h14M12 5l7 7-7 7" />
              </svg>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
