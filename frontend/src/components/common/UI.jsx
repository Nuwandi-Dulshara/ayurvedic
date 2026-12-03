import { useEffect, useId, useRef } from 'react';
import { Link } from 'react-router-dom';
export const Button = ({ to, variant = 'primary', className = '', children, ...props }) => to ?
  <Link className={'button ' + variant + ' ' + className} to={to} {...props}>{children}</Link> :
  <button className={'button ' + variant + ' ' + className} type="button" {...props}>{children}</button>;
export function PageHeader({ title, children, actions }) {
  return <header className="page-heading"><div><h1>{title}</h1>{children && <p>{children}</p>}</div>{actions}</header>;
}
export function Feedback({ kind = 'info', title, children, action }) {
  return <section className={'feedback ' + kind} role={kind === 'error' ? 'alert' : 'status'}><strong>{title}</strong>{children && <p>{children}</p>}{action}</section>;
}
export function ResourceState({ state, children, empty = 'There are no records to display.' }) {
  if (state.loading) return <Feedback title="Loading"><progress aria-label="Loading" /></Feedback>;
  if (state.error) return <Feedback kind="error" title={state.error.status === 503 ? 'Service unavailable' : 'Unable to load data'} action={<Button variant="outline" onClick={state.reload}>Retry</Button>}>{state.error.message}</Feedback>;
  if (state.data == null) return <Feedback title="No records">{empty}</Feedback>;
  return children(state.data);
}
export const Badge = ({ children }) => <span className="badge">{children || 'Not provided'}</span>;
export function Tabs({ options, value, onChange }) {
  return <div className="tabs" aria-label="View options">{options.map(option => <button key={option} type="button" aria-pressed={value === option} onClick={() => onChange(option)}>{option}</button>)}</div>;
}
export function Modal({ title, children, onClose }) {
  const ref = useRef(null);
  const label = useId();
  useEffect(() => { const dialog = ref.current; dialog.showModal(); return () => { if (dialog.open) dialog.close(); }; }, []);
  return <dialog ref={ref} aria-labelledby={label} onCancel={event => { event.preventDefault(); onClose(); }}><header className="bar"><h2 id={label}>{title}</h2><Button variant="outline" onClick={onClose}>Close</Button></header>{children}</dialog>;
}
export function DataTable({ columns, rows, actions }) {
  if (!rows?.length) return <Feedback title="No records">There are no matching records.</Feedback>;
  return <div className="table-scroll" tabIndex="0" role="region" aria-label="Scrollable data table"><table><thead><tr>{columns.map(([key, label]) => <th key={key} scope="col">{label}</th>)}{actions && <th scope="col">Actions</th>}</tr></thead><tbody>{rows.map((row, index) => <tr key={row.id ?? index}>{columns.map(([key, , render]) => <td key={key}>{render ? render(row[key], row) : format(row[key])}</td>)}{actions && <td>{actions(row)}</td>}</tr>)}</tbody></table></div>;
}
export function format(value) {
  if (value == null || value === '') return '—';
  if (Array.isArray(value)) return value.map(format).join(', ');
  if (typeof value === 'object') return 'See details';
  return typeof value === 'boolean' ? value ? 'Yes' : 'No' : String(value);
}
export function Pagination({ page, pages, onChange }) {
  if (!(pages > 1)) return null;
  return <nav className="bar pagination" aria-label="Pagination"><Button variant="outline" disabled={page <= 1} onClick={() => onChange(page - 1)}>Previous</Button><span>Page {page} of {pages}</span><Button variant="outline" disabled={page >= pages} onClick={() => onChange(page + 1)}>Next</Button></nav>;
}
export const Breadcrumb = ({ home, title }) => <nav aria-label="Breadcrumb" className="breadcrumb"><Link to={home}>Dashboard</Link><span aria-hidden="true"> / </span><span aria-current="page">{title}</span></nav>;
export const SummaryCard = ({ label, value }) => <article className="summary"><p>{label}</p><strong>{format(value)}</strong></article>;
export const items = data => Array.isArray(data) ? data : Array.isArray(data?.items) ? data.items : [];
