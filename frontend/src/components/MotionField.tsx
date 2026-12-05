import { useEffect, useRef } from "react";

type Drift = {
  x: number;
  y: number;
  speed: number;
  phase: number;
};

export function MotionField() {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) {
      return;
    }
    const context = canvas.getContext("2d");
    if (!context) {
      return;
    }
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const marks: Drift[] = Array.from({ length: 6 }, (_, index) => ({
      x: 0,
      y: 0,
      speed: 0.18 + index * 0.04,
      phase: (index / 6) * Math.PI * 2,
    }));
    let frame = 0;

    const draw = (time: number) => {
      const ratio = window.devicePixelRatio || 1;
      const width = window.innerWidth;
      const height = window.innerHeight;
      const pixelWidth = Math.floor(width * ratio);
      const pixelHeight = Math.floor(height * ratio);
      if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
        canvas.width = pixelWidth;
        canvas.height = pixelHeight;
      }
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
      context.clearRect(0, 0, width, height);
      const t = reduce ? 0 : time / 1000;

      const glowX = width * 0.78 + Math.sin(t * 0.25) * 30;
      const glowY = height * 0.18 + Math.cos(t * 0.2) * 20;
      const glow = context.createRadialGradient(glowX, glowY, 0, glowX, glowY, 320);
      glow.addColorStop(0, "rgba(228, 160, 74, 0.18)");
      glow.addColorStop(1, "rgba(228, 160, 74, 0)");
      context.fillStyle = glow;
      context.fillRect(0, 0, width, height);

      context.strokeStyle = "rgba(228, 160, 74, 0.35)";
      context.lineWidth = 1.25;
      context.beginPath();
      context.arc(width * 0.84, height * 0.74, 96, t * 0.45, t * 0.45 + 1.6);
      context.stroke();
      context.beginPath();
      context.arc(width * 0.84, height * 0.74, 128, -t * 0.3, -t * 0.3 + 1.1);
      context.stroke();

      context.strokeStyle = "rgba(228, 160, 74, 0.55)";
      context.lineWidth = 1.4;
      context.lineCap = "round";
      context.lineJoin = "round";
      for (const mark of marks) {
        const orbit = 108 + (mark.phase % 1.2) * 36;
        const x = width * 0.86 + Math.cos(t * mark.speed + mark.phase) * orbit;
        const y = height * 0.78 + Math.sin(t * mark.speed + mark.phase) * orbit * 0.55;
        context.save();
        context.translate(x, y);
        context.rotate(mark.phase + t * mark.speed * 0.35);
        context.beginPath();
        context.moveTo(-7, -5);
        context.lineTo(0, 5);
        context.lineTo(7, -5);
        context.stroke();
        context.restore();
      }

      if (!reduce) {
        frame = window.requestAnimationFrame(draw);
      }
    };

    frame = window.requestAnimationFrame(draw);
    return () => window.cancelAnimationFrame(frame);
  }, []);

  return <canvas ref={canvasRef} aria-hidden="true" className="pointer-events-none fixed inset-0 z-0" />;
}
