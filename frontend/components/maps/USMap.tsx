"use client";

import { useState, useEffect, useMemo } from "react";
import {
  ComposableMap,
  Geographies,
  Geography,
  ZoomableGroup,
} from "react-simple-maps";
import { scaleQuantile } from "d3-scale";

const GEO_URL = "/geo/us-states-10m.json";

// State FIPS to abbreviation mapping
const FIPS_TO_STATE: Record<string, string> = {
  "01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA",
  "08": "CO", "09": "CT", "10": "DE", "11": "DC", "12": "FL",
  "13": "GA", "15": "HI", "16": "ID", "17": "IL", "18": "IN",
  "19": "IA", "20": "KS", "21": "KY", "22": "LA", "23": "ME",
  "24": "MD", "25": "MA", "26": "MI", "27": "MN", "28": "MS",
  "29": "MO", "30": "MT", "31": "NE", "32": "NV", "33": "NH",
  "34": "NJ", "35": "NM", "36": "NY", "37": "NC", "38": "ND",
  "39": "OH", "40": "OK", "41": "OR", "42": "PA", "44": "RI",
  "45": "SC", "46": "SD", "47": "TN", "48": "TX", "49": "UT",
  "50": "VT", "51": "VA", "53": "WA", "54": "WV", "55": "WI",
  "56": "WY",
};

interface StateData {
  state: string;
  project_count: number;
  total_mw: number;
  avg_days: number | null;
}

interface USMapProps {
  metric?: "total_mw" | "project_count" | "avg_days";
  onStateClick?: (state: string) => void;
  selectedState?: string | null;
}

export function USMap({ metric = "total_mw", onStateClick, selectedState }: USMapProps) {
  const [stateData, setStateData] = useState<StateData[]>([]);
  const [tooltipContent, setTooltipContent] = useState<string>("");
  const [tooltipPosition, setTooltipPosition] = useState({ x: 0, y: 0 });

  useEffect(() => {
    fetch("http://localhost:8000/api/geo/states")
      .then((res) => res.json())
      .then(setStateData)
      .catch(console.error);
  }, []);

  const dataByState = useMemo(() => {
    const map: Record<string, StateData> = {};
    stateData.forEach((d) => {
      if (d.state) map[d.state] = d;
    });
    return map;
  }, [stateData]);

  const colorScale = useMemo(() => {
    const values = stateData
      .map((d) => d[metric])
      .filter((v): v is number => v !== null && v !== undefined);

    if (values.length === 0) return () => "#1a2744";

    return scaleQuantile<string>()
      .domain(values)
      .range([
        "#1a2744",
        "#1e3a5f",
        "#234d7a",
        "#286095",
        "#2d73b0",
        "#3186cb",
        "#4a9ed8",
        "#6eb5e5",
        "#92ccf2",
        "#b6e3ff",
      ]);
  }, [stateData, metric]);

  const formatValue = (value: number | null, m: string) => {
    if (value === null || value === undefined) return "N/A";
    if (m === "total_mw") return `${value.toLocaleString()} MW`;
    if (m === "project_count") return `${value} projects`;
    if (m === "avg_days") return `${Math.round(value)} days avg`;
    return value.toString();
  };

  const metricLabel = {
    total_mw: "Queue Capacity",
    project_count: "Project Count",
    avg_days: "Avg Queue Time",
  }[metric];

  return (
    <div className="relative">
      <div className="absolute top-2 left-2 bg-navy-2/90 backdrop-blur px-3 py-2 rounded text-xs text-cloud z-10">
        <div className="font-medium mb-1">{metricLabel}</div>
        <div className="flex items-center gap-1">
          <div className="w-16 h-2 rounded" style={{
            background: "linear-gradient(to right, #1a2744, #3186cb, #b6e3ff)"
          }} />
          <span className="text-cloud/60">Low → High</span>
        </div>
      </div>

      {tooltipContent && (
        <div
          className="absolute bg-navy-2 border border-navy-3 px-3 py-2 rounded shadow-lg text-xs text-cloud z-20 pointer-events-none"
          style={{ left: tooltipPosition.x + 10, top: tooltipPosition.y - 10 }}
        >
          {tooltipContent}
        </div>
      )}

      <ComposableMap
        projection="geoAlbersUsa"
        className="w-full h-[400px]"
        projectionConfig={{ scale: 1000 }}
      >
        <ZoomableGroup>
          <Geographies geography={GEO_URL}>
            {({ geographies }) =>
              geographies.map((geo) => {
                const stateAbbr = FIPS_TO_STATE[geo.id];
                const data = stateAbbr ? dataByState[stateAbbr] : null;
                const value = data ? data[metric] : null;
                const isSelected = selectedState === stateAbbr;

                return (
                  <Geography
                    key={geo.rsmKey}
                    geography={geo}
                    fill={value !== null ? colorScale(value) : "#1a2744"}
                    stroke={isSelected ? "#a3e635" : "#0f172a"}
                    strokeWidth={isSelected ? 2 : 0.5}
                    style={{
                      default: { outline: "none" },
                      hover: { outline: "none", fill: "#4a9ed8", cursor: "pointer" },
                      pressed: { outline: "none" },
                    }}
                    onMouseEnter={(evt) => {
                      const name = geo.properties.name;
                      const info = data
                        ? `${name}\n${formatValue(data.total_mw, "total_mw")}\n${data.project_count} projects`
                        : `${name}\nNo data`;
                      setTooltipContent(info);
                      setTooltipPosition({ x: evt.clientX, y: evt.clientY });
                    }}
                    onMouseMove={(evt) => {
                      setTooltipPosition({ x: evt.clientX, y: evt.clientY });
                    }}
                    onMouseLeave={() => {
                      setTooltipContent("");
                    }}
                    onClick={() => {
                      if (stateAbbr && onStateClick) {
                        onStateClick(stateAbbr);
                      }
                    }}
                  />
                );
              })
            }
          </Geographies>
        </ZoomableGroup>
      </ComposableMap>
    </div>
  );
}
