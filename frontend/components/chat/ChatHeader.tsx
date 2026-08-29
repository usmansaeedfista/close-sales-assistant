type Props = { connected: boolean };

export default function ChatHeader({ connected }: Props) {
  return (
    <header className="sticky top-0 z-10 border-b border-slate-200/80 bg-white/85 backdrop-blur-md">
      <div className="mx-auto flex max-w-3xl items-center justify-between gap-4 px-4 py-3.5 sm:px-6">
        <div className="flex min-w-0 items-center gap-3">
          <span
            aria-hidden="true"
            className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-slate-900 text-[13px] font-semibold tracking-tight text-white"
          >
            CS
          </span>
          <div className="min-w-0">
            <h1 className="truncate text-[15px] font-semibold tracking-tight text-slate-900">
              Close Sales Assistant
            </h1>
            <p className="truncate text-[13px] text-slate-500">
              AI assistant connected to Close CRM
            </p>
          </div>
        </div>

        <div
          className={`flex shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${
            connected
              ? "border-emerald-200 bg-emerald-50 text-emerald-700"
              : "border-slate-200 bg-slate-50 text-slate-500"
          }`}
          role="status"
          aria-live="polite"
        >
          <span
            aria-hidden="true"
            className={`h-1.5 w-1.5 rounded-full ${
              connected ? "bg-emerald-500" : "bg-slate-400"
            }`}
          />
          <span className="hidden sm:inline">
            {connected ? "Connected" : "Connecting"}
          </span>
        </div>
      </div>
    </header>
  );
}
