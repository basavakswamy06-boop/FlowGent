import { useState, useRef, useEffect, useCallback } from 'react';
import {
  ArrowLeft,
  Bot,
  Gamepad2,
  Headphones,
  Laptop,
  Mic,
  MicOff,
  Send,
  Smartphone,
  Sparkles,
  Tv,
  Wifi,
  Volume2,
} from 'lucide-react';
import { MicOrb } from './components/MicOrb';
import { ProductCard } from './components/ProductCard';
import { StoreCard } from './components/StoreCard';
import { AgentStatus } from './components/AgentStatus';
import logoImage from '../imports/image.png';

type MicState = 'idle' | 'listening' | 'thinking';
type Stage = 'wake' | 'clarification' | 'comparison' | 'purchase' | 'thinking';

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
  specs?: any;
  pros?: string[];
  cons?: string[];
}

interface Store {
  store: string;
  domain?: string;
  price: string;
  price_numeric?: number;
  link: string;
  bank_offers?: string[];
  is_cheapest: boolean;
}

const QUICK_ACTIONS = [
  { label: 'Smartphones', msg: 'I want a smartphone', icon: Smartphone },
  { label: 'Gaming laptops', msg: 'I want a gaming laptop', icon: Laptop },
  { label: 'Smart TVs', msg: 'I want a smart TV', icon: Tv },
  { label: 'Headphones', msg: 'I need headphones', icon: Headphones },
  { label: 'Earbuds', msg: 'I need earbuds', icon: Volume2 },
  { label: 'Video games', msg: 'I want video games', icon: Gamepad2 },
];

function speak(text: string) {
  if (!('speechSynthesis' in window)) return;
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = 'en-IN';
  utterance.rate = 1.0;
  utterance.pitch = 1.0;

  const voices = window.speechSynthesis.getVoices();
  const preferred = voices.find(v =>
    v.lang.startsWith('en') && (v.name.includes('Google') || v.name.includes('Natural') || v.name.includes('Premium'))
  ) || voices.find(v => v.lang.startsWith('en'));
  if (preferred) utterance.voice = preferred;

  window.speechSynthesis.speak(utterance);
}

export default function App() {
  const [stage, setStage] = useState<Stage>('wake');
  const [micState, setMicState] = useState<MicState>('idle');
  const [transcript, setTranscript] = useState('Ready');
  const [textInput, setTextInput] = useState('');
  const [voiceResponse, setVoiceResponse] = useState('');
  const [options, setOptions] = useState<string[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [comparison, setComparison] = useState<any>(null);
  const [stores, setStores] = useState<Store[]>([]);
  const [selectedProduct, setSelectedProduct] = useState<Product | null>(null);
  const [lockedProductId, setLockedProductId] = useState<string | null>(null);
  const [activeAgents, setActiveAgents] = useState([false, false, false, false]);
  const [thinkingLabel, setThinkingLabel] = useState('Searching live options');
  const [wsReady, setWsReady] = useState(false);

  const recognitionRef = useRef<any>(null);
  const wsRef = useRef<WebSocket | null>(null);

  const connectWS = useCallback(() => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) return;

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const host = window.location.port === '5173' ? 'localhost:8080' : window.location.host;
    const ws = new WebSocket(`${protocol}//${host}/ws`);
    wsRef.current = ws;

    ws.onopen = () => {
      setWsReady(true);
      const token = localStorage.getItem('flowgent_token');
      if (token) ws.send(JSON.stringify({ action: 'auth', token }));
    };

    ws.onclose = () => {
      setWsReady(false);
      setTimeout(connectWS, 2000);
    };

    ws.onerror = (error) => {
      console.error('[WS] Error', error);
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);

        if (data.stage === 'thinking') {
          setStage('thinking');
          setMicState('thinking');
          return;
        }

        setMicState('idle');

        if (data.stage === 'clarification') {
          setStage('clarification');
          setVoiceResponse(data.voice_response || '');
          setOptions(data.options || []);
          setActiveAgents([true, false, false, false]);
          if (data.voice_response) speak(data.voice_response);
          return;
        }

        if (data.stage === 'comparison') {
          setStage('comparison');
          setVoiceResponse(data.voice_response || '');
          setProducts(data.products || []);
          setComparison(data.comparison || null);
          setLockedProductId(data.locked_product_id || null);
          setActiveAgents([true, true, true, false]);
          if (data.comparison?.voice_summary) speak(data.comparison.voice_summary);
          else if (data.voice_response) speak(data.voice_response);
          return;
        }

        if (data.stage === 'purchase') {
          setStage('purchase');
          setVoiceResponse(data.voice_response || '');
          setSelectedProduct(data.product || null);
          setStores(data.purchase_data?.stores || []);
          setActiveAgents([true, true, true, true]);
          if (data.voice_response) speak(data.voice_response);
          return;
        }

        if (data.stage === 'error') {
          const message = data.voice_response || 'Something went wrong. Please try again.';
          setStage('wake');
          setVoiceResponse(message);
          setActiveAgents([false, false, false, false]);
          speak(message);
        }
      } catch (error) {
        console.error('[WS] Parse error:', error);
      }
    };
  }, []);

  useEffect(() => {
    if ('speechSynthesis' in window) {
      window.speechSynthesis.getVoices();
      window.speechSynthesis.addEventListener('voiceschanged', () => {
        window.speechSynthesis.getVoices();
      });
    }
    connectWS();
    return () => wsRef.current?.close();
  }, [connectWS]);

  const sendWS = (payload: object) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(payload));
      return;
    }
    setVoiceResponse('Connection lost. Reconnecting...');
    connectWS();
  };

  const sendMessage = (text: string) => {
    if (!text.trim()) return;
    window.speechSynthesis.cancel();
    setMicState('thinking');
    setStage('thinking');
    setThinkingLabel('Finding ranked matches');
    sendWS({ action: 'message', text });
  };

  (window as any).sendAgentMessage = sendMessage;
  (window as any).authenticateAgentSocket = (token: string) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ action: 'auth', token }));
    }
  };

  const sendText = () => {
    if (!textInput.trim()) return;
    sendMessage(textInput);
    setTextInput('');
  };

  const swapProduct = (keepId: string) => {
    setLockedProductId(keepId);
    setThinkingLabel('Finding a sharper challenger');
    setStage('thinking');
    sendWS({ action: 'swap', keep_product_id: keepId });
  };

  const buyProduct = (productId: string) => {
    const product = products.find(p => p.id === productId);
    if (!product) return;
    setSelectedProduct(product);
    setThinkingLabel('Checking store prices');
    setStage('thinking');
    sendWS({ action: 'buy', product_id: productId });
  };

  const resetToWake = () => {
    window.speechSynthesis.cancel();
    setStage('wake');
    setVoiceResponse('');
    setProducts([]);
    setComparison(null);
    setLockedProductId(null);
    setActiveAgents([false, false, false, false]);
  };

  const toggleMic = () => {
    if (!('webkitSpeechRecognition' in window || 'SpeechRecognition' in window)) {
      setVoiceResponse('Voice is not supported in this browser. Chrome works best.');
      return;
    }

    if (micState === 'listening') {
      recognitionRef.current?.stop();
      return;
    }

    const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    const recognition = new SpeechRecognition();
    recognition.continuous = false;
    recognition.interimResults = true;
    recognition.lang = 'en-IN';

    recognition.onstart = () => {
      setMicState('listening');
      setTranscript('Listening');
    };

    recognition.onresult = (event: any) => {
      const text = Array.from(event.results).map((result: any) => result[0].transcript).join('');
      setTranscript(text);
      if (event.results[event.results.length - 1].isFinal) sendMessage(text);
    };

    recognition.onend = () => setMicState('idle');
    recognition.start();
    recognitionRef.current = recognition;
  };

  return (
    <div className="app-shell min-h-screen text-slate-50">
      <header className="sticky top-0 z-30 border-b border-white/10 bg-[#071016]/70 px-4 py-3 backdrop-blur-2xl sm:px-6 lg:px-8">
        <div className="mx-auto flex max-w-7xl items-center gap-4">
          <button onClick={resetToWake} className="flex items-center gap-3 rounded-lg focus-visible:outline focus-visible:outline-2 focus-visible:outline-cyan-300">
            <img src={logoImage} alt="FlowGent" className="h-9 w-auto drop-shadow-[0_0_18px_rgba(45,212,191,0.32)]" />
            <span className="text-lg font-semibold tracking-wide">
              <span className="text-cyan-200">Flow</span>
              <span className="text-amber-200">Gent</span>
            </span>
          </button>

          <div className="ml-auto flex items-center gap-3">
            <div className={`connection-chip ${wsReady ? 'is-online' : 'is-pending'}`}>
              <Wifi className="size-3.5" />
              <span>{wsReady ? 'Live' : 'Syncing'}</span>
            </div>
            <AgentStatus activeAgents={activeAgents} />
          </div>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-7xl flex-1 flex-col px-4 py-6 sm:px-6 lg:px-8">
        {stage === 'wake' && (
          <section className="grid min-h-[calc(100vh-108px)] items-center gap-6 lg:grid-cols-[0.95fr_1.05fr]">
            <div className="space-y-6">
              <div className="inline-flex items-center gap-2 rounded-lg border border-cyan-200/20 bg-cyan-100/10 px-3 py-2 text-xs font-semibold uppercase tracking-[0.18em] text-cyan-100">
                <Sparkles className="size-3.5" />
                AI shopping cockpit
              </div>
              <div className="space-y-4">
                <h1 className="max-w-3xl text-balance text-5xl font-semibold leading-[0.95] tracking-normal text-white sm:text-6xl lg:text-7xl">
                  Compare smarter. Buy with confidence.
                </h1>
                <p className="max-w-xl text-base leading-7 text-slate-300 sm:text-lg">
                  FlowGent compares gaming laptops, smart TVs, headphones, earbuds, and video games with focused follow-up questions.
                </p>
              </div>

              <div className="grid max-w-xl grid-cols-2 gap-3 sm:grid-cols-3 lg:max-w-3xl">
                {QUICK_ACTIONS.map(({ label, msg, icon: Icon }) => (
                  <button
                    key={label}
                    onClick={() => sendMessage(msg)}
                    className="quick-tile"
                    title={label}
                  >
                    <Icon className="size-5" />
                    <span>{label}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="glass-panel p-4 sm:p-6">
              <div className="command-grid">
                <div className="command-orb">
                  <MicOrb state={micState} onClick={toggleMic} />
                </div>

                <div className="space-y-4">
                  <div className="agent-readout">
                    <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.16em] text-slate-400">
                      <Bot className="size-4 text-cyan-200" />
                      Signal
                    </div>
                    <p className="mt-3 min-h-12 text-lg font-medium leading-7 text-white">{transcript}</p>
                  </div>

                  <div className="flex gap-2">
                    <input
                      type="text"
                      value={textInput}
                      onChange={event => setTextInput(event.target.value)}
                      onKeyDown={event => event.key === 'Enter' && sendText()}
                      placeholder="Ask for a product, game, or deal..."
                      className="glass-input"
                    />
                    <button onClick={sendText} className="icon-action" title="Send">
                      <Send className="size-5" />
                    </button>
                  </div>
                </div>
              </div>

              {voiceResponse && (
                <div className="mt-4 rounded-lg border border-amber-200/20 bg-amber-200/10 px-4 py-3 text-sm text-amber-100">
                  {voiceResponse}
                </div>
              )}
            </div>
          </section>
        )}

        {stage === 'clarification' && (
          <section className="mx-auto flex min-h-[calc(100vh-108px)] w-full max-w-2xl flex-col justify-center gap-5">
            <div className="glass-panel p-5 sm:p-6">
              <div className="mb-5 flex items-center gap-3">
                <div className="flex size-11 items-center justify-center rounded-lg border border-cyan-200/20 bg-cyan-100/10 text-cyan-100">
                  <Bot className="size-5" />
                </div>
                <div>
                  <div className="text-xs font-semibold uppercase tracking-[0.16em] text-slate-400">Clarify</div>
                  <div className="text-sm text-slate-300">One detail will sharpen the ranking.</div>
                </div>
              </div>

              <p className="text-xl font-medium leading-8 text-white">{voiceResponse}</p>

              {options.length > 0 && (
                <div className="mt-5 grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {options.map(option => (
                    <button key={option} onClick={() => sendMessage(option)} className="choice-button">
                      {option}
                    </button>
                  ))}
                </div>
              )}

              <div className="mt-5 flex gap-2">
                <input
                  type="text"
                  value={textInput}
                  onChange={event => setTextInput(event.target.value)}
                  onKeyDown={event => event.key === 'Enter' && sendText()}
                  placeholder="Answer here..."
                  autoFocus
                  className="glass-input"
                />
                <button onClick={sendText} className="icon-action" title="Send">
                  <Send className="size-5" />
                </button>
              </div>

              <button onClick={toggleMic} className={`mt-4 secondary-action ${micState === 'listening' ? 'is-hot' : ''}`}>
                {micState === 'listening' ? <MicOff className="size-4" /> : <Mic className="size-4" />}
                <span>{micState === 'listening' ? 'Stop' : 'Voice'}</span>
              </button>
            </div>
          </section>
        )}

        {stage === 'thinking' && (
          <section className="mx-auto flex min-h-[calc(100vh-108px)] w-full max-w-5xl flex-col justify-center gap-5">
            <div className="grid gap-4 md:grid-cols-[1fr_auto_1fr]">
              <div className="skeleton-card" />
              <div className="hidden items-center justify-center px-3 text-sm font-semibold tracking-[0.3em] text-slate-500 md:flex">
                VS
              </div>
              <div className="skeleton-card" />
            </div>
            <div className="glass-strip">
              <div className="scanner-line" />
              <span>{thinkingLabel}</span>
            </div>
          </section>
        )}

        {stage === 'comparison' && products.length === 2 && (
          <section className="w-full py-3">
            <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <button onClick={resetToWake} className="secondary-action w-fit">
                <ArrowLeft className="size-4" />
                <span>New search</span>
              </button>
              <div className="rounded-lg border border-white/10 bg-white/[0.06] px-4 py-2 text-sm font-medium text-slate-200 backdrop-blur-xl">
                {comparison?.recommendation || 'Comparison ready'}
              </div>
            </div>

            {voiceResponse && (
              <div className="mb-5 rounded-lg border border-cyan-200/15 bg-cyan-100/10 px-4 py-3 text-sm leading-6 text-cyan-50 shadow-[0_18px_50px_rgba(8,145,178,0.12)]">
                {voiceResponse}
              </div>
            )}

            <div className="grid gap-4 lg:grid-cols-[1fr_72px_1fr]">
              <ProductCard
                product={products[0]}
                isLocked={lockedProductId === products[0].id}
                isWinner={comparison?.overall_winner === products[0].id}
                comparison={comparison?.spec_comparison}
                onBuy={() => buyProduct(products[0].id)}
                onSwap={() => swapProduct(products[0].id)}
              />
              <div className="hidden items-center justify-center lg:flex">
                <div className="vs-rail">VS</div>
              </div>
              <ProductCard
                product={products[1]}
                isLocked={lockedProductId === products[1].id}
                isWinner={comparison?.overall_winner === products[1].id}
                comparison={comparison?.spec_comparison}
                onBuy={() => buyProduct(products[1].id)}
                onSwap={() => swapProduct(products[1].id)}
              />
            </div>
          </section>
        )}

        {stage === 'purchase' && selectedProduct && (
          <section className="mx-auto w-full max-w-3xl py-3">
            <button onClick={() => setStage('comparison')} className="secondary-action mb-5">
              <ArrowLeft className="size-4" />
              <span>Comparison</span>
            </button>

            <div className="glass-panel p-5 sm:p-6">
              <div className="mb-5">
                <div className="text-xs font-semibold uppercase tracking-[0.16em] text-slate-400">Best places to buy</div>
                <h2 className="mt-2 text-3xl font-semibold leading-tight text-white">{selectedProduct.name}</h2>
              </div>

              {voiceResponse && (
                <div className="mb-5 rounded-lg border border-cyan-200/15 bg-cyan-100/10 px-4 py-3 text-sm leading-6 text-cyan-50">
                  {voiceResponse}
                </div>
              )}

              <div className="space-y-3">
                {stores.length > 0
                  ? stores.map((store, index) => <StoreCard key={`${store.store}-${index}`} store={store} />)
                  : <p className="py-8 text-center text-sm text-slate-400">No store data available.</p>
                }
              </div>
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
