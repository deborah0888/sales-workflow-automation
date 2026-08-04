import React, { useMemo } from 'react';

// Renders a small number of slow-drifting particles for ambient AI-dashboard depth.
// Purely decorative, positions/durations randomized once per mount.
export default function ParticleField({ count = 22 }) {
  const particles = useMemo(() => {
    return Array.from({ length: count }).map((_, i) => ({
      id: i,
      left: Math.random() * 100,
      size: 1 + Math.random() * 2.5,
      duration: 14 + Math.random() * 18,
      delay: Math.random() * 18,
      opacity: 0.2 + Math.random() * 0.4
    }));
  }, [count]);

  return (
    <div className="particle-field" aria-hidden="true">
      {particles.map(p => (
        <span
          key={p.id}
          className="particle"
          style={{
            left: `${p.left}%`,
            width: `${p.size}px`,
            height: `${p.size}px`,
            bottom: '-10px',
            animationDuration: `${p.duration}s`,
            animationDelay: `${p.delay}s`,
            opacity: p.opacity
          }}
        />
      ))}
    </div>
  );
}
