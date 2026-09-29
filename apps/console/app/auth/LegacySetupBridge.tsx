"use client";
import { useEffect } from "react";

export default function LegacySetupBridge() {
  useEffect(() => {
    const forward = () => {
      if (!window.location.hash.startsWith("#setup=")) return;
      const token = new URLSearchParams(window.location.hash.slice(1)).get("setup");
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
      window.location.replace(token && /^[a-zA-Z0-9_-]{20,512}$/.test(token) ? `/login#setup=${encodeURIComponent(token)}` : "/login#setup=invalid");
    };
    forward(); window.addEventListener("hashchange", forward);
    return () => window.removeEventListener("hashchange", forward);
  }, []);
  return null;
}
