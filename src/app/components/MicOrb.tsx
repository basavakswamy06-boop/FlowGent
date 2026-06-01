import { AudioLines, Loader2, Mic } from 'lucide-react';

interface MicOrbProps {
  state: 'idle' | 'listening' | 'thinking';
  onClick: () => void;
}

export function MicOrb({ state, onClick }: MicOrbProps) {
  const icon = state === 'thinking'
    ? <Loader2 className="size-8 animate-spin" />
    : state === 'listening'
      ? <AudioLines className="size-8" />
      : <Mic className="size-8" />;

  const label = state === 'thinking' ? 'Thinking' : state === 'listening' ? 'Listening' : 'Voice';

  return (
    <button
      type="button"
      onClick={onClick}
      className={`mic-core ${state}`}
      aria-label={label}
      title={label}
    >
      <span className="mic-ring" />
      <span className="mic-glass">{icon}</span>
      <span className="text-sm font-semibold uppercase tracking-[0.16em] text-slate-300">{label}</span>
    </button>
  );
}
