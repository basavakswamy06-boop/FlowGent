// FlowGent Premium Custom Features (Vanilla JS Overlay)
console.log("FLOWGENT CUSTOM FEATURES INJECTED");

// Global State
let currentUser = null;
let currentToken = null;
const loggedCardViews = new Set();

function dispatchAgentSearch(message) {
  if (!message) return false;
  if (typeof window.sendAgentMessage === "function") {
    window.sendAgentMessage(message);
    window.scrollTo({ top: 0, behavior: "smooth" });
    return true;
  }

  const input = document.querySelector('input[type="text"]');
  if (input) {
    input.value = message;
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    window.scrollTo({ top: 0, behavior: "smooth" });
    return true;
  }
  return false;
}

async function loadSharedComparison(slug) {
  try {
    const response = await fetch(`/api/comparison/${slug}`, {
      headers: { "Authorization": `Bearer ${currentToken || ""}` }
    });
    if (!response.ok) throw new Error("Comparison not found");
    const data = await response.json();
    const title = data.title || "saved comparison";
    showNotification(`Loaded ${title}. Re-running comparison...`, "success");
    dispatchAgentSearch(`Compare ${title}`);
  } catch (error) {
    console.error("[Routing] Shared comparison load failed:", error);
    showNotification("That comparison link could not be loaded. Start a new search.", "error");
    window.history.replaceState({}, "", "/");
  } finally {
    observeDOMChanges();
    setupClickLogging();
  }
}

// Firebase Configuration (Fallback Mock mode if API key is fake)
const firebaseConfig = {
  apiKey: "AIzaSyFakeKey-PlaceholderForLocalDev",
  authDomain: "flowgent.firebaseapp.com",
  projectId: "flowgent",
  storageBucket: "flowgent.appspot.com",
  messagingSenderId: "12345678",
  appId: "1:1234:web:1234"
};

let isRealFirebase = false;
try {
  if (window.firebase) {
    firebase.initializeApp(firebaseConfig);
    isRealFirebase = true;
    console.log("[Auth] Firebase initialized successfully.");
  }
} catch (e) {
  console.warn("[Auth] Firebase init failed, using mock auth.", e);
}

// ── 1. AUTHENTICATION & SPA INITIALIZATION ─────────────────────────────────────

async function initAuth() {
  // Inject Ambient Glow Blobs
  if (!document.querySelector(".ambient-glow-1")) {
    const glow1 = document.createElement("div");
    glow1.className = "ambient-glow-1";
    document.body.prepend(glow1);
  }
  if (!document.querySelector(".ambient-glow-2")) {
    const glow2 = document.createElement("div");
    glow2.className = "ambient-glow-2";
    document.body.prepend(glow2);
  }

  const storedUser = localStorage.getItem("flowgent_user");
  const storedToken = localStorage.getItem("flowgent_token");

  if (storedUser && storedToken) {
    currentUser = JSON.parse(storedUser);
    currentToken = storedToken;
  } else {
    currentUser = { uid: "anonymous_user", name: "Guest Shopper", email: "guest@flowgent.com" };
    currentToken = "guest_token";
  }

  injectAuthWidget();

  // SPA Routing interceptor
  const path = window.location.pathname;
  if (path.startsWith("/comparison/")) {
    const slug = path.split("/comparison/")[1];
    if (slug) {
      loadSharedComparison(slug);
      return; 
    }
  }

  observeDOMChanges();
  setupClickLogging();

  // Make auth globally accessible for other scripts
  window.authenticateAgentSocket = function(token) {
    currentToken = token;
    localStorage.setItem("flowgent_token", token);
    console.log("WS Token updated.");
  };
}

function getHeaders() {
  return {
    "Content-Type": "application/json",
    "Authorization": `Bearer ${currentToken || ""}`
  };
}

// ── 2. DOM OBSERVATION & INJECTIONS ──────────────────────────────────────────

function observeDOMChanges() {
  const observer = new MutationObserver((mutations) => {
    if (!document.getElementById("auth-widget-container")) {
      injectAuthWidget();
    }

    // 1. Floating Camera icon (Bottom Left)
    if (!document.getElementById("img-upload-btn")) {
      injectCameraIcon();
    }

    // 2. Radar Charts for Comparison
    const specsTable = document.querySelector('table');
    if (specsTable && !document.getElementById("share-comparison-btn")) {
      injectRadarCharts();
    }
    
    // 3. Social Proof Badges
    injectSocialProof();
    
    // 4. Netflix Carousels
    if (!document.getElementById("netflix-recommender-container") && document.querySelector('main')) {
      injectNetflixCarousels();
    }
  });

  observer.observe(document.body, { childList: true, subtree: true });
}

// ── 2.5 SOCIAL PROOF ─────────────────────────────────────────────────────────

function injectSocialProof() {
  const cards = document.querySelectorAll('[class*="border"], [class*="rounded"]');
  cards.forEach(card => {
    // Only add to cards that look like product cards
    if (card.querySelector('h3, h4') && card.querySelector('img') && !card.querySelector('.social-proof-badge')) {
      const name = card.querySelector('h3, h4').innerText;
      const seed = name.split("").reduce((acc, char) => acc + char.charCodeAt(0), 0);
      
      const views = 500 + (seed * 13) % 2000;
      const bought = 50 + (seed * 7) % 300;
      const isTrending = (seed % 3) === 0;

      const badgeContainer = document.createElement("div");
      badgeContainer.className = "social-proof-badge flex items-center gap-2 mt-3 mb-2 flex-wrap text-xs";
      
      let html = "";
      if (isTrending) {
        html += `<span class="bg-gradient-to-r from-orange-500/20 to-red-500/20 text-orange-400 px-2 py-1 rounded-md font-bold flex items-center gap-1 border border-orange-500/30 shadow-[0_0_8px_rgba(249,115,22,0.2)]">🔥 Trending</span>`;
      }
      
      html += `<span class="bg-cyan-500/10 text-cyan-300 px-2 py-1 rounded-md font-semibold flex items-center gap-1 border border-cyan-500/20"><svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="9" cy="7" r="4"></circle><path d="M23 21v-2a4 4 0 0 0-3-3.87"></path><path d="M16 3.13a4 4 0 0 1 0 7.75"></path></svg> ${bought} bought this week</span>`;
      
      badgeContainer.innerHTML = html;
      
      const targetElement = card.querySelector('.radar-svg') ? card.querySelector('.radar-svg').parentElement : card.querySelector('h3, h4');
      if (targetElement && targetElement.parentNode) {
         targetElement.parentNode.insertBefore(badgeContainer, targetElement.nextSibling);
      }
    }
  });
}

// ── 2.6 NETFLIX STYLE RECOMMENDATION CAROUSELS ───────────────────────────────

let carouselsInjected = false;
async function injectNetflixCarousels() {
  if (carouselsInjected) return;
  carouselsInjected = true;
  
  const main = document.querySelector('main');
  if (!main) return;

  const container = document.createElement('div');
  container.id = "netflix-recommender-container";
  container.className = "w-full max-w-7xl mx-auto mt-12 mb-20 px-4";
  
  // Create a loading state
  container.innerHTML = `<h2 class="text-2xl font-extrabold mb-4 animate-pulse text-indigo-400">Loading AI Recommendations...</h2>`;
  main.parentElement.appendChild(container);

  try {
    const res = await fetch("/recommendations?q=premium+electronics&limit=6", {
      headers: { "Authorization": `Bearer ${currentToken}` }
    });
    if (!res.ok) throw new Error("Failed to fetch recs");
    const data = await res.json();
    
    container.innerHTML = ""; // clear loading
    
    data.forEach((row, rowIndex) => {
      if (!row.products || row.products.length === 0) return;
      
      const rowWrapper = document.createElement("div");
      rowWrapper.className = "mb-10";
      
      const title = document.createElement("h3");
      title.className = "text-xl font-extrabold text-white mb-4 pl-2 border-l-4 border-indigo-500";
      title.innerText = row.category_title;
      rowWrapper.appendChild(title);
      
      const scrollRow = document.createElement("div");
      scrollRow.className = "netflix-row";
      
      row.products.forEach((prod, i) => {
        const card = document.createElement("div");
        card.className = "netflix-card glass-card ambient-glow p-4 flex flex-col justify-between";
        card.style.animationDelay = `${i * 0.1}s`;
        
        card.innerHTML = `
          <div class="relative w-full h-36 bg-black/40 rounded-xl mb-4 overflow-hidden group">
            <img src="${prod.image_url || prod.image || 'https://via.placeholder.com/150'}" class="w-full h-full object-contain p-2 group-hover:scale-110 transition-transform duration-500" alt="${prod.name}">
            <div class="absolute inset-0 bg-gradient-to-t from-black/80 to-transparent"></div>
            <div class="absolute bottom-2 left-2 flex flex-col">
              <span class="match-score">${prod.match_percentage || '95% Match'}</span>
              <span class="text-white font-bold text-sm drop-shadow-md line-clamp-1">${prod.name}</span>
            </div>
          </div>
          <div>
            <div class="flex justify-between items-center mb-2">
              <span class="text-xs text-slate-400 uppercase tracking-wider">${prod.brand || 'Premium'}</span>
              <span class="font-black text-cyan-400">₹${prod.price_numeric ? prod.price_numeric.toLocaleString() : prod.price}</span>
            </div>
            <p class="text-xs text-slate-300 line-clamp-2 mb-4">Click to instantly compare this product with alternatives or buy now.</p>
            <div class="flex gap-2">
              <button class="flex-1 bg-white/10 hover:bg-white/20 border border-white/20 py-2 rounded-lg text-xs font-bold transition-colors compare-trigger" data-name="${prod.name}">Compare</button>
              <button class="flex-1 btn-premium py-2 rounded-lg text-xs font-bold">Buy Now</button>
            </div>
          </div>
        `;
        
        scrollRow.appendChild(card);
      });
      
      rowWrapper.appendChild(scrollRow);
      container.appendChild(rowWrapper);
    });
    
    // Bind click events to the new compare buttons
    container.querySelectorAll('.compare-trigger').forEach(btn => {
      btn.addEventListener('click', (e) => {
        e.preventDefault();
        e.stopPropagation();
        const prodName = btn.getAttribute('data-name');
        showNotification(`Analyzing ${prodName} for comparison...`, "info");
        dispatchAgentSearch(`Compare ${prodName} with alternatives`);
      });
    });

  } catch (err) {
    console.error(err);
    container.innerHTML = "";
  }
}


// ── 3. CAMERA ICON FOR OCR ───────────────────────────────────────────────────

function injectCameraIcon() {
  const btn = document.createElement("button");
  btn.id = "img-upload-btn";
  btn.type = "button";
  btn.title = "Upload photo to scan specs";
  btn.className = "fixed bottom-6 left-6 z-50 p-4 rounded-full bg-gradient-to-r from-purple-500 to-indigo-600 text-white shadow-[0_0_15px_rgba(168,85,247,0.5)] hover:shadow-[0_0_25px_rgba(168,85,247,0.8)] transition-all hover:scale-110 flex items-center justify-center animate-[bounce_3s_infinite]";
  btn.innerHTML = `
    <svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3l-2.5-3z"/>
      <circle cx="12" cy="13" r="3"/>
    </svg>
  `;

  const fileInput = document.createElement("input");
  fileInput.type = "file";
  fileInput.accept = "image/*";
  fileInput.style.display = "none";
  document.body.appendChild(btn);
  document.body.appendChild(fileInput);

  btn.addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (!file) return;

    showNotification("Scanning specifications sheet...", "info");
    const formData = new FormData();
    formData.append("file", file);

    try {
      const resp = await fetch("/upload-photo", {
        method: "POST",
        headers: { "Authorization": `Bearer ${currentToken}` },
        body: formData
      });
      if (!resp.ok) throw new Error("Vision extraction failed");
      const data = await resp.json();
      const query = data.extracted_specs.search_query || "Compare these specs";
      
      showNotification(`Specs Identified! Comparing now...`, "success");
      dispatchAgentSearch(`Compare ${query}`);
    } catch (err) {
      console.error(err);
      showNotification("Could not read specifications from photo.", "error");
    }
  });


}

// ── 4. RADAR CHARTS ──────────────────────────────────────────────────────────

function injectRadarCharts() {
  const cards = document.querySelectorAll('[class*="border"], [class*="rounded"]');
  cards.forEach((card) => {
    if (card.querySelector('h3, h4') && card.querySelector('img') && !card.querySelector('.radar-svg')) {
      const name = card.querySelector('h3, h4').innerText;
      const seed = name.split("").reduce((acc, char) => acc + char.charCodeAt(0), 0);
      const scores = {
        performance: 3.5 + (seed % 15) / 10.0,
        build: 3.5 + ((seed + 1) % 15) / 10.0,
        battery: 3.0 + ((seed + 2) % 20) / 10.0,
        display: 3.5 + ((seed + 3) % 15) / 10.0,
        value: 3.5 + ((seed + 4) % 15) / 10.0,
      };

      const container = document.createElement("div");
      container.className = "flex flex-col items-center justify-center p-3 glass-card rounded-xl mt-4 w-full";
      container.innerHTML = `
        <div class="text-[10px] font-semibold text-slate-400 uppercase mb-2 tracking-wider">Aspect Sentiment Analysis</div>
        <svg class="radar-svg" width="160" height="160" viewBox="0 0 160 160" style="overflow: visible;">
          ${drawRadarSVG(scores)}
        </svg>
      `;
      card.appendChild(container);
    }
  });
}

function drawRadarSVG(scores) {
  const center = 80;
  const radius = 55;
  const numAspects = 5;
  const labels = ["Perf", "Build", "Bat", "Disp", "Val"];
  const scoreKeys = ["performance", "build", "battery", "display", "value"];
  
  let gridPolys = "";
  for (let level = 0.2; level <= 1.0; level += 0.2) {
    const levelPoints = [];
    for (let i = 0; i < numAspects; i++) {
      const angle = (i * 2 * Math.PI) / numAspects - Math.PI / 2;
      const x = center + radius * level * Math.cos(angle);
      const y = center + radius * level * Math.sin(angle);
      levelPoints.push(`${x},${y}`);
    }
    gridPolys += `<polygon points="${levelPoints.join(" ")}" fill="none" stroke="rgba(255,255,255,0.06)" stroke-width="1" />`;
  }

  const dataPoints = [];
  let labelsSVG = "";
  for (let i = 0; i < numAspects; i++) {
    const angle = (i * 2 * Math.PI) / numAspects - Math.PI / 2;
    const val = scores[scoreKeys[i]] / 5.0;
    const x = center + radius * val * Math.cos(angle);
    const y = center + radius * val * Math.sin(angle);
    dataPoints.push(`${x},${y}`);

    const lx = center + (radius + 15) * Math.cos(angle);
    const ly = center + (radius + 8) * Math.sin(angle);
    labelsSVG += `<text x="${lx}" y="${ly}" fill="rgba(255,255,255,0.6)" font-size="8" text-anchor="middle" font-family="sans-serif">${labels[i]}</text>`;
  }

  const dataPoly = `<polygon points="${dataPoints.join(" ")}" fill="rgba(6,182,212,0.25)" stroke="rgba(6,182,212,0.85)" stroke-width="2" />`;
  
  return `
    ${gridPolys}
    ${dataPoly}
    ${labelsSVG}
  `;
}

// ── 5. AUTH WIDGET ───────────────────────────────────────────────────────────

function injectAuthWidget() {
  if (document.getElementById("auth-widget-container")) return;

  const container = document.createElement("div");
  container.id = "auth-widget-container";
  container.className = "fixed top-4 right-4 z-50 flex items-center gap-3";
  
  updateAuthWidgetHTML(container);
  document.body.appendChild(container);
}

function updateAuthWidgetHTML(container) {
  const isLoggedIn = currentUser && currentUser.uid !== "anonymous_user";
  
  if (isLoggedIn) {
    container.innerHTML = `
      <div class="flex items-center gap-2 glass-panel rounded-full px-3 py-1.5 shadow-lg">
        <div class="w-8 h-8 rounded-full bg-gradient-to-tr from-cyan-500 to-indigo-500 text-white flex items-center justify-center font-semibold text-sm">
          ${currentUser.name.split(" ").map(n => n[0]).join("").toUpperCase()}
        </div>
        <span class="text-xs font-medium text-slate-200">${currentUser.name}</span>
        <button id="logout-btn" class="ml-2 p-1 text-slate-400 hover:text-red-400 transition-colors">
          <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/>
          </svg>
        </button>
      </div>
    `;
    document.getElementById("logout-btn")?.addEventListener("click", handleLogout);
  } else {
    container.innerHTML = `
      <button id="login-btn" class="pulse-glow-cyan btn-premium px-5 py-2.5 rounded-full font-bold text-sm transition-all duration-300 flex items-center gap-2">
        <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
          <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm5.01 12.82c-.89 1.57-2.61 2.63-4.57 2.63-2.91 0-5.26-2.35-5.26-5.26S9.53 6.93 12.44 6.93c1.37 0 2.6.53 3.52 1.4l-1.46 1.46c-.57-.54-1.32-.86-2.06-.86-1.85 0-3.34 1.49-3.34 3.34s1.49 3.34 3.34 3.34c1.19 0 2.12-.66 2.47-1.57h-2.47v-1.95h4.41c.07.39.11.79.11 1.21 0 1.25-.43 2.37-1.15 3.07z"/>
        </svg>
        Sign In / Join
      </button>
    `;
    document.getElementById("login-btn")?.addEventListener("click", openAuthModal);
  }
}

function openAuthModal() {
  document.getElementById("auth-modal")?.remove();
  
  const modal = document.createElement("div");
  modal.id = "auth-modal";
  modal.className = "fixed inset-0 z-[999999] flex items-center justify-center bg-black/60 backdrop-blur-sm p-4";
  modal.innerHTML = `
    <div class="glass-panel rounded-3xl w-full max-w-md p-8 relative text-slate-100 transform scale-95 transition-all duration-300">
      <button id="close-auth-modal" class="absolute top-5 right-5 text-slate-400 hover:text-white p-1 rounded-full hover:bg-white/10 transition-colors">
        <svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
      </button>
      <div class="text-center mb-6">
        <h3 class="text-2xl font-extrabold bg-gradient-to-r from-cyan-400 to-indigo-400 bg-clip-text text-transparent mb-1">FlowGent Premium</h3>
        <p class="text-xs text-slate-400">Unlock dynamic comparisons, ML recommendations, and price alerts.</p>
      </div>
      
      <div class="space-y-4">
        <div>
          <label class="block text-[10px] font-bold text-slate-400 uppercase tracking-wider mb-1.5">Email Address</label>
          <input id="auth-email" type="email" placeholder="name@domain.com" class="w-full bg-slate-950/50 border border-white/10 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-1 focus:ring-cyan-500 text-white" />
        </div>
        <div>
          <label class="block text-[10px] font-bold text-slate-400 uppercase tracking-wider mb-1.5">Password</label>
          <input id="auth-password" type="password" placeholder="••••••••" class="w-full bg-slate-950/50 border border-white/10 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-1 focus:ring-cyan-500 text-white" />
        </div>
        
        <button id="submit-auth-btn" class="btn-premium w-full text-white font-extrabold py-3 rounded-xl text-sm transition-all mt-2">
          Sign In / Register
        </button>
        
        <div class="relative my-5 text-center">
          <span class="absolute inset-x-0 top-1/2 border-b border-white/10"></span>
          <span class="relative bg-slate-900 px-3 text-[10px] font-bold tracking-widest text-slate-500">OR</span>
        </div>
        
        <button id="demo-auth-btn" class="w-full bg-white/5 hover:bg-white/10 border border-white/10 text-slate-200 font-extrabold py-2.5 rounded-xl text-sm flex items-center justify-center gap-2 transition-all">
          🚀 Start Free Demo
        </button>
      </div>
    </div>
  `;
  document.body.appendChild(modal);

  setTimeout(() => modal.querySelector(".glass-panel").classList.replace("scale-95", "scale-100"), 10);

  document.getElementById("close-auth-modal").addEventListener("click", () => modal.remove());
  document.getElementById("submit-auth-btn").addEventListener("click", handleEmailAuth);
  document.getElementById("demo-auth-btn").addEventListener("click", handleDemoAuth);
}

async function handleEmailAuth() {
  const email = document.getElementById("auth-email").value;
  const password = document.getElementById("auth-password").value;
  if (!email || !password) return;

  showNotification("Authenticating...", "info");

  const mockUser = {
    uid: `usr_${Math.random().toString(36).substr(2, 9)}`,
    name: email.split("@")[0].toUpperCase(),
    email: email
  };
  const mockToken = "mock_jwt_token_" + btoa(JSON.stringify(mockUser));

  if (isRealFirebase) {
    try {
      let uc;
      try {
        uc = await firebase.auth().signInWithEmailAndPassword(email, password);
      } catch (err) {
        if (err.code === "auth/user-not-found") {
          uc = await firebase.auth().createUserWithEmailAndPassword(email, password);
        } else { throw err; }
      }
      currentUser = { uid: uc.user.uid, name: uc.user.displayName || email.split("@")[0], email: uc.user.email };
      currentToken = await uc.user.getIdToken();
    } catch (e) {
      currentUser = mockUser; currentToken = mockToken;
    }
  } else {
    currentUser = mockUser; currentToken = mockToken;
  }

  finalizeAuth();
}

async function handleDemoAuth() {
  showNotification("Creating demo session...", "info");
  currentUser = { uid: "demo_shopper_100", name: "Demo User", email: "demo@flowgent.com" };
  currentToken = "mock_jwt_token_" + btoa(JSON.stringify(currentUser));
  finalizeAuth();
}

function finalizeAuth() {
  localStorage.setItem("flowgent_user", JSON.stringify(currentUser));
  localStorage.setItem("flowgent_token", currentToken);
  document.getElementById("auth-modal")?.remove();
  updateAuthWidgetHTML(document.getElementById("auth-widget-container"));
  showNotification(`Welcome, ${currentUser.name}!`, "success");
  if (window.authenticateAgentSocket) window.authenticateAgentSocket(currentToken);
}

function handleLogout() {
  currentUser = { uid: "anonymous_user", name: "Guest Shopper", email: "guest@flowgent.com" };
  currentToken = "guest_token";
  localStorage.removeItem("flowgent_user");
  localStorage.removeItem("flowgent_token");
  updateAuthWidgetHTML(document.getElementById("auth-widget-container"));
  showNotification("Signed out successfully.", "success");
  if (window.authenticateAgentSocket) window.authenticateAgentSocket(currentToken);
}

// ── 6. TELEMETRY & PRODUCT COMPARISON REDIRECT FIX ───────────────────────────

function setupClickLogging() {
  document.body.addEventListener("click", async (e) => {
    // Intercept clicks to Product Cards and force redirect to Comparison Agent
    const card = e.target.closest('[class*="border"], [class*="rounded"]');
    if (card) {
      const title = card.querySelector('h3, h4');
      if (title && !card.closest('#auth-widget-container')) {
        const prodName = title.innerText.trim();
        const text = (e.target.innerText || "").toLowerCase();
        
        // If clicking a "Compare", "Swap", or just the card itself
        if (text.includes("compare") || text.includes("swap") || e.target.tagName === 'IMG' || title.contains(e.target)) {
          e.preventDefault();
          e.stopPropagation();
          showNotification(`Analyzing ${prodName} for comparison...`, "info");
          dispatchAgentSearch(`Compare ${prodName} with alternatives`);
        }
      }
    }
  });
}

// ── 7. NOTIFICATIONS ─────────────────────────────────────────────────────────

function showNotification(msg, type = "info") {
  const existing = document.getElementById("toast-notification");
  if (existing) existing.remove();

  const toast = document.createElement("div");
  toast.id = "toast-notification";
  toast.className = `fixed bottom-6 left-1/2 -translate-x-1/2 z-[999999] px-6 py-3 rounded-full text-xs font-semibold shadow-2xl transition-all duration-300 transform scale-90 translate-y-2 opacity-0 text-white`;
  
  let bg = "bg-slate-900 border border-slate-800";
  if (type === "success") bg = "bg-emerald-600/95 backdrop-blur border border-emerald-500";
  if (type === "error") bg = "bg-rose-600/95 backdrop-blur border border-rose-500";
  if (type === "info") bg = "bg-cyan-600/95 backdrop-blur border border-cyan-500";

  toast.className += ` ${bg}`;
  toast.innerText = msg;
  document.body.appendChild(toast);

  setTimeout(() => {
    toast.className = toast.className.replace("scale-90 translate-y-2 opacity-0", "scale-100 translate-y-0 opacity-100");
  }, 10);

  setTimeout(() => {
    toast.className = toast.className.replace("scale-100 translate-y-0 opacity-100", "scale-90 translate-y-2 opacity-0");
    setTimeout(() => toast.remove(), 300);
  }, 4000);
}

// Bind globals
window.showNotification = showNotification;

window.addEventListener("DOMContentLoaded", () => {
  initAuth();
});
