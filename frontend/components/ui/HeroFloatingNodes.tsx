"use client";

export function HeroFloatingNodes() {
  return (
    <img
      src="/hero-bg.gif"
      alt=""
      aria-hidden="true"
      className="absolute inset-0 w-full h-full object-cover pointer-events-none z-[1]"
      style={{
        opacity: 0.18,
        mixBlendMode: "screen",
      }}
    />
  );
}
