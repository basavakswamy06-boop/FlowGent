import { Bot, Search, ShoppingBag, SlidersHorizontal } from 'lucide-react';

interface AgentStatusProps {
  activeAgents: boolean[];
}

const agents = [
  { name: 'Intake', icon: Bot },
  { name: 'Discovery', icon: Search },
  { name: 'Compare', icon: SlidersHorizontal },
  { name: 'Stores', icon: ShoppingBag },
];

export function AgentStatus({ activeAgents }: AgentStatusProps) {
  return (
    <div className="agent-stack" aria-label="Agent status">
      {agents.map(({ name, icon: Icon }, index) => (
        <div key={name} className={`agent-dot ${activeAgents[index] ? 'active' : ''}`} title={`${name} agent`}>
          <Icon className="size-3.5" />
        </div>
      ))}
    </div>
  );
}
