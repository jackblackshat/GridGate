"use client";

import { useState, useEffect, useMemo } from "react";
import {
  ComposableMap,
  Geographies,
  Geography,
  ZoomableGroup,
  Marker,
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

// State centers for labels (approximate)
const STATE_CENTERS: Record<string, [number, number]> = {
  AL: [-86.9, 32.8], AK: [-153, 64], AZ: [-111.9, 34.2], AR: [-92.4, 34.9],
  CA: [-119.4, 37.2], CO: [-105.5, 39], CT: [-72.7, 41.6], DE: [-75.5, 39],
  FL: [-81.5, 28.1], GA: [-83.5, 32.7], HI: [-155.5, 19.9], ID: [-114.7, 44.2],
  IL: [-89.4, 40], IN: [-86.1, 40], IA: [-93.2, 42], KS: [-98.4, 38.5],
  KY: [-84.9, 37.8], LA: [-91.9, 31], ME: [-69.4, 45.3], MD: [-76.6, 39.3],
  MA: [-71.5, 42.2], MI: [-84.5, 44.3], MN: [-94.6, 46.4], MS: [-89.7, 32.7],
  MO: [-91.8, 38.5], MT: [-110.4, 47], NE: [-99.9, 41.5], NV: [-116.6, 38.8],
  NH: [-71.6, 43.2], NJ: [-74.4, 40.1], NM: [-106, 34.5], NY: [-75.5, 43],
  NC: [-79.4, 35.6], ND: [-100.5, 47.4], OH: [-82.8, 40.4], OK: [-97.5, 35.6],
  OR: [-120.5, 44], PA: [-77.2, 41], RI: [-71.5, 41.7], SC: [-81, 34],
  SD: [-100.2, 44.4], TN: [-86.3, 35.9], TX: [-99.9, 31.5], UT: [-111.5, 39.3],
  VT: [-72.6, 44], VA: [-78.5, 37.5], WA: [-120.7, 47.4], WV: [-80.5, 38.9],
  WI: [-89.6, 44.6], WY: [-107.5, 43],
};

const US_STATES = new Set(Object.values(FIPS_TO_STATE));

interface RegionData {
  region: string;
  project_count: number;
  total_mw: number;
  avg_days: number | null;
}

interface ProjectPoint {
  id: number;
  name: string;
  power_mw: number;
  state: string;
  lat?: number;
  lon?: number;
}

interface GeoViewProps {
  metric?: "total_mw" | "project_count" | "avg_days";
  groupBy?: "state" | "market";
  onRegionClick?: (region: string) => void;
  selectedRegion?: string | null;
  showProjects?: boolean;
}

export function GeoView({
  metric = "total_mw",
  groupBy = "state",
  onRegionClick,
  selectedRegion,
  showProjects = true,
}: GeoViewProps) {
  const [data, setData] = useState<RegionData[]>([]);
  const [projects, setProjects] = useState<ProjectPoint[]>([]);
  const [loading, setLoading] = useState(true);
  const [tooltip, setTooltip] = useState<{
    content: string;
    x: number;
    y: number;
    visible: boolean;
  }>({ content: "", x: 0, y: 0, visible: false });
  const [zoom, setZoom] = useState(1);
  const [center, setCenter] = useState<[number, number]>([-96, 38]);

  useEffect(() => {
    setLoading(true);
    const endpoint = groupBy === "state"
      ? "http://localhost:8000/api/geo/states"
      : "http://localhost:8000/api/geo/iso-regions";

    fetch(endpoint)
      .then((res) => res.json())
      .then((json) => {
        const normalized = json.map((d: Record<string, unknown>) => ({
          region: (d.state || d.iso_market || d.market || d.region || "Unknown") as string,
          project_count: (d.project_count || 0) as number,
          total_mw: (d.total_mw || 0) as number,
          avg_days: d.avg_days as number | null,
        }));
        setData(normalized);
        setLoading(false);
      })
      .catch((err) => {
        console.error(err);
        setData([]);
        setLoading(false);
      });
  }, [groupBy]);

  // Fetch projects when a region is selected or zoom is high
  useEffect(() => {
    if (!showProjects) return;
    if (!selectedRegion && zoom < 2) {
      setProjects([]);
      return;
    }

    const params = selectedRegion
      ? `state=${encodeURIComponent(selectedRegion)}&limit=30`
      : "limit=100";

    fetch(`http://localhost:8000/api/geo/projects?${params}`)
      .then((res) => res.json())
      .then((json) => {
        setProjects(json.map((p: Record<string, unknown>) => ({
          id: p.id as number,
          name: p.name as string,
          power_mw: p.power_mw as number,
          state: p.state as string,
        })));
      })
      .catch(() => setProjects([]));
  }, [selectedRegion, zoom, showProjects]);

  const hasUSData = useMemo(() => {
    if (groupBy !== "state") return false;
    const usMatches = data.filter(d => US_STATES.has(d.region.toUpperCase()));
    return usMatches.length >= 1; // Show map with at least 1 US state
  }, [data, groupBy]);

  const dataByRegion = useMemo(() => {
    const map: Record<string, RegionData> = {};
    data.forEach((d) => {
      if (d.region) map[d.region.toUpperCase()] = d;
    });
    return map;
  }, [data]);

  const { colorScale, maxValue } = useMemo(() => {
    const values = data
      .map((d) => d[metric])
      .filter((v): v is number => v !== null && v !== undefined && v > 0);

    const max = Math.max(...values, 1);

    if (values.length === 0) return { colorScale: () => "#1e293b", maxValue: 0 };

    const scale = scaleQuantile<string>()
      .domain(values)
      .range([
        "#1e3a5f",
        "#1e4976",
        "#1e588d",
        "#2563eb",
        "#3b82f6",
        "#60a5fa",
        "#93c5fd",
        "#bfdbfe",
        "#dbeafe",
        "#eff6ff",
      ]);

    return { colorScale: scale, maxValue: max };
  }, [data, metric]);

  const formatValue = (value: number | null, m: string): string => {
    if (value === null || value === undefined) return "—";
    if (m === "total_mw") {
      if (value >= 1000) return `${(value / 1000).toFixed(1)}GW`;
      return `${value.toLocaleString()}MW`;
    }
    if (m === "project_count") return `${value}`;
    if (m === "avg_days") return `${Math.round(value)}d`;
    return value.toString();
  };

  const metricLabels: Record<string, string> = {
    total_mw: "Capacity",
    project_count: "Projects",
    avg_days: "Queue Days",
  };

  if (loading) {
    return (
      <div className="h-[400px] flex items-center justify-center bg-gradient-to-b from-navy to-navy-2 rounded-lg">
        <div className="text-cloud/60 text-sm flex items-center gap-2">
          <div className="w-4 h-4 border-2 border-cloud/30 border-t-cloud/80 rounded-full animate-spin" />
          Loading map data...
        </div>
      </div>
    );
  }

  if (data.length === 0) {
    return (
      <div className="h-[300px] flex flex-col items-center justify-center bg-gradient-to-b from-navy to-navy-2 rounded-lg text-center px-6">
        <div className="text-4xl mb-3 opacity-30">🗺️</div>
        <p className="text-cloud/60 text-sm mb-1">No geographic data available</p>
        <p className="text-cloud/40 text-xs">Import projects with state or market info to see the map</p>
      </div>
    );
  }

  // US Map View
  if (hasUSData && groupBy === "state") {
    return (
      <div className="relative bg-gradient-to-b from-[#0c1929] to-[#0f2744] rounded-lg overflow-hidden">
        {/* Legend */}
        <div className="absolute top-3 left-3 bg-navy-2/95 backdrop-blur-sm px-4 py-3 rounded-lg shadow-lg z-10 border border-white/5">
          <div className="text-[10px] uppercase tracking-wider text-cloud/50 mb-2">{metricLabels[metric]}</div>
          <div className="flex items-center gap-2">
            <span className="text-[10px] text-cloud/60">0</span>
            <div className="w-24 h-2.5 rounded-full overflow-hidden flex">
              {["#1e3a5f", "#1e588d", "#2563eb", "#60a5fa", "#93c5fd", "#dbeafe"].map((c, i) => (
                <div key={i} className="flex-1 h-full" style={{ backgroundColor: c }} />
              ))}
            </div>
            <span className="text-[10px] text-cloud/60">{formatValue(maxValue, metric)}</span>
          </div>
        </div>

        {/* Zoom Controls */}
        <div className="absolute top-3 right-3 flex flex-col gap-1 z-10">
          <button
            onClick={() => setZoom(z => Math.min(z * 1.5, 8))}
            className="w-8 h-8 bg-navy-2/95 hover:bg-navy-3 text-cloud rounded flex items-center justify-center text-lg transition-colors border border-white/5"
          >
            +
          </button>
          <button
            onClick={() => setZoom(z => Math.max(z / 1.5, 1))}
            className="w-8 h-8 bg-navy-2/95 hover:bg-navy-3 text-cloud rounded flex items-center justify-center text-lg transition-colors border border-white/5"
          >
            −
          </button>
          <button
            onClick={() => { setZoom(1); setCenter([-96, 38]); }}
            className="w-8 h-8 bg-navy-2/95 hover:bg-navy-3 text-cloud rounded flex items-center justify-center text-xs transition-colors border border-white/5"
            title="Reset view"
          >
            ⟲
          </button>
        </div>

        {/* Tooltip */}
        {tooltip.visible && (
          <div
            className="fixed bg-navy-2 border border-navy-3 px-4 py-3 rounded-lg shadow-xl z-50 pointer-events-none min-w-[140px]"
            style={{ left: tooltip.x + 15, top: tooltip.y - 15 }}
          >
            <div className="text-cloud font-medium text-sm mb-1.5">{tooltip.content.split('\n')[0]}</div>
            <div className="space-y-0.5 text-xs">
              {tooltip.content.split('\n').slice(1).map((line, i) => (
                <div key={i} className="text-cloud/70">{line}</div>
              ))}
            </div>
          </div>
        )}

        <ComposableMap
          projection="geoAlbersUsa"
          className="w-full h-[450px]"
          projectionConfig={{ scale: 1000 }}
        >
          <ZoomableGroup
            zoom={zoom}
            center={center}
            onMoveEnd={({ coordinates, zoom: z }) => {
              setCenter(coordinates as [number, number]);
              setZoom(z);
            }}
            minZoom={1}
            maxZoom={8}
          >
            <Geographies geography={GEO_URL}>
              {({ geographies }) =>
                geographies.map((geo) => {
                  const stateAbbr = FIPS_TO_STATE[geo.id];
                  const regionData = stateAbbr ? dataByRegion[stateAbbr] : null;
                  const value = regionData ? regionData[metric] : null;
                  const isSelected = selectedRegion?.toUpperCase() === stateAbbr;
                  const hasData = value !== null && value > 0;

                  return (
                    <Geography
                      key={geo.rsmKey}
                      geography={geo}
                      fill={hasData ? colorScale(value) : "#1e293b"}
                      stroke={isSelected ? "#a3e635" : "#334155"}
                      strokeWidth={isSelected ? 1.5 : 0.5}
                      style={{
                        default: {
                          outline: "none",
                          transition: "fill 0.2s ease-out",
                        },
                        hover: {
                          outline: "none",
                          fill: hasData ? "#fbbf24" : "#334155",
                          cursor: "pointer",
                        },
                        pressed: { outline: "none" },
                      }}
                      onMouseEnter={(evt) => {
                        const name = geo.properties.name;
                        const lines = [name];
                        if (regionData) {
                          lines.push(`${formatValue(regionData.total_mw, "total_mw")} capacity`);
                          lines.push(`${regionData.project_count} project${regionData.project_count !== 1 ? 's' : ''}`);
                        } else {
                          lines.push("No projects");
                        }
                        setTooltip({
                          content: lines.join('\n'),
                          x: evt.clientX,
                          y: evt.clientY,
                          visible: true,
                        });
                      }}
                      onMouseMove={(evt) => {
                        setTooltip(t => ({ ...t, x: evt.clientX, y: evt.clientY }));
                      }}
                      onMouseLeave={() => {
                        setTooltip(t => ({ ...t, visible: false }));
                      }}
                      onClick={() => {
                        if (stateAbbr && onRegionClick) {
                          onRegionClick(stateAbbr);
                        }
                      }}
                    />
                  );
                })
              }
            </Geographies>

            {/* State labels for states with data */}
            {zoom >= 1.5 && Object.entries(STATE_CENTERS).map(([abbr, coords]) => {
              const regionData = dataByRegion[abbr];
              if (!regionData) return null;

              return (
                <Marker key={abbr} coordinates={coords}>
                  <text
                    textAnchor="middle"
                    style={{
                      fontFamily: "system-ui",
                      fontSize: 10 / zoom,
                      fill: "#94a3b8",
                      fontWeight: 500,
                      pointerEvents: "none",
                    }}
                  >
                    {abbr}
                  </text>
                </Marker>
              );
            })}

            {/* Project markers when zoomed in or state selected */}
            {projects.length > 0 && projects.map((project, idx) => {
              const stateCenter = STATE_CENTERS[project.state?.toUpperCase()];
              if (!stateCenter) return null;

              // Spread projects around the state center using deterministic offset
              const angle = (idx * 137.5) * (Math.PI / 180); // Golden angle
              const radius = 0.5 + (idx % 5) * 0.3;
              const coords: [number, number] = [
                stateCenter[0] + Math.cos(angle) * radius,
                stateCenter[1] + Math.sin(angle) * radius * 0.7,
              ];

              // Size based on MW (clamped)
              const size = Math.max(3, Math.min(12, Math.sqrt(project.power_mw) / 3)) / zoom;

              return (
                <Marker key={project.id} coordinates={coords}>
                  <circle
                    r={size}
                    fill="#22c55e"
                    fillOpacity={0.8}
                    stroke="#166534"
                    strokeWidth={0.5 / zoom}
                    style={{ cursor: "pointer" }}
                    onMouseEnter={(evt) => {
                      setTooltip({
                        content: `${project.name}\n${project.power_mw.toLocaleString()} MW`,
                        x: evt.clientX,
                        y: evt.clientY,
                        visible: true,
                      });
                    }}
                    onMouseLeave={() => setTooltip(t => ({ ...t, visible: false }))}
                  />
                </Marker>
              );
            })}
          </ZoomableGroup>
        </ComposableMap>

        {/* Project marker legend */}
        {projects.length > 0 && (
          <div className="absolute bottom-14 left-3 bg-navy-2/95 backdrop-blur-sm px-3 py-2 rounded-lg border border-white/5 z-10">
            <div className="flex items-center gap-2 text-[10px] text-cloud/70">
              <div className="flex items-center gap-1">
                <div className="w-2 h-2 rounded-full bg-green-500" />
                <span>Projects ({projects.length})</span>
              </div>
              <span className="text-cloud/40">|</span>
              <span className="text-cloud/50">Size = MW capacity</span>
            </div>
          </div>
        )}

        {/* Quick Stats */}
        <div className="absolute bottom-3 left-3 right-3 flex gap-2 z-10">
          {data.slice(0, 4).map((d) => (
            <button
              key={d.region}
              onClick={() => {
                onRegionClick?.(d.region);
                // Zoom to state when clicked
                const stateCenter = STATE_CENTERS[d.region.toUpperCase()];
                if (stateCenter) {
                  setCenter(stateCenter);
                  setZoom(2.5);
                }
              }}
              className={`flex-1 bg-navy-2/90 backdrop-blur-sm px-3 py-2 rounded border transition-all ${
                selectedRegion === d.region
                  ? "border-lime bg-navy-3/90"
                  : "border-white/5 hover:border-white/20"
              }`}
            >
              <div className="text-[10px] text-cloud/50 uppercase tracking-wide">{d.region}</div>
              <div className="text-sm font-semibold text-cloud">{formatValue(d.total_mw, "total_mw")}</div>
            </button>
          ))}
        </div>
      </div>
    );
  }

  // Bar Chart Fallback
  const sortedData = [...data].sort((a, b) => (b[metric] || 0) - (a[metric] || 0)).slice(0, 12);
  const barMax = Math.max(...sortedData.map(d => d[metric] || 0), 1);

  return (
    <div className="bg-gradient-to-b from-[#0c1929] to-[#0f2744] rounded-lg p-4">
      <div className="flex justify-between items-center mb-4">
        <div className="text-xs text-cloud/50 uppercase tracking-wider">
          {groupBy === "market" ? "Markets" : "Regions"} by {metricLabels[metric]}
        </div>
        <div className="flex items-center gap-2 text-xs text-cloud/50">
          <div className="w-16 h-2 rounded-full overflow-hidden flex">
            {["#1e3a5f", "#2563eb", "#93c5fd", "#dbeafe"].map((c, i) => (
              <div key={i} className="flex-1 h-full" style={{ backgroundColor: c }} />
            ))}
          </div>
        </div>
      </div>

      <div className="space-y-2">
        {sortedData.map((d, idx) => {
          const value = d[metric] || 0;
          const pct = (value / barMax) * 100;
          const isSelected = selectedRegion === d.region;

          return (
            <button
              key={d.region}
              onClick={() => onRegionClick?.(d.region)}
              className={`w-full flex items-center gap-3 p-2 rounded-lg transition-all ${
                isSelected
                  ? "bg-navy-3 ring-1 ring-lime"
                  : "hover:bg-navy-2"
              }`}
            >
              <span className="text-xs text-cloud/40 w-5">{idx + 1}</span>
              <span className="text-sm font-medium text-cloud w-20 text-left truncate" title={d.region}>
                {d.region}
              </span>
              <div className="flex-1 h-6 bg-navy/50 rounded overflow-hidden">
                <div
                  className="h-full rounded transition-all duration-500 flex items-center justify-end pr-2"
                  style={{
                    width: `${Math.max(pct, 8)}%`,
                    backgroundColor: colorScale(value),
                  }}
                >
                  <span className="text-[10px] font-medium text-navy-2 drop-shadow">
                    {formatValue(value, metric)}
                  </span>
                </div>
              </div>
              <span className="text-xs text-cloud/50 w-16 text-right">
                {d.project_count} proj
              </span>
            </button>
          );
        })}
      </div>

      {data.length > 12 && (
        <p className="text-[10px] text-cloud/40 mt-3 text-center">
          Showing top 12 of {data.length} {groupBy === "market" ? "markets" : "regions"}
        </p>
      )}
    </div>
  );
}
