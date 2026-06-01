import { Lock, RefreshCw, ShieldCheck, ShoppingBag, Star, Trophy, Sparkles } from 'lucide-react';

interface ProductSpec {
  processor?: string;
  gpu?: string;
  ram?: string;
  storage?: string;
  display?: string;
  battery?: string;
  weight?: string;
  os?: string;
}

interface Product {
  id: string;
  name: string;
  brand?: string;
  image?: string;
  image_url?: string;
  price: string;
  price_numeric?: number;
  rating?: number;
  reviews?: number;
  specs?: ProductSpec;
  pros?: string[];
  cons?: string[];
  reason?: string;
  _is_game?: boolean;
  _discovery?: boolean;
}

interface SpecComparison {
  [key: string]: {
    winner: string;
    margin: string;
    note: string;
  };
}

interface ProductCardProps {
  product: Product;
  isLocked?: boolean;
  isWinner?: boolean;
  comparison?: SpecComparison;
  onBuy: () => void;
  onSwap: () => void;
}

const SPEC_LABELS: Record<string, string> = {
  processor: 'CPU',
  gpu: 'GPU',
  ram: 'RAM',
  storage: 'Storage',
  display: 'Display',
  battery: 'Power',
};

const GAME_SPEC_LABELS: Record<string, string> = {
  processor: 'Genre',
  gpu: 'Mode',
  ram: 'Playtime',
  storage: 'Platforms',
  display: 'Metacritic',
  battery: 'Price',
};

export function ProductCard({
  product,
  isLocked,
  isWinner,
  comparison,
  onBuy,
  onSwap,
}: ProductCardProps) {
  const specKeys = ['processor', 'gpu', 'ram', 'storage', 'display', 'battery'];
  const imageSrc = product.image || product.image_url;
  const labels = product._is_game ? GAME_SPEC_LABELS : SPEC_LABELS;

  const getSpecClass = (key: string): string => {
    if (!comparison?.[key]) return 'text-slate-200';
    const spec = comparison[key];
    if (spec.winner === product.id) return 'text-emerald-200';
    if (spec.winner !== 'tie' && spec.winner !== product.id) return 'text-slate-500';
    return 'text-slate-200';
  };

  return (
    <article className={`product-card ${isWinner ? 'is-winner' : ''} ${isLocked ? 'is-locked' : ''}`}>
      <div className="absolute left-3 top-3 z-10 flex gap-2">
        {isWinner && (
          <span className="status-badge winner">
            <Trophy className="size-3.5" />
            Pick
          </span>
        )}
        {isLocked && (
          <span className="status-badge locked">
            <Lock className="size-3.5" />
            Locked
          </span>
        )}
        {product._discovery && (
          <span className="status-badge bg-purple-600/80 border border-purple-400/30 text-purple-100 flex items-center gap-1">
            <Sparkles className="size-3.5 text-purple-200" />
            Discovery
          </span>
        )}
      </div>

      <div className="product-media">
        {imageSrc ? (
          <img
            src={imageSrc}
            alt={product.name}
            className="h-full w-full object-contain"
            onError={(event) => {
              event.currentTarget.style.display = 'none';
            }}
          />
        ) : (
          <div className="generated-product-art">
            <ShieldCheck className="size-12 text-cyan-100" />
            <span>{product.brand || 'FlowGent'}</span>
          </div>
        )}
      </div>

      <div className="space-y-3">
        <div>
          {product.brand && (
            <div className="mb-1 text-xs font-semibold uppercase tracking-[0.16em] text-cyan-100/80">
              {product.brand}
            </div>
          )}
          <h3 className="line-clamp-2 text-xl font-semibold leading-tight text-white">{product.name}</h3>
        </div>

        <div className="flex flex-wrap items-end justify-between gap-3 border-y border-white/10 py-3">
          <div>
            <div className="text-xs uppercase tracking-[0.16em] text-slate-500">Price</div>
            <div className="text-3xl font-semibold leading-none text-amber-100">
              {product.price_numeric ? `₹${product.price_numeric.toLocaleString('en-IN')}` : product.price || 'Price unavailable'}
            </div>
          </div>

          {product.rating && (
            <div className="rating-chip">
              <Star className="size-4 fill-amber-200 text-amber-200" />
              <span>{product.rating}</span>
              <span className="text-slate-400">({product.reviews || 0})</span>
            </div>
          )}
        </div>

        {product.reason && (
          <p className="rounded-lg border border-cyan-200/15 bg-cyan-100/10 px-3 py-2 text-sm leading-6 text-cyan-50">
            {product.reason}
          </p>
        )}

        <div className="spec-grid">
          {specKeys.map((key) => {
            const value = product.specs?.[key as keyof ProductSpec];
            if (!value) return null;

            return (
              <div key={key} className="spec-row">
                <span>{labels[key]}</span>
                <strong className={getSpecClass(key)}>{value}</strong>
              </div>
            );
          })}
        </div>

        <div className="grid grid-cols-2 gap-2 pt-1">
          <button onClick={onBuy} className="primary-action">
            <ShoppingBag className="size-4" />
            <span>Buy</span>
          </button>
          <button onClick={onSwap} className="secondary-action justify-center">
            <RefreshCw className="size-4" />
            <span>Swap</span>
          </button>
        </div>
      </div>
    </article>
  );
}
