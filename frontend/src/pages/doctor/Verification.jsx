import { ActionForm, field } from '../../components/forms/Form';
import { Badge, Button, DataTable, Feedback, PageHeader, ResourceState, format, items } from '../../components/common/UI';
import { useResource } from '../../hooks/useResource';
import { multipart, saveFile } from '../../services/api';
import { verificationService } from '../../services/verificationService';
import { useState } from 'react';
export function Documents({documents}) {
 const [error,setError] = useState();
 return <><DataTable columns={[[ 'name','Document'],['status','Status'],['submittedAt','Submitted']]} rows={documents} actions={row => <Button variant="outline" onClick={async () => {setError(null);try {saveFile(await verificationService.document(row.id), row.name || 'verification-document');} catch (problem) {setError(problem);}}}>Download</Button>} />{error && <Feedback kind="error" title="Download unavailable">{error.message}</Feedback>}</>;
}
export function Verification() {
 const state = useResource(verificationService.status);
 return <><PageHeader title="Doctor verification" /><ResourceState state={state}>{data => <div className="stack"><section className="panel stack"><h2>Current verification status</h2><Badge>{data.status}</Badge><dl className="details">{[['doctorId','Doctor ID'],['submittedAt','Submitted'],['requirements','Requirements'],['feedback','Administrator feedback'],['requiredAdditionalDocuments','Additional documents required']].map(([key,label]) => <div key={key}><dt>{label}</dt><dd>{format(data[key])}</dd></div>)}</dl></section><section className="panel stack"><h2>Submitted documents</h2><Documents documents={items(data.documents)} /></section>
 {data.permissions?.includes('resubmit') && <section className="panel"><h2>Resubmit verification documents</h2><ActionForm fields={[field('documents','Documents','file',{required:true,multiple:true,accept:data.uploadPolicy?.mimeTypes?.join(','),validate:files => Boolean(data.uploadPolicy?.mimeTypes?.length && Number.isFinite(data.uploadPolicy?.maxBytes)) && Array.from(files || []).every(file => data.uploadPolicy.mimeTypes.includes(file.type) && file.size <= data.uploadPolicy.maxBytes) || 'The files must match the service upload requirements.'})]} label="Submit documents" submit={data => verificationService.resubmit(multipart({documents:Array.from(data.documents)}))} onSuccess={state.reload} /></section>}
 <section className="panel stack"><h2>Verification history</h2><DataTable columns={[[ 'status','Status'],['date','Date'],['reason','Reason']]} rows={items(data.history)} /></section></div>}</ResourceState></>;
}
