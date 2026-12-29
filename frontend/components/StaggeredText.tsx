"use client";

import type { ElementType } from "react";

/**
 * Principle 7A: Staggered Editorial Text Reveal.
 * Splits a headline cleanly by word and animates each word progressively
 * with GPU transform + opacity (automatically disabled under prefers-reduced-motion).
 */
export default function StaggeredText({
  text,
  as: Tag = "h1",
  className = "",
  staggerMs = 42,
  delayMs = 0,
}: {
  text: string;
  as?: ElementType;
  className?: string;
  staggerMs?: number;
  delayMs?: number;
}) {
  const words = text.trim().split(/\s+/);

  return (
    <Tag className={className} aria-label={text}>
      {words.map((word, idx) => (
        <span
          key={`${word}-${idx}`}
          className="inline-block overflow-hidden align-top"
          style={{ marginRight: idx < words.length - 1 ? "0.28em" : 0 }}
        >
          <span
            className="tr-stagger-word"
            style={{ animationDelay: `${delayMs + idx * staggerMs}ms` }}
            aria-hidden="true"
          >
            {word}
          </span>
        </span>
      ))}
    </Tag>
  );
}
