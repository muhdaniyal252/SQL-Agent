import React, { useMemo } from "react";
import createPlotlyComponent from "react-plotly.js/factory";
import Plotly from "plotly.js-dist-min";

// Use the prebuilt dist bundle so Vite doesn't need special webpack config.
const Plot = createPlotlyComponent(Plotly);

// Trace fields that may carry a RESULT COLUMN NAME (string) which we resolve to
// the actual array of values from the query result.
const COLUMN_REF_FIELDS = ["x", "y", "z", "values", "labels", "text", "r", "theta"];

// Dark-theme defaults merged into whatever layout the LLM proposes.
const DARK_LAYOUT = {
  autosize: true,
  paper_bgcolor: "#151a22",
  plot_bgcolor: "#11151c",
  font: { color: "#e6e9ef" },
  colorway: ["#6ea8fe", "#63e6be", "#ffd43b", "#ff8787", "#b197fc", "#74c0fc", "#ffa94d"],
  margin: { t: 48, r: 24, b: 48, l: 56 },
  legend: { orientation: "h", y: -0.2 },
};

function buildFigure(chart, data) {
  const { columns, rows } = data;
  const colIndex = {};
  columns.forEach((c, i) => (colIndex[c] = i));
  const columnArray = (name) => rows.map((r) => r[colIndex[name]]);

  const traces = (chart.traces || []).map((t) => {
    const trace = { ...t };
    for (const field of COLUMN_REF_FIELDS) {
      // Resolve a column-name reference to its array; leave inline arrays as-is.
      if (typeof trace[field] === "string" && colIndex[trace[field]] !== undefined) {
        trace[field] = columnArray(trace[field]);
      }
    }
    return trace;
  });

  // Accept the LLM's flat axis-title hints and fold them into Plotly's nested form.
  const layoutIn = { ...(chart.layout || {}) };
  const xTitle = layoutIn.xaxis_title;
  const yTitle = layoutIn.yaxis_title;
  delete layoutIn.xaxis_title;
  delete layoutIn.yaxis_title;

  const layout = { ...DARK_LAYOUT, ...layoutIn };
  if (xTitle) layout.xaxis = { ...(layout.xaxis || {}), title: { text: xTitle } };
  if (yTitle) layout.yaxis = { ...(layout.yaxis || {}), title: { text: yTitle } };

  return { traces, layout };
}

export default function ChartVisualization({ chart, data }) {
  const figure = useMemo(() => {
    if (!chart || !chart.traces?.length || !data?.rows?.length) return null;
    try {
      return buildFigure(chart, data);
    } catch (e) {
      console.error("Failed to build Plotly figure:", e);
      return null;
    }
  }, [chart, data]);

  if (!figure) {
    return <div className="chart-empty">No chart recommended for this result.</div>;
  }

  return (
    <div className="chart-wrap">
      <Plot
        data={figure.traces}
        layout={figure.layout}
        config={{ responsive: true, displaylogo: false, displayModeBar: true }}
        style={{ width: "100%", height: "420px" }}
        useResizeHandler
      />
    </div>
  );
}
