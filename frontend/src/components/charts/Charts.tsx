/** Thin Recharts wrappers with the app's colours and typography. */
import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { formatShortDate } from "../../utils/format";

const AXIS = { fontSize: 12, fill: "#6B7688" };
const GRID = "#cbd5e1";
const TOOLTIP = { contentStyle: { borderRadius: 12, borderColor: "#e5e7eb", fontSize: 13, boxShadow: "0 10px 28px rgba(15,23,42,0.08)" } };

export function DonutChart({ data }: { data: { name: string; value: number; color: string }[] }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <PieChart>
        <Pie data={data} dataKey="value" nameKey="name" outerRadius="80%" label stroke="none">
          {data.map((d) => <Cell key={d.name} fill={d.color} />)}
        </Pie>
        <Tooltip {...TOOLTIP} />
        <Legend verticalAlign="bottom" iconType="circle" wrapperStyle={{ fontSize: 13 }} />
      </PieChart>
    </ResponsiveContainer>
  );
}

export function TrendChart({ data, color = "#2563eb", name }: { data: { date: string; count: number }[]; color?: string; name: string }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <LineChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
        <CartesianGrid stroke={GRID} strokeDasharray="3 3" />
        <XAxis dataKey="date" tickFormatter={formatShortDate} tick={AXIS} tickLine={false} axisLine={false} minTickGap={24} />
        <YAxis allowDecimals={false} tick={AXIS} tickLine={false} axisLine={false} />
        <Tooltip {...TOOLTIP} labelFormatter={(v: string) => formatShortDate(v)} />
        <Line type="monotone" dataKey="count" name={name} stroke={color} strokeWidth={3} dot={false} activeDot={{ r: 5 }} />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function CategoryBarChart({ data, name, horizontal = false }: {
  data: { label: string; count: number; color?: string }[]; name: string; horizontal?: boolean;
}) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={data} layout={horizontal ? "vertical" : "horizontal"} margin={{ top: 8, right: 8, bottom: 0, left: horizontal ? 8 : -16 }}>
        <CartesianGrid stroke={GRID} strokeDasharray="3 3" />
        {horizontal ? (
          <>
            <XAxis type="number" allowDecimals={false} tick={AXIS} tickLine={false} axisLine={false} />
            <YAxis type="category" dataKey="label" width={140} tick={AXIS} tickLine={false} axisLine={false} />
          </>
        ) : (
          <>
            <XAxis dataKey="label" tick={AXIS} tickLine={false} axisLine={false} interval={0} />
            <YAxis allowDecimals={false} tick={AXIS} tickLine={false} axisLine={false} />
          </>
        )}
        <Tooltip {...TOOLTIP} cursor={{ fill: "rgba(148,163,184,0.12)" }} />
        <Bar dataKey="count" name={name} radius={horizontal ? [0, 8, 8, 0] : [8, 8, 0, 0]} maxBarSize={40}>
          {data.map((d) => <Cell key={d.label} fill={d.color ?? "#2563eb"} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
