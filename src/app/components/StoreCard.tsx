import { ExternalLink, Sparkles } from 'lucide-react';

interface Store {
  store: string;
  domain?: string;
  price: string;
  price_numeric?: number;
  link: string;
  bank_offers?: string[];
  is_cheapest: boolean;
}

interface StoreCardProps {
  store: Store;
}

export function StoreCard({ store }: StoreCardProps) {
  return (
    <a
      href={store.link}
      target="_blank"
      rel="noopener noreferrer"
      className={`store-card ${store.is_cheapest ? 'is-cheapest' : ''}`}
    >
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="truncate text-base font-semibold text-white">{store.store}</h3>
          {store.is_cheapest && (
            <span className="status-badge winner">
              <Sparkles className="size-3.5" />
              Best
            </span>
          )}
        </div>
        <div className="mt-2 text-3xl font-semibold leading-none text-amber-100">{store.price}</div>
        <p className="mt-2 line-clamp-1 text-xs text-slate-400">
          {store.bank_offers && store.bank_offers.length > 0
            ? store.bank_offers.join(' / ')
            : 'Standard checkout'}
        </p>
      </div>

      <div className="store-link-icon">
        <ExternalLink className="size-4" />
      </div>
    </a>
  );
}
