// Carte des quartiers : un cercle par quartier, cliquable pour le suivre (`selected` / `onToggle`).
// Administration : `onMapClick` + `draft` pour placer le centre et le rayon d'un quartier.
import { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import "./station-map.css";
import { addBaseTiles } from "../lib/tiles";

const NONE = [];
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

export default function QuartierMap({ quartiers = NONE, selected = NONE, onToggle, onMapClick, draft = null, className = "" }) {
  const el = useRef(null);
  const map = useRef(null);
  const layer = useRef(null);
  const handlers = useRef({});
  handlers.current = { onToggle, onMapClick };

  useEffect(() => {
    const m = L.map(el.current, { scrollWheelZoom: false }).setView([36.85, 10.27], 11);
    addBaseTiles(m);
    layer.current = L.layerGroup().addTo(m);
    m.on("click", (e) => handlers.current.onMapClick?.(e.latlng.lat, e.latlng.lng));
    map.current = m;
    if (quartiers.length) {
      const bounds = L.latLngBounds(quartiers.map((q) => L.latLng(q.lat, q.lng).toBounds(q.radius * 2)));
      m.fitBounds(bounds, { padding: [16, 16] });
    }
    const t = setTimeout(() => m.invalidateSize(), 500);
    return () => (clearTimeout(t), m.remove());
  }, []);

  useEffect(() => {
    const g = layer.current;
    g.clearLayers();
    for (const q of quartiers) {
      const on = selected.includes(q.id);
      const editing = draft && draft.id === q.id;
      if (editing) continue;
      const c = L.circle([q.lat, q.lng], {
        radius: q.radius,
        color: on ? "#0b2a23" : "#087a5b",
        weight: on ? 3 : 2,
        fillColor: on ? "#c8f169" : "#087a5b",
        fillOpacity: on ? 0.45 : 0.1,
        interactive: !!handlers.current.onToggle && !handlers.current.onMapClick,
      }).addTo(g);
      c.bindTooltip(`${on ? "✓ " : ""}${esc(q.name)}`, { permanent: true, direction: "center", className: `qt-label${on ? " qt-label--on" : ""}` });
      c.on("click", (e) => (L.DomEvent.stopPropagation(e), handlers.current.onToggle?.(q.id)));
    }
    if (draft?.lat != null) {
      L.circle([draft.lat, draft.lng], { radius: draft.radius, color: "#e0603a", weight: 3, dashArray: "6 6", fillColor: "#e0603a", fillOpacity: 0.15, interactive: false })
        .bindTooltip(esc(draft.name || "Nouveau quartier"), { permanent: true, direction: "center", className: "qt-label qt-label--draft" })
        .addTo(g);
    }
  }, [quartiers, selected, draft]);

  return (
    <div className={`st-map ${onMapClick ? "st-map--pick" : ""} ${className}`}>
      <div ref={el} className="size-full" role="application" aria-label="Carte des quartiers" />
    </div>
  );
}
