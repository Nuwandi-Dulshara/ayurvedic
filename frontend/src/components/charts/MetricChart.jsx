import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { DataTable, Feedback } from '../common/UI';
export function MetricChart({title,data,trend=false}) {
 const points = Array.isArray(data) ? data.filter(point => typeof point.value === 'number' && Number.isFinite(point.value)) : [];
 if (!points.length) return <section className="panel stack"><h2>{title}</h2><Feedback title="No data">This chart requires results from the service.</Feedback></section>;
 const Chart = trend ? LineChart : BarChart;
 return <section className="panel stack chart-panel"><h2>{title}</h2><div className="chart" aria-hidden="true"><ResponsiveContainer width="100%" height={230}><Chart data={points} margin={{top:8,right:12,bottom:12,left:4}}><CartesianGrid stroke="#DCE5DF" vertical={false} /><XAxis dataKey="label" /><YAxis width={42} /><Tooltip />{trend ? <Line dataKey="value" stroke="#246B45" strokeWidth={2} /> : <Bar dataKey="value" fill="#246B45" />}</Chart></ResponsiveContainer></div><details><summary>View chart data</summary><DataTable columns={[[ 'label','Label'],['value','Value']]} rows={points} /></details></section>;
}