import { useCallback, useEffect, useState } from 'react';
import { Badge, Button, DataTable, Feedback, Modal, PageHeader, Pagination, ResourceState, format, items } from '../common/UI';
import { ActionForm, field } from '../forms/Form';
export const statusColumn = (name='status',label='Status') => [name,label,value => <Badge>{format(value)}</Badge>];
import { useResource } from '../../hooks/useResource';
import { multipart } from '../../services/api';
export function formatPayload(values) {
 return Object.values(values).some(value => value instanceof FileList) ?
   multipart(Object.fromEntries(Object.entries(values).map(([key,value]) => [key,value instanceof FileList ? Array.from(value) : value]))) : values;
}
export function Filters({definitions, onChange}) {
 return <form className="filters panel" onSubmit={event => {event.preventDefault(); onChange(Object.fromEntries(new FormData(event.currentTarget)));}} onReset={() => onChange({})}>
 {definitions.map(([name,label,type,options]) => <label key={name} className="field">{label}{options ? <select name={name}><option value="">All</option>{options.map(value => <option key={value}>{value}</option>)}</select> : <input name={name} type={type || 'text'} />}</label>)}
 <div className="actions"><Button type="submit">Apply filters</Button><Button type="reset" variant="outline">Clear</Button></div></form>;
}
export function RecordDetails({record,fields}) {
 return <dl className="details">{fields.map(([key,label,render]) => <div key={key}><dt>{label}</dt><dd>{render ? render(record[key],record) : format(record[key])}</dd></div>)}</dl>;
}
export function Collection({title,description,service,columns,detailFields=columns,actions=[],filters=[['search','Search','search']],createFields,createLabel='Add record',canCreate=true,editFields,extraDetails,staticParams,toolbar}) {
 const [filter,setFilter] = useState({});
 const [page,setPage] = useState(1);
 const [dialog,setDialog] = useState();
 const load = useCallback(signal => service.list({...staticParams,...filter,page},signal),[service,filter,page,staticParams]);
 const state = useResource(load,JSON.stringify([filter,page,staticParams]));
 const {reload} = state;
 useEffect(() => service.subscribeToList?.(reload),[service,reload]);
 const change = values => {setPage(1);setFilter(values);};
 const close = () => setDialog(null);
 const changed = () => {close();state.reload();};
 return <div className="stack"><PageHeader title={title} actions={createFields && canCreate && <Button onClick={() => setDialog({type:'create'})}>{createLabel}</Button>}>{description}</PageHeader>
 {toolbar?.(state)}
 {filters.length > 0 && <Filters definitions={filters} onChange={change} />}
 <ResourceState state={state}>{data => <><DataTable columns={columns} rows={items(data)} actions={row => <div className="actions"><Button variant="outline" onClick={() => setDialog({type:'view',row})}>View</Button>
 {editFields && row.permissions?.includes('edit') && <Button variant="outline" onClick={() => setDialog({type:'edit',row})}>Edit</Button>}
 {actions.filter(action => row.permissions?.includes(action.key) && (!action.allowed || action.allowed(row))).map(action => <Button variant="outline" key={action.key} onClick={() => setDialog({type:'action',row,action})}>{action.label}</Button>)}</div>} /><Pagination page={page} pages={data.totalPages} onChange={setPage} /></>}</ResourceState>
 {dialog?.type === 'view' && <Modal title={title + ' details'} onClose={close}><Detail service={service} row={dialog.row} fields={detailFields} extra={extraDetails} /></Modal>}
 {dialog?.type === 'create' && <Modal title={createLabel} onClose={close}><ActionForm fields={createFields} submit={values => service.create(formatPayload(values))} onSuccess={changed} label={createLabel} /></Modal>}
 {dialog?.type === 'edit' && <Modal title={'Edit ' + title.toLowerCase()} onClose={close}><ActionForm fields={editFields} initial={dialog.row} submit={values => service.update(dialog.row.id,formatPayload(values))} onSuccess={changed} /></Modal>}
 {dialog?.type === 'action' && <Modal title={dialog.action.label} onClose={close}><p>Confirm this action for the selected record.</p><ActionForm fields={dialog.action.fields || []} label={dialog.action.label} submit={values => dialog.action.run ? dialog.action.run(dialog.row,formatPayload(values)) : service.action(dialog.row.id,dialog.action.key,formatPayload(values))} onSuccess={changed} /></Modal>}
 </div>;
}
export function Detail({service,row,fields,extra}) {
 const load = useCallback(signal => service.detail(row.id,signal),[service,row.id]);
 const state = useResource(load,String(row.id));
 return <ResourceState state={state}>{record => <><RecordDetails record={record} fields={fields} />{extra?.(record)}</>}</ResourceState>;
}
export const reason = field('reason','Reason','textarea',{required:true});
export function BusyAction({onAction,children}) {
 const [state,setState] = useState({});
 return <><Button variant="outline" disabled={state.busy} onClick={async () => {setState({busy:true});try {await onAction();setState({});} catch(error) {setState({error});}}}>{state.busy ? 'Working…' : children}</Button>{state.error && <Feedback kind="error" title="Action unavailable">{state.error.message}</Feedback>}</>;
}
