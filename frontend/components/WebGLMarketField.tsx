"use client";

import { useEffect, useRef, useState } from "react";

type Variant = "hero" | "ambient";

const VERTEX_SHADER = `
  attribute vec3 a_pos;
  attribute float a_size;
  attribute float a_phase;

  uniform float u_time;
  uniform float u_scroll;
  uniform vec2 u_mouse;
  uniform vec2 u_resolution;
  uniform float u_variant;

  varying float v_alpha;
  varying float v_accent;

  void main() {
    vec3 p = a_pos;

    // Abstract financial volatility-surface topology wave
    float wave1 = sin(p.x * 1.45 + u_time * 0.42 + a_phase * 0.35) * 0.22;
    float wave2 = cos(p.z * 1.35 - u_time * 0.31 + p.x * 0.7) * 0.19;
    float harmonic = sin((p.x + p.z) * 2.1 + u_time * 0.24) * 0.08;
    p.y += wave1 + wave2 + harmonic;

    // Gentle scroll-linked elevation shift & camera drift
    p.y += u_scroll * 0.55;
    float yaw = u_mouse.x * 0.16 + sin(u_time * 0.11) * 0.09;
    float pitch = 0.28 + u_mouse.y * 0.10 + u_scroll * 0.14;

    float cy = cos(yaw), sy = sin(yaw);
    float cx = cos(pitch), sx = sin(pitch);

    // Rotate Y
    vec3 r1 = vec3(p.x * cy - p.z * sy, p.y, p.x * sy + p.z * cy);
    // Rotate X
    vec3 r2 = vec3(r1.x, r1.y * cx - r1.z * sx, r1.y * sx + r1.z * cx);

    // Perspective projection
    float z = r2.z + (u_variant > 0.5 ? 4.35 : 4.85);
    float aspect = u_resolution.x / max(u_resolution.y, 1.0);
    float fov = 1.55;
    vec2 proj = vec2((r2.x * fov) / (z * aspect), (r2.y * fov) / z);

    gl_Position = vec4(proj, clamp(r2.z * 0.1, -0.95, 0.95), 1.0);

    float depthScale = clamp(3.6 / max(z, 0.6), 0.35, 2.2);
    gl_PointSize = a_size * depthScale * (u_variant > 0.5 ? 1.15 : 0.92);

    float ridge = smoothstep(-0.18, 0.36, wave1 + wave2);
    v_accent = ridge;
    float edgeFade = smoothstep(3.6, 1.2, length(a_pos.xz));
    float baseAlpha = u_variant > 0.5 ? 0.68 : 0.36;
    v_alpha = edgeFade * baseAlpha * clamp(depthScale * 0.65, 0.18, 1.0);
  }
`;

const FRAGMENT_SHADER = `
  precision mediump float;

  uniform vec3 u_colorBase;
  uniform vec3 u_colorAccent;
  uniform float u_isLight;

  varying float v_alpha;
  varying float v_accent;

  void main() {
    vec2 uv = gl_PointCoord - vec2(0.5);
    float d = length(uv);
    if (d > 0.5) discard;

    // Crisp luminous core with soft atmospheric halo
    float core = smoothstep(0.5, 0.08, d);
    float halo = pow(core, u_isLight > 0.5 ? 1.25 : 1.75);
    vec3 col = mix(u_colorBase, u_colorAccent, v_accent * (u_isLight > 0.5 ? 0.65 : 0.85));
    float alpha = clamp(halo * v_alpha * (u_isLight > 0.5 ? 1.45 : 1.0), 0.0, 0.92);

    gl_FragColor = vec4(col, alpha);
  }
`;

const LINE_VERTEX_SHADER = `
  attribute vec3 a_pos;
  attribute float a_phase;

  uniform float u_time;
  uniform float u_scroll;
  uniform vec2 u_mouse;
  uniform vec2 u_resolution;
  uniform float u_variant;

  varying float v_alpha;

  void main() {
    vec3 p = a_pos;
    float wave1 = sin(p.x * 1.45 + u_time * 0.42 + a_phase * 0.35) * 0.22;
    float wave2 = cos(p.z * 1.35 - u_time * 0.31 + p.x * 0.7) * 0.19;
    float harmonic = sin((p.x + p.z) * 2.1 + u_time * 0.24) * 0.08;
    p.y += wave1 + wave2 + harmonic + u_scroll * 0.55;

    float yaw = u_mouse.x * 0.16 + sin(u_time * 0.11) * 0.09;
    float pitch = 0.28 + u_mouse.y * 0.10 + u_scroll * 0.14;

    float cy = cos(yaw), sy = sin(yaw);
    float cx = cos(pitch), sx = sin(pitch);

    vec3 r1 = vec3(p.x * cy - p.z * sy, p.y, p.x * sy + p.z * cy);
    vec3 r2 = vec3(r1.x, r1.y * cx - r1.z * sx, r1.y * sx + r1.z * cx);

    float z = r2.z + (u_variant > 0.5 ? 4.35 : 4.85);
    float aspect = u_resolution.x / max(u_resolution.y, 1.0);
    float fov = 1.55;
    vec2 proj = vec2((r2.x * fov) / (z * aspect), (r2.y * fov) / z);

    gl_Position = vec4(proj, clamp(r2.z * 0.1, -0.95, 0.95), 1.0);
    float edgeFade = smoothstep(3.5, 0.9, length(a_pos.xz));
    v_alpha = edgeFade * (u_variant > 0.5 ? 0.14 : 0.08);
  }
`;

const LINE_FRAGMENT_SHADER = `
  precision mediump float;
  uniform vec3 u_colorBase;
  uniform vec3 u_colorAccent;
  uniform float u_isLight;
  varying float v_alpha;
  void main() {
    vec3 lineCol = u_isLight > 0.5 ? mix(u_colorBase, u_colorAccent, 0.45) : u_colorAccent;
    float a = clamp(v_alpha * (u_isLight > 0.5 ? 2.75 : 1.0), 0.0, 0.52);
    gl_FragColor = vec4(lineCol, a);
  }
`;

function compileShader(gl: WebGLRenderingContext, type: number, src: string): WebGLShader | null {
  const shader = gl.createShader(type);
  if (!shader) return null;
  gl.shaderSource(shader, src);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
    gl.deleteShader(shader);
    return null;
  }
  return shader;
}

function linkProgram(gl: WebGLRenderingContext, vsSrc: string, fsSrc: string): WebGLProgram | null {
  const vs = compileShader(gl, gl.VERTEX_SHADER, vsSrc);
  const fs = compileShader(gl, gl.FRAGMENT_SHADER, fsSrc);
  if (!vs || !fs) return null;
  const prog = gl.createProgram();
  if (!prog) return null;
  gl.attachShader(prog, vs);
  gl.attachShader(prog, fs);
  gl.linkProgram(prog);
  gl.deleteShader(vs);
  gl.deleteShader(fs);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
    gl.deleteProgram(prog);
    return null;
  }
  return prog;
}

/**
 * GPU-accelerated WebGL abstract financial volatility-surface topology & depth particles.
 * - Zero external dependencies (native WebGL1/WebGL2)
 * - Respects prefers-reduced-motion (renders one crisp static frame)
 * - Pauses automatically when tab is hidden
 * - Graceful static architectural SVG fallback when WebGL is unavailable
 */
export default function WebGLMarketField({
  variant = "hero",
  className = "",
}: {
  variant?: Variant;
  className?: string;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [fallback, setFallback] = useState(false);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const gl = canvas.getContext("webgl", {
      alpha: true,
      antialias: true,
      depth: false,
      powerPreference: "low-power",
      preserveDrawingBuffer: false,
    });

    if (!gl) {
      setFallback(true);
      return;
    }

    const ptProg = linkProgram(gl, VERTEX_SHADER, FRAGMENT_SHADER);
    const lnProg = linkProgram(gl, LINE_VERTEX_SHADER, LINE_FRAGMENT_SHADER);
    if (!ptProg || !lnProg) {
      setFallback(true);
      return;
    }

    // Build structured 3D financial topology lattice + ambient floating depth nodes
    const cols = variant === "hero" ? 34 : 24;
    const rows = variant === "hero" ? 20 : 12;
    const widthSpan = 6.2;
    const depthSpan = 4.6;

    const gridPositions: number[] = [];
    const gridSizes: number[] = [];
    const gridPhases: number[] = [];

    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const x = ((c / (cols - 1)) - 0.5) * widthSpan;
        const z = ((r / (rows - 1)) - 0.5) * depthSpan;
        const y = variant === "hero" ? -0.45 : -0.15;
        gridPositions.push(x, y, z);
        gridSizes.push(((r + c) % 5 === 0 ? 4.4 : 2.5));
        gridPhases.push((c * 0.17 + r * 0.29));
      }
    }

    // Subtle floating atmospheric particles above the lattice
    const floatCount = variant === "hero" ? 56 : 24;
    for (let i = 0; i < floatCount; i++) {
      const seed1 = Math.sin(i * 12.9898) * 43758.5453;
      const seed2 = Math.sin(i * 78.233) * 43758.5453;
      const seed3 = Math.sin(i * 39.425) * 43758.5453;
      const rx = (seed1 - Math.floor(seed1) - 0.5) * widthSpan * 1.15;
      const rz = (seed2 - Math.floor(seed2) - 0.5) * depthSpan * 1.1;
      const ry = (seed3 - Math.floor(seed3)) * 1.65 - 0.2;
      gridPositions.push(rx, ry, rz);
      gridSizes.push(2.2 + (i % 3) * 1.4);
      gridPhases.push(i * 0.41);
    }

    // Build clean horizon-line segments across rows for subtle spatial topology
    const linePositions: number[] = [];
    const linePhases: number[] = [];
    for (let r = 0; r < rows; r += 2) {
      for (let c = 0; c < cols - 1; c++) {
        const idxA = r * cols + c;
        const idxB = r * cols + c + 1;
        linePositions.push(
          gridPositions[idxA * 3], gridPositions[idxA * 3 + 1], gridPositions[idxA * 3 + 2],
          gridPositions[idxB * 3], gridPositions[idxB * 3 + 1], gridPositions[idxB * 3 + 2],
        );
        linePhases.push(gridPhases[idxA], gridPhases[idxB]);
      }
    }

    const ptCount = gridPositions.length / 3;
    const lnCount = linePositions.length / 3;

    const ptPosBuf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, ptPosBuf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(gridPositions), gl.STATIC_DRAW);

    const ptSizeBuf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, ptSizeBuf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(gridSizes), gl.STATIC_DRAW);

    const ptPhaseBuf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, ptPhaseBuf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(gridPhases), gl.STATIC_DRAW);

    const lnPosBuf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, lnPosBuf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(linePositions), gl.STATIC_DRAW);

    const lnPhaseBuf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, lnPhaseBuf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(linePhases), gl.STATIC_DRAW);

    const ptLoc = {
      pos: gl.getAttribLocation(ptProg, "a_pos"),
      size: gl.getAttribLocation(ptProg, "a_size"),
      phase: gl.getAttribLocation(ptProg, "a_phase"),
      time: gl.getUniformLocation(ptProg, "u_time"),
      scroll: gl.getUniformLocation(ptProg, "u_scroll"),
      mouse: gl.getUniformLocation(ptProg, "u_mouse"),
      resolution: gl.getUniformLocation(ptProg, "u_resolution"),
      variant: gl.getUniformLocation(ptProg, "u_variant"),
      colorBase: gl.getUniformLocation(ptProg, "u_colorBase"),
      colorAccent: gl.getUniformLocation(ptProg, "u_colorAccent"),
      isLight: gl.getUniformLocation(ptProg, "u_isLight"),
    };

    const lnLoc = {
      pos: gl.getAttribLocation(lnProg, "a_pos"),
      phase: gl.getAttribLocation(lnProg, "a_phase"),
      time: gl.getUniformLocation(lnProg, "u_time"),
      scroll: gl.getUniformLocation(lnProg, "u_scroll"),
      mouse: gl.getUniformLocation(lnProg, "u_mouse"),
      resolution: gl.getUniformLocation(lnProg, "u_resolution"),
      variant: gl.getUniformLocation(lnProg, "u_variant"),
      colorBase: gl.getUniformLocation(lnProg, "u_colorBase"),
      colorAccent: gl.getUniformLocation(lnProg, "u_colorAccent"),
      isLight: gl.getUniformLocation(lnProg, "u_isLight"),
    };

    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);

    const mouseTarget = { x: 0, y: 0 };
    const mouseCurrent = { x: 0, y: 0 };
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 1.75);
      const rect = canvas.getBoundingClientRect();
      const w = Math.max(1, Math.floor(rect.width * dpr));
      const h = Math.max(1, Math.floor(rect.height * dpr));
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
      }
      gl.viewport(0, 0, w, h);
    };

    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(canvas);

    const onPointerMove = (e: PointerEvent) => {
      if (reduced) return;
      mouseTarget.x = (e.clientX / Math.max(window.innerWidth, 1) - 0.5) * 2;
      mouseTarget.y = (e.clientY / Math.max(window.innerHeight, 1) - 0.5) * 2;
    };
    window.addEventListener("pointermove", onPointerMove, { passive: true });

    let isLight = document.documentElement.getAttribute("data-theme") === "light";
    const themeObserver = new MutationObserver(() => {
      isLight = document.documentElement.getAttribute("data-theme") === "light";
      if (reduced) renderFrame(performance.now());
    });
    themeObserver.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme"],
    });

    let scrollProg = 0;
    const onScroll = () => {
      scrollProg = Math.min(1, Math.max(0, window.scrollY / 900));
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();

    let inView = true;
    const io = new IntersectionObserver(
      (entries) => {
        inView = entries[0]?.isIntersecting ?? true;
      },
      { threshold: 0.01 },
    );
    io.observe(canvas);

    let rafId = 0;
    let lastDraw = 0;
    let startTime = performance.now();
    let hidden = document.hidden;
    const minFrameMs = variant === "hero" ? 16 : 33;

    const renderFrame = (now: number) => {
      if (!reduced && !hidden) {
        rafId = window.requestAnimationFrame(renderFrame);
      }
      if (!inView && !reduced) return;
      if (!reduced && now - lastDraw < minFrameMs) return;
      lastDraw = now;

      const t = reduced ? 1.8 : (now - startTime) * 0.001;
      mouseCurrent.x += (mouseTarget.x - mouseCurrent.x) * 0.045;
      mouseCurrent.y += (mouseTarget.y - mouseCurrent.y) * 0.045;

      const baseRgb: [number, number, number] = isLight ? [0.075, 0.125, 0.220] : [0.64, 0.62, 0.58];
      const accentRgb: [number, number, number] = isLight ? [0.58, 0.39, 0.06] : [0.831, 0.686, 0.216];
      const varNum = variant === "hero" ? 1.0 : 0.0;

      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);

      // 1. Subtle structural topology lines
      gl.useProgram(lnProg);
      gl.bindBuffer(gl.ARRAY_BUFFER, lnPosBuf);
      gl.enableVertexAttribArray(lnLoc.pos);
      gl.vertexAttribPointer(lnLoc.pos, 3, gl.FLOAT, false, 0, 0);

      gl.bindBuffer(gl.ARRAY_BUFFER, lnPhaseBuf);
      gl.enableVertexAttribArray(lnLoc.phase);
      gl.vertexAttribPointer(lnLoc.phase, 1, gl.FLOAT, false, 0, 0);

      gl.uniform1f(lnLoc.time, t);
      gl.uniform1f(lnLoc.scroll, scrollProg);
      gl.uniform2f(lnLoc.mouse, mouseCurrent.x, mouseCurrent.y);
      gl.uniform2f(lnLoc.resolution, canvas.width, canvas.height);
      gl.uniform1f(lnLoc.variant, varNum);
      gl.uniform3f(lnLoc.colorBase, baseRgb[0], baseRgb[1], baseRgb[2]);
      gl.uniform3f(lnLoc.colorAccent, accentRgb[0], accentRgb[1], accentRgb[2]);
      gl.uniform1f(lnLoc.isLight, isLight ? 1.0 : 0.0);
      gl.drawArrays(gl.LINES, 0, lnCount);

      // 2. Depth-projected luminous data lattice & floating particles
      gl.useProgram(ptProg);
      gl.bindBuffer(gl.ARRAY_BUFFER, ptPosBuf);
      gl.enableVertexAttribArray(ptLoc.pos);
      gl.vertexAttribPointer(ptLoc.pos, 3, gl.FLOAT, false, 0, 0);

      gl.bindBuffer(gl.ARRAY_BUFFER, ptSizeBuf);
      gl.enableVertexAttribArray(ptLoc.size);
      gl.vertexAttribPointer(ptLoc.size, 1, gl.FLOAT, false, 0, 0);

      gl.bindBuffer(gl.ARRAY_BUFFER, ptPhaseBuf);
      gl.enableVertexAttribArray(ptLoc.phase);
      gl.vertexAttribPointer(ptLoc.phase, 1, gl.FLOAT, false, 0, 0);

      gl.uniform1f(ptLoc.time, t);
      gl.uniform1f(ptLoc.scroll, scrollProg);
      gl.uniform2f(ptLoc.mouse, mouseCurrent.x, mouseCurrent.y);
      gl.uniform2f(ptLoc.resolution, canvas.width, canvas.height);
      gl.uniform1f(ptLoc.variant, varNum);
      gl.uniform3f(ptLoc.colorBase, baseRgb[0], baseRgb[1], baseRgb[2]);
      gl.uniform3f(ptLoc.colorAccent, accentRgb[0], accentRgb[1], accentRgb[2]);
      gl.uniform1f(ptLoc.isLight, isLight ? 1.0 : 0.0);
      gl.drawArrays(gl.POINTS, 0, ptCount);
    };

    const onVisibility = () => {
      hidden = document.hidden;
      if (!hidden && !reduced) {
        startTime = performance.now() - 1800;
        rafId = window.requestAnimationFrame(renderFrame);
      } else if (hidden) {
        window.cancelAnimationFrame(rafId);
      }
    };
    document.addEventListener("visibilitychange", onVisibility);

    rafId = window.requestAnimationFrame(renderFrame);

    return () => {
      window.cancelAnimationFrame(rafId);
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("scroll", onScroll);
      themeObserver.disconnect();
      io.disconnect();
      ro.disconnect();
      gl.deleteBuffer(ptPosBuf);
      gl.deleteBuffer(ptSizeBuf);
      gl.deleteBuffer(ptPhaseBuf);
      gl.deleteBuffer(lnPosBuf);
      gl.deleteBuffer(lnPhaseBuf);
      gl.deleteProgram(ptProg);
      gl.deleteProgram(lnProg);
    };
  }, [variant]);

  if (fallback) {
    return (
      <div
        aria-hidden="true"
        className={`pointer-events-none absolute inset-0 overflow-hidden ${className}`}
        style={{
          background:
            "radial-gradient(ellipse 70% 55% at 25% 30%, var(--accent-soft), transparent 72%)",
        }}
      />
    );
  }

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className={`pointer-events-none absolute inset-0 h-full w-full ${className}`}
    />
  );
}
