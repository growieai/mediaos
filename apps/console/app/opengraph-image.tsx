import { ImageResponse } from "next/og";
export const alt = "Media OS — Create your AI influencer. Build a digital presence for your business or your clients. Invitation-only early access.";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";
export default function OpenGraphImage() {
  return new ImageResponse(<div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", padding: "66px 78px", background: "#f7f8f3", color: "#173e34", justifyContent: "space-between" }}><div style={{ display: "flex", fontSize: 38, fontWeight: 700 }}>mediaos<span style={{ color: "#d38065" }}>.</span></div><div style={{ display: "flex", flexDirection: "column", gap: 20 }}><div style={{ display: "flex", fontSize: 78, fontWeight: 700, letterSpacing: -4 }}>Create your AI influencer.</div><div style={{ display: "flex", fontSize: 32, color: "#48604d" }}>Build a digital presence for your business or your clients.</div></div><div style={{ display: "flex", justifyContent: "space-between", fontSize: 22 }}><span>mediaos.growie.ai</span><span>Invitation-only early access</span></div></div>, size);
}
