"use client";

/**
 * Scroll film: the page's opening story. A pinned stage draws a spliced film
 * frame by frame on a canvas, and the scroll position is its only clock:
 * scroll down and the film runs forward, scroll up and it runs back. The
 * scene text is driven by the same smoothed scroll value, so picture and
 * words move as one timeline.
 *
 * Source footage: frontend/public/media/landing2.mp4 (15 s) up to frame 196,
 * a 12-frame crossfade, then Landing1.mp4 (5 s) from frame 56 to the end,
 * because the long film's closing wordmark is garbled. Frames live in
 * /media/film/d (1440x810, landscape screens) and /media/film/m (720x720,
 * every second frame, portrait screens).
 *
 * At the very top, before any scroll, a CSS glass cube keeps turning in
 * place of the film's still cube; the first bit of scroll settles it into
 * the film's pose and hands over to the footage.
 */

import { useEffect, useRef } from "react";

import { AuthEntryButton } from "@/components/landing/AuthEntryButton";

import {
  CUBE_FIT,
  CUBE_PERIOD,
  FRAME_COUNT,
  MOBILE_CROP,
  MOBILE_FRAME_COUNT,
  SCENE_TIMING,
  TOTAL_UNITS,
  clamp01,
  easeInCubic,
  easeOutQuart,
  frameAt,
  loadOrder,
  smoothstep,
} from "./film";
import styles from "./ScrollFilm.module.css";

type Scene = {
  lines: string[];
  body?: string;
  /** A still from the film for the reduced-motion layout. */
  still: number;
};

const SCENES: Scene[] = [
  {
    lines: ["Find where", "your art", "is being copied."],
    body: "An invisible watermark and regular scans of the public web, for illustrators, photographers and designers. Free for up to 3 artworks, no card needed.",
    still: 0,
  },
  {
    lines: ["A signature", "nobody can see."],
    body: "Upload your original. You get back a copy with a signed code hidden in its fine detail. Nothing visible is added to the picture.",
    still: 62,
  },
  {
    lines: ["Share the copy.", "Keep the original."],
    body: "Your original stays private. We never publish it, and we never use your art to train models.",
    still: 112,
  },
  {
    lines: ["Then we keep", "looking."],
    body: "Scheduled scans ask Google's web detection for public pages that show your image: weekly or monthly on every plan, daily on Studio. When one finds something new, we email you a count and a link.",
    still: 168,
  },
  {
    lines: ["Every result is", "checked against", "your original."],
    body: "We compare each page we find with your artwork and look for your watermark. You see both images side by side and decide what it is.",
    still: 212,
  },
];

const BG = "#03080f";

const CUBE_TEXTURES = [
  "/media/film/cube-front.webp",
  "/media/film/cube-right.webp",
  "/media/film/cube-bottom.webp",
];
const CUBE_MATRIX = `matrix3d(${CUBE_FIT.matrix3d.join(",")})`;

type Mode = "land" | "port";

export function ScrollFilm() {
  const filmRef = useRef<HTMLElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const cubeWrapRef = useRef<HTMLDivElement>(null);
  const cubeRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const film = filmRef.current;
    const canvas = canvasRef.current;
    const cubeWrap = cubeWrapRef.current;
    const cube = cubeRef.current;
    if (!film || !canvas || !cubeWrap || !cube) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const ctx = canvas.getContext("2d", { alpha: false });
    if (!ctx) return;

    film.dataset.live = "true";

    // Scene elements, cached once.
    const scenes = Array.from(
      film.querySelectorAll<HTMLElement>("[data-scene]"),
    ).map((el) => ({
      el,
      lines: Array.from(el.querySelectorAll<HTMLElement>("[data-line]")),
      fades: Array.from(el.querySelectorAll<HTMLElement>("[data-fade]")),
      shown: true,
    }));

    // Frame sets, one per screen shape, loaded on demand.
    type FrameSet = {
      frames: (HTMLImageElement | null)[];
      plate: HTMLImageElement | null;
      started: boolean;
    };
    const sets: Record<Mode, FrameSet> = {
      land: { frames: Array(FRAME_COUNT).fill(null), plate: null, started: false },
      port: { frames: Array(MOBILE_FRAME_COUNT).fill(null), plate: null, started: false },
    };
    let mode: Mode = "land";
    let needsDraw = true;
    let disposed = false;
    // Intro: the cube and its backdrop fade in once both are in place, so
    // nothing shows at a provisional size or position first.
    let placed = false;
    let texturesReady = false;
    let introStart = -1;
    let intro = 0;
    Promise.all(
      CUBE_TEXTURES.map((url) => {
        const img = new Image();
        img.src = url;
        return img.decode().catch(() => undefined);
      }),
    ).then(() => {
      texturesReady = true;
    });

    const src = (m: Mode, i: number) =>
      `/media/film/${m === "land" ? "d" : "m"}/${String(i).padStart(3, "0")}.webp`;

    function startLoading(m: Mode) {
      const set = sets[m];
      if (set.started) return;
      set.started = true;

      const plate = new Image();
      plate.src = m === "land" ? "/media/film/plate.webp" : "/media/film/plate-m.webp";
      plate.onload = () => {
        set.plate = plate;
        needsDraw = true;
      };

      const order = loadOrder(set.frames.length, m === "land" ? 16 : 8);
      let next = 0;
      const pump = () => {
        if (disposed || next >= order.length) return;
        const index = order[next++];
        const img = new Image();
        img.decoding = "async";
        img.src = src(m, index);
        const done = () => {
          set.frames[index] = img;
          needsDraw = true;
          pump();
        };
        img
          .decode()
          .then(done)
          .catch(() => pump());
      };
      for (let k = 0; k < 6; k++) pump();
    }

    // Layout measurements.
    let cw = 0;
    let ch = 0;
    let dpr = 1;
    let filmTop = 0;
    let filmScroll = 1;

    function measure() {
      const rect = film!.getBoundingClientRect();
      filmTop = rect.top + window.scrollY;
      filmScroll = Math.max(1, film!.offsetHeight - window.innerHeight);
      cw = canvas!.clientWidth;
      ch = canvas!.clientHeight;
      dpr = Math.min(window.devicePixelRatio || 1, 1.75);
      canvas!.width = Math.round(cw * dpr);
      canvas!.height = Math.round(ch * dpr);
      const nextMode: Mode = cw / Math.max(ch, 1) < 0.9 ? "port" : "land";
      if (nextMode !== mode || !sets[nextMode].started) {
        mode = nextMode;
        startLoading(mode);
      }
      needsDraw = true;
    }

    // Where the picture sits on screen for a given scroll position.
    function pictureRect(units: number) {
      if (mode === "port") {
        // Phones: the square film fills the top of the screen, cropped at
        // the sides, then pulls back and centres for the wordmark ring so
        // the logo is never cut.
        const toBig = smoothstep(0.3, 1.3, units);
        const toEnd = smoothstep(6.4, 7.2, units);
        const hero = Math.min(cw * 1.08, ch * 0.58);
        const big = Math.min(cw * 1.45, ch * 0.74);
        const fit = Math.min(cw, ch * 0.6);
        const mid = hero + (big - hero) * toBig;
        const dw = mid + (fit - mid) * toEnd;
        const top = Math.max(ch * 0.05, 48);
        const centred = Math.max((ch - dw) / 2 - ch * 0.07, top);
        return { dx: (cw - dw) / 2, dy: top + (centred - top) * toEnd, dw, dh: dw };
      }
      const iw = 1440;
      const ih = 810;
      const cover = Math.max(cw / iw, ch / ih);
      // Hero framing: the cube sits right of centre to leave the left side
      // for the headline, then the picture eases back to a centred cover.
      const k = smoothstep(0.25, 1.4, units);
      const s = cover * (1.06 - 0.06 * k);
      const dw = iw * s;
      const dh = ih * s;
      const dxCentre = (cw - dw) / 2;
      const dxHero = Math.min(cw * 0.7 - (CUBE_FIT.centre[0] / 1920) * dw, cw * 0.2);
      return { dx: dxHero + (dxCentre - dxHero) * k, dy: (ch - dh) / 2, dw, dh };
    }

    function nearestLoaded(frames: (HTMLImageElement | null)[], i: number) {
      if (frames[i]) return frames[i];
      for (let d = 1; d < frames.length; d++) {
        if (frames[i - d]) return frames[i - d];
        if (frames[i + d]) return frames[i + d];
      }
      return null;
    }

    function draw(units: number, cubeMix: number) {
      const set = sets[mode];
      const { dx, dy, dw, dh } = pictureRect(units);
      ctx!.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx!.fillStyle = BG;
      ctx!.fillRect(0, 0, cw, ch);

      const f = frameAt(units) / (mode === "port" ? 2 : 1);
      const i0 = Math.min(Math.floor(f), set.frames.length - 1);
      const mix = f - i0;

      if (cubeMix > 0 && set.plate) {
        ctx!.globalAlpha = intro;
        ctx!.drawImage(set.plate, dx, dy, dw, dh);
      }
      const base = nearestLoaded(set.frames, i0);
      if (base) {
        ctx!.globalAlpha = 1 - cubeMix;
        ctx!.drawImage(base, dx, dy, dw, dh);
        const nextFrame = set.frames[i0 + 1];
        if (mix > 0.02 && nextFrame && set.frames[i0]) {
          ctx!.globalAlpha = mix * (1 - cubeMix);
          ctx!.drawImage(nextFrame, dx, dy, dw, dh);
        }
      }
      ctx!.globalAlpha = 1;

      // Soft edges where the picture meets the page ground.
      if (mode === "land" && dx > 0.5) {
        const g = ctx!.createLinearGradient(dx, 0, dx + dw * 0.2, 0);
        g.addColorStop(0, BG);
        g.addColorStop(1, "rgba(3,8,15,0)");
        ctx!.fillStyle = g;
        ctx!.fillRect(dx, 0, dw * 0.2, ch);
      }
      if (mode === "port") {
        const top = ctx!.createLinearGradient(0, dy, 0, dy + dh * 0.14);
        top.addColorStop(0, BG);
        top.addColorStop(1, "rgba(3,8,15,0)");
        ctx!.fillStyle = top;
        ctx!.fillRect(0, dy, cw, dh * 0.14);
        const bottom = ctx!.createLinearGradient(0, dy + dh * 0.6, 0, dy + dh);
        bottom.addColorStop(0, "rgba(3,8,15,0)");
        bottom.addColorStop(1, BG);
        ctx!.fillStyle = bottom;
        ctx!.fillRect(0, dy + dh * 0.6, cw, dh * 0.4 + 1);
      }

      // Outro: while the last frame holds, the picture sinks into the page
      // ground from the bottom up, so the stage leaves without a hard edge.
      const outro = smoothstep(TOTAL_UNITS - 0.6, TOTAL_UNITS, units);
      if (outro > 0) {
        ctx!.globalAlpha = outro * 0.72;
        ctx!.fillStyle = BG;
        ctx!.fillRect(0, 0, cw, ch);
        ctx!.globalAlpha = outro;
        const sink = ctx!.createLinearGradient(0, ch * 0.35, 0, ch);
        sink.addColorStop(0, "rgba(3,8,15,0)");
        sink.addColorStop(0.7, BG);
        sink.addColorStop(1, BG);
        ctx!.fillStyle = sink;
        ctx!.fillRect(0, ch * 0.35, cw, ch * 0.65 + 1);
        ctx!.globalAlpha = 1;
      }

      // The live cube follows the picture so the hand-over lines up.
      if (cubeMix > 0) {
        // Same camera as the film: source pixels to screen pixels.
        const cropX0 = mode === "port" ? MOBILE_CROP.x0 : 0;
        const k = dw / (mode === "port" ? MOBILE_CROP.w : 1920);
        const cx = dx + (CUBE_FIT.centre[0] - cropX0) * k;
        const cy = dy + CUBE_FIT.centre[1] * k;
        const px = dx + (CUBE_FIT.principal[0] - cropX0) * k - cx;
        const py = dy + CUBE_FIT.principal[1] * k - cy;
        cubeWrap!.style.setProperty("--edge", `${(CUBE_FIT.edge * k).toFixed(1)}px`);
        cubeWrap!.style.perspective = `${(CUBE_FIT.focal * k).toFixed(1)}px`;
        cubeWrap!.style.perspectiveOrigin = `${px.toFixed(1)}px ${py.toFixed(1)}px`;
        cubeWrap!.style.transform = `translate3d(${cx.toFixed(1)}px, ${cy.toFixed(1)}px, 0)`;
        placed = true;
      }
    }

    function updateText(units: number) {
      scenes.forEach((scene, index) => {
        const timing = SCENE_TIMING[index];
        let visible = 0;
        scene.lines.forEach((line, i) => {
          const inT = timing.enter
            ? easeOutQuart(clamp01((units - timing.enter[0] - i * 0.07) / (timing.enter[1] - timing.enter[0])))
            : 1;
          const outT = timing.exit
            ? easeInCubic(clamp01((units - timing.exit[0] - i * 0.04) / (timing.exit[1] - timing.exit[0])))
            : 0;
          const y = (1 - inT) * 110 - outT * 110;
          line.style.transform = `translate3d(0, ${y.toFixed(2)}%, 0)`;
          visible = Math.max(visible, inT * (1 - outT));
        });
        scene.fades.forEach((el, i) => {
          const lag = scene.lines.length * 0.07 + 0.05 + i * 0.05;
          const inT = timing.enter
            ? easeOutQuart(clamp01((units - timing.enter[0] - lag) / (timing.enter[1] - timing.enter[0])))
            : 1;
          const outT = timing.exit
            ? easeInCubic(clamp01((units - timing.exit[0]) / ((timing.exit[1] - timing.exit[0]) * 0.8)))
            : 0;
          el.style.opacity = (inT * (1 - outT)).toFixed(3);
          el.style.transform = `translate3d(0, ${((1 - inT) * 18 - outT * 10).toFixed(2)}px, 0)`;
        });
        scene.el.style.setProperty("--vis", visible.toFixed(3));
        const shown = visible > 0.001;
        if (shown !== scene.shown) {
          scene.shown = shown;
          scene.el.style.visibility = shown ? "visible" : "hidden";
        }
      });
    }

    // The loop: target units from the scroll position, eased toward it.
    let smooth = -1;
    let last = performance.now();
    let angle = 0;
    /** The pose the cube is settling into, fixed once scrolling starts. */
    let targetPose: number | null = null;
    let raf = 0;
    let running = true;
    const touch = window.matchMedia("(pointer: coarse)").matches;

    const target = () =>
      clamp01((window.scrollY - filmTop) / filmScroll) * TOTAL_UNITS;

    function tick(now: number) {
      raf = 0;
      if (!running || disposed) return;
      const dt = Math.min(64, now - last);
      last = now;

      const goal = target();
      if (smooth < 0) smooth = goal;
      const rate = touch ? 0.014 : 0.009;
      smooth += (goal - smooth) * (1 - Math.exp(-dt * rate));
      if (Math.abs(goal - smooth) < 0.0004) smooth = goal;

      // Cube: visible only near the top. It turns on its own until the
      // visitor scrolls, the same way the film's cube turns as it opens
      // (angle going down), then rolls forward into the film's pose, never
      // back. Its textures repeat every CUBE_PERIOD degrees, so the pose it
      // lands in looks exactly like frame 0, and only then does it fade into
      // the footage.
      const cubeMix = 1 - smoothstep(0.17, 0.36, smooth);
      if (introStart < 0 && placed && texturesReady && sets[mode].plate) {
        introStart = now;
      }
      intro = introStart < 0 ? 0 : smoothstep(0, 900, now - introStart);
      if (cubeMix > 0) {
        const settle = smoothstep(0, 0.2, smooth);
        if (settle > 0 && targetPose === null) {
          targetPose = CUBE_PERIOD * Math.floor(angle / CUBE_PERIOD);
        } else if (settle === 0) {
          targetPose = null;
        }
        if (settle < 1) {
          angle -= dt * 0.022 * (1 - settle);
          if (targetPose !== null) angle = Math.max(angle, targetPose);
        }
        const shown = targetPose === null ? angle : angle + (targetPose - angle) * settle;
        cube!.style.transform = `${CUBE_MATRIX} rotateY(${shown.toFixed(2)}deg)`;
        if (settle >= 1 && targetPose !== null) angle = targetPose;
        needsDraw = true;
      }
      const cubeAlpha = cubeMix * intro;
      cubeWrap!.style.opacity = cubeAlpha.toFixed(3);
      cubeWrap!.style.visibility = cubeAlpha > 0 ? "visible" : "hidden";

      if (needsDraw || smooth !== goal || cubeMix > 0) {
        draw(smooth, cubeMix);
        updateText(smooth);
        needsDraw = false;
      }
      raf = requestAnimationFrame(tick);
    }

    function wake() {
      if (!raf && running) {
        last = performance.now();
        raf = requestAnimationFrame(tick);
      }
    }

    const io = new IntersectionObserver(([entry]) => {
      running = entry.isIntersecting;
      if (running) {
        needsDraw = true;
        wake();
      }
    });
    io.observe(film);

    const onResize = () => {
      measure();
      wake();
    };
    const ro = new ResizeObserver(onResize);
    ro.observe(canvas);
    window.addEventListener("resize", onResize);

    measure();
    wake();

    return () => {
      disposed = true;
      if (raf) cancelAnimationFrame(raf);
      io.disconnect();
      ro.disconnect();
      window.removeEventListener("resize", onResize);
    };
  }, []);

  return (
    <section
      ref={filmRef}
      className={styles.film}
      style={{ ["--units" as string]: TOTAL_UNITS }}
      aria-label="How TraceMyAssets protects your artwork"
    >
      <div className={styles.stage}>
        <canvas ref={canvasRef} className={styles.canvas} aria-hidden />

        <div ref={cubeWrapRef} className={styles.cubeWrap} aria-hidden>
          <div ref={cubeRef} className={styles.cube}>
            <span className={`${styles.face} ${styles.front}`} />
            <span className={`${styles.face} ${styles.back}`} />
            <span className={`${styles.face} ${styles.right}`} />
            <span className={`${styles.face} ${styles.left}`} />
            <span className={`${styles.face} ${styles.top}`} />
            <span className={`${styles.face} ${styles.bottom}`} />
          </div>
        </div>

        {SCENES.map((scene, index) => {
          const Heading = index === 0 ? "h1" : "h2";
          return (
            <div
              key={index}
              data-scene={index}
              className={`${styles.scene} ${styles[`scene${index}`]}`}
            >
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                className={styles.still}
                src={`/media/film/d/${String(scene.still).padStart(3, "0")}.webp`}
                alt=""
                loading="lazy"
                width={1440}
                height={810}
              />
              <div className={styles.copy}>
                <Heading className={index === 0 ? styles.title : styles.heading}>
                  {scene.lines.map((line, i) => (
                    <span key={line} className={styles.mask}>
                      <span data-line className={styles.move}>
                        <span className={styles.enter} style={{ ["--i" as string]: i }}>
                          {line}
                        </span>
                      </span>
                    </span>
                  ))}
                </Heading>
                {scene.body && (
                  <p data-fade className={styles.body}>
                    <span className={styles.enter} style={{ ["--i" as string]: scene.lines.length }}>
                      {scene.body}
                    </span>
                  </p>
                )}
                {index === 0 && (
                  <div data-fade className={styles.actions}>
                    <span className={styles.enter} style={{ ["--i" as string]: scene.lines.length + 1 }}>
                      <AuthEntryButton mode="register" size="lg">
                        Protect your first artwork
                      </AuthEntryButton>
                      <a href="#how-it-works" className={styles.textLink}>
                        How it works
                      </a>
                    </span>
                  </div>
                )}
              </div>
            </div>
          );
        })}

        {/* Close: the film ends on the wordmark ring; the action sits under it. */}
        <div data-scene={5} className={`${styles.scene} ${styles.scene5}`}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            className={styles.still}
            src="/media/film/d/250.webp"
            alt=""
            loading="lazy"
            width={1440}
            height={810}
          />
          <div className={styles.copy}>
            <h2 className={styles.srOnly}>Make the invisible visible.</h2>
            <div data-fade className={styles.closeActions}>
              <AuthEntryButton mode="register" size="lg">
                Start free
              </AuthEntryButton>
              <p className={styles.closeNote}>3 artworks free. No credit card needed.</p>
            </div>
            {/* Keeps the line mask contract (one line) for the timeline. */}
            <span className={styles.mask} aria-hidden>
              <span data-line className={styles.move} />
            </span>
          </div>
        </div>
      </div>
    </section>
  );
}
