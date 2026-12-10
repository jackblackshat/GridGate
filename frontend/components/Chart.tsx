"use client";

import { useEffect, useRef, useState } from "react";

// Restrained chart palette: navy shades only, plus a muted brick for adverse values.
export const CHART = {
  navy: "#0b1a33",
  steel: "#4c6386",
  slate: "#9aa8bb",
  brick: "#9c3626",
};

type Trace = Record<string, unknown>;

export function Chart({
  data,
  layout,
  height = 260,
  animate = true,
}: {
  data: Trace[];
  layout?: Record<string, unknown>;
  height?: number;
  animate?: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const el = ref.current;
    import("plotly.js-basic-dist-min").then((mod) => {
      const Plotly = (mod as { default?: unknown }).default ?? mod;
      if (cancelled || !el) return;
      (Plotly as { react: (el: HTMLElement, d: Trace[], l: object, c: object) => void }).react(
        el,
        data,
        {
          height,
          margin: { l: 56, r: 12, t: 8, b: 32 },
          font: { family: "IBM Plex Sans, Arial, sans-serif", size: 11, color: "#0b1a33" },
          paper_bgcolor: "rgba(0,0,0,0)",
          plot_bgcolor: "rgba(0,0,0,0)",
          xaxis: { gridcolor: "#dde3eb", linecolor: "#ccd4df" },
          yaxis: { gridcolor: "#dde3eb", linecolor: "#ccd4df", zerolinecolor: "#9aa8bb" },
          legend: { orientation: "h", y: -0.18 },
          hoverlabel: {
            bgcolor: "#0b1a33",
            bordercolor: "#0b1a33",
            font: { color: "#f3f5f8", family: "IBM Plex Mono" },
          },
          // Smooth data transitions when values change
          transition: {
            duration: animate ? 400 : 0,
            easing: "cubic-out",
          },
          ...layout,
        },
        {
          displaylogo: false,
          responsive: true,
          modeBarButtonsToRemove: [
            "lasso2d",
            "select2d",
            "zoom2d",
            "pan2d",
            "zoomIn2d",
            "zoomOut2d",
            "autoScale2d",
          ],
        },
      );
      // Mark as loaded after first render for entrance animation
      if (!loaded) setLoaded(true);
    });
    return () => {
      cancelled = true;
    };
  }, [data, layout, height, animate, loaded]);

  return (
    <div
      ref={ref}
      style={{ height }}
      className={`transition-opacity duration-300 ease-out ${loaded ? "opacity-100" : "opacity-0"}`}
    />
  );
}
