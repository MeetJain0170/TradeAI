"use client";

import { useId, useState } from "react";

export default function TradeAILogo({
  size = 34,
  className = "",
}: {
  size?: number;
  className?: string;
}) {
  const uid = useId().replace(/:/g, "");
  const [hovered, setHovered] = useState(false);
  const bgId = `ta-bg-${uid}`;
  const armorId = `ta-armor-${uid}`;
  const chromeId = `ta-chrome-${uid}`;
  const glowId = `ta-glow-${uid}`;

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      className={`ta-bull-logo ${className}`}
      aria-label="TradeAI Cyber-Bull Logo"
    >
      <defs>
        <linearGradient id={bgId} x1="8" y1="6" x2="56" y2="58" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#26262a" />
          <stop offset="55%" stopColor="#18181b" />
          <stop offset="100%" stopColor="#111113" />
        </linearGradient>
        <linearGradient id={armorId} x1="16" y1="14" x2="48" y2="54" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#4f4f58" />
          <stop offset="50%" stopColor="#2b2b30" />
          <stop offset="100%" stopColor="#1a1a1e" />
        </linearGradient>
        <linearGradient id={chromeId} x1="10" y1="8" x2="54" y2="52" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#fafafa" />
          <stop offset="48%" stopColor="#a1a1aa" />
          <stop offset="100%" stopColor="#52525b" />
        </linearGradient>
        <radialGradient id={glowId} cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor={hovered ? "#f87171" : "#4ade80"} stopOpacity="0.95" />
          <stop offset="65%" stopColor={hovered ? "#ef4444" : "#22c55e"} stopOpacity="0.45" />
          <stop offset="100%" stopColor={hovered ? "#ef4444" : "#22c55e"} stopOpacity="0" />
        </radialGradient>
      </defs>

      {/* Outer Charcoal Shield Frame */}
      <rect
        x="2"
        y="2"
        width="60"
        height="60"
        rx="14"
        fill={`url(#${bgId})`}
        stroke={hovered ? "#ef4444" : "#3a3a40"}
        strokeOpacity={hovered ? 0.65 : 1}
        strokeWidth="1.5"
      />
      <rect
        x="4.5"
        y="4.5"
        width="55"
        height="55"
        rx="12"
        stroke="#ffffff"
        strokeOpacity="0.06"
        strokeWidth="1"
      />

      {/* Sweeping Curved Metallic Bull Horns (Outward & Upward) */}
      <path
        d="M21 21C13 21 8.5 16.5 8 9C11.5 13 15 15.2 21.5 15.8Z"
        fill={`url(#${chromeId})`}
        stroke="#e4e4e7"
        strokeWidth="1"
        strokeLinejoin="round"
      />
      <path
        d="M43 21C51 21 55.5 16.5 56 9C52.5 13 49 15.2 42.5 15.8Z"
        fill={`url(#${chromeId})`}
        stroke="#e4e4e7"
        strokeWidth="1"
        strokeLinejoin="round"
      />

      {/* Small Flared Bull Ears tucked just under the horn bases */}
      <path d="M18 24L11.5 25.5L15 29.5L19.5 28Z" fill="#27272c" stroke="#71717a" strokeWidth="0.9" strokeLinejoin="round" />
      <path d="M46 24L52.5 25.5L49 29.5L44.5 28Z" fill="#27272c" stroke="#71717a" strokeWidth="0.9" strokeLinejoin="round" />

      {/* Broad Heavy Bull Cranium & Cheek Plates */}
      <path
        d="M20 16H44L47 25L44 37L39 49H25L20 37L17 25Z"
        fill={`url(#${armorId})`}
        stroke={`url(#${chromeId})`}
        strokeWidth="1.4"
        strokeLinejoin="round"
      />

      {/* Heavy Angular Brow Ridge */}
      <path
        d="M17.5 24.5L32 28L46.5 24.5L44.5 21L32 23.5L19.5 21Z"
        fill="#35353c"
        stroke="#71717a"
        strokeWidth="0.85"
        strokeLinejoin="round"
      />

      {/* Forehead AI Core & Symmetrical Neural Traces */}
      <circle cx="32" cy="19.5" r="3.4" fill={`url(#${glowId})`} />
      <polygon
        className="ta-bull-eye"
        points="32,16.8 34.4,19.5 32,22.2 29.6,19.5"
        fill="#4ade80"
        stroke="#ededed"
        strokeWidth="0.6"
      />
      <path d="M29.4 19.5H23.5L21.5 21.8M34.6 19.5H40.5L42.5 21.8" stroke="#e4e4e7" strokeWidth="1" strokeLinecap="round" />
      <circle cx="21.5" cy="21.8" r="0.9" fill="#e4e4e7" />
      <circle cx="42.5" cy="21.8" r="0.9" fill="#e4e4e7" />

      {/* Fierce Angled Cyber-Bull Eyes (Emerald -> Crimson Red on hover) */}
      <circle cx="24" cy="29.5" r="4.6" fill={`url(#${glowId})`} />
      <polygon
        className="ta-bull-eye"
        points="19.5,27.5 27.5,29.2 26,31.8 21,31"
        fill="#4ade80"
        stroke="#dcfce7"
        strokeWidth="0.6"
      />
      <circle cx="40" cy="29.5" r="4.6" fill={`url(#${glowId})`} />
      <polygon
        className="ta-bull-eye"
        points="44.5,27.5 36.5,29.2 38,31.8 43,31"
        fill="#4ade80"
        stroke="#dcfce7"
        strokeWidth="0.6"
      />

      {/* White-Silver Cheek AI Circuit Traces */}
      <path
        d="M19.5 33.5H22.5L24.5 37.5M44.5 33.5H41.5L39.5 37.5"
        stroke="#e4e4e7"
        strokeOpacity="0.85"
        strokeWidth="1"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle className="ta-bull-node" cx="19.5" cy="33.5" r="1" fill="#22c55e" />
      <circle className="ta-bull-node" cx="44.5" cy="33.5" r="1" fill="#22c55e" />

      {/* Broad Bull Muzzle / Snout */}
      <path
        d="M23.5 37.5L32 35.5L40.5 37.5L41.5 46.5L37 50.5H27L22.5 46.5Z"
        fill="#1a1a1f"
        stroke={`url(#${chromeId})`}
        strokeWidth="1.2"
        strokeLinejoin="round"
      />

      {/* Flared Bull Nostrils */}
      <ellipse cx="27" cy="43.5" rx="2.1" ry="1.4" transform="rotate(-18 27 43.5)" fill="#0d0d10" stroke="#a1a1aa" strokeWidth="0.8" />
      <ellipse cx="37" cy="43.5" rx="2.1" ry="1.4" transform="rotate(18 37 43.5)" fill="#0d0d10" stroke="#a1a1aa" strokeWidth="0.8" />

      {/* Chrome Nose Ring */}
      <path
        d="M28.2 47.5C28.2 51.8 35.8 51.8 35.8 47.5"
        stroke={`url(#${chromeId})`}
        strokeWidth="1.8"
        strokeLinecap="round"
      />
      <circle className="ta-bull-node" cx="32" cy="50.7" r="1.2" fill="#22c55e" />

      {/* Snorting Steam / Smoke Puffs billowing outside the logo on Hover */}
      <g className="ta-bull-smoke-l" style={{ transformOrigin: "26px 45px" }}>
        <circle cx="23" cy="45" r="3.4" fill="#e5e5e5" fillOpacity="0.72" />
        <circle cx="19" cy="48" r="3.0" fill="#d4d4d8" fillOpacity="0.62" />
        <circle cx="16" cy="43" r="2.6" fill="#fafafa" fillOpacity="0.58" />
        <circle cx="14" cy="49" r="2.2" fill="#e5e5e5" fillOpacity="0.5" />
      </g>
      <g className="ta-bull-smoke-l ta-bull-smoke-l-delay" style={{ transformOrigin: "26px 45px" }}>
        <circle cx="22" cy="46" r="3.2" fill="#e5e5e5" fillOpacity="0.65" />
        <circle cx="17" cy="49" r="2.8" fill="#d4d4d8" fillOpacity="0.55" />
        <circle cx="13" cy="45" r="2.5" fill="#fafafa" fillOpacity="0.5" />
      </g>
      <g className="ta-bull-smoke-l ta-bull-smoke-l-delay2" style={{ transformOrigin: "26px 45px" }}>
        <circle cx="24" cy="47" r="3.0" fill="#f4f4f5" fillOpacity="0.6" />
        <circle cx="18" cy="51" r="2.7" fill="#d4d4d8" fillOpacity="0.5" />
      </g>

      <g className="ta-bull-smoke-r" style={{ transformOrigin: "38px 45px" }}>
        <circle cx="41" cy="45" r="3.4" fill="#e5e5e5" fillOpacity="0.72" />
        <circle cx="45" cy="48" r="3.0" fill="#d4d4d8" fillOpacity="0.62" />
        <circle cx="48" cy="43" r="2.6" fill="#fafafa" fillOpacity="0.58" />
        <circle cx="50" cy="49" r="2.2" fill="#e5e5e5" fillOpacity="0.5" />
      </g>
      <g className="ta-bull-smoke-r ta-bull-smoke-r-delay" style={{ transformOrigin: "38px 45px" }}>
        <circle cx="42" cy="46" r="3.2" fill="#e5e5e5" fillOpacity="0.65" />
        <circle cx="47" cy="49" r="2.8" fill="#d4d4d8" fillOpacity="0.55" />
        <circle cx="51" cy="45" r="2.5" fill="#fafafa" fillOpacity="0.5" />
      </g>
      <g className="ta-bull-smoke-r ta-bull-smoke-r-delay2" style={{ transformOrigin: "38px 45px" }}>
        <circle cx="40" cy="47" r="3.0" fill="#f4f4f5" fillOpacity="0.6" />
        <circle cx="46" cy="51" r="2.7" fill="#d4d4d8" fillOpacity="0.5" />
      </g>
    </svg>
  );
}
