type Paddle = { Environment: { set: (environment: "sandbox") => void }; Initialize: (options: { token: string }) => void; Checkout: { open: (options: { transactionId: string; settings: { displayMode: "overlay"; allowLogout: false } }) => void; close: () => void } };
declare global { interface Window { Paddle?: Paddle } }
let loader: Promise<Paddle> | null = null;
let initialized: string | null = null;
function loadPaddle(): Promise<Paddle> {
  if (loader) return loader;
  loader = new Promise<Paddle>((resolve, reject) => {
    if (window.Paddle) { resolve(window.Paddle); return; }
    const script = document.createElement("script"); script.src = "https://cdn.paddle.com/paddle/v2/paddle.js"; script.async = true;
    const timeout = setTimeout(() => fail(), 15000);
    const fail = () => { clearTimeout(timeout); script.remove(); loader = null; reject(new Error("Paddle checkout could not load. Your saved checkout can be retried.")); };
    script.onerror = fail; script.onload = () => { clearTimeout(timeout); if (window.Paddle) resolve(window.Paddle); else fail(); };
    document.head.appendChild(script);
  });
  return loader;
}
export async function openPaddleCheckout(environment: "sandbox" | "live", token: string, transactionId: string, active: () => boolean) {
  if (!/^(test|live)_[a-zA-Z0-9]+$/.test(token) || !token.startsWith(environment === "sandbox" ? "test_" : "live_") || !/^txn_[a-z0-9]{26}$/.test(transactionId)) throw new Error("The checkout configuration could not be validated.");
  if (!active()) return;
  const paddle = await loadPaddle(); if (!active()) return;
  const scope = `${environment}:${token}`;
  if (initialized && initialized !== scope) throw new Error("Checkout settings changed. Reload the page before paying.");
  if (!initialized) { if (environment === "sandbox") paddle.Environment.set("sandbox"); paddle.Initialize({ token }); initialized = scope; }
  if (active()) paddle.Checkout.open({ transactionId, settings: { displayMode: "overlay", allowLogout: false } });
}
export function closePaddleCheckout() { if (initialized) window.Paddle?.Checkout.close(); }
