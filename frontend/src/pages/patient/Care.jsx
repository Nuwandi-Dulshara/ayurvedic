import { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ActionForm, field } from '../../components/forms/Form';
import { Button, Feedback, PageHeader, ResourceState, Tabs, format, items } from '../../components/common/UI';
import { BusyAction, Collection, formatPayload, reason, statusColumn } from '../../components/tables/Collection';
import { useResource } from '../../hooks/useResource';
import { consultationService } from '../../services/consultationService';
import { appointmentService } from '../../services/appointmentService';
import { medicalRecordService } from '../../services/medicalRecordService';
import { notificationService } from '../../services/notificationService';
import { messageService } from '../../services/messageService';
import { doctorService } from '../../services/doctorService';
import { safeExternalUrl, saveFile } from '../../services/api';
export const required = (name,label,type='text',more={}) => field(name,label,type,{required:true,...more});
export const consultationType = required('consultationType','Consultation Type','select',{options:['Physical','Online']});
const dateField = required('date','Appointment Date','date');
const timeField = required('time','Appointment Time','time');
const requestFields = [field('predictionReference','Optional Prediction Reference'),required('reason','Reason for Consultation','textarea'),field('symptomSummary','Patient-Approved Symptom Summary','textarea'),field('preferredDate','Preferred Appointment Date','date'),consultationType,field('healthRecordConsent','I consent to sharing the health information entered here with the selected doctor','checkbox',{validate:(value,values) => !(values.symptomSummary?.trim() || values.predictionReference?.trim()) || value || 'Give consent or remove the health information.'})];
export function RequestConsultation() {
 const [query] = useSearchParams();
 const doctorId = query.get('doctorId');
 const load = useCallback(signal => doctorId ? doctorService.publicProfile(doctorId,signal) : Promise.resolve(null),[doctorId]);
 const state = useResource(load,doctorId || '');
 return <div className="stack"><PageHeader title="Request a consultation" />{!doctorId ? <><Feedback title="Select a doctor">Choose a verified doctor before submitting a request.</Feedback><Button to="/patient/doctors">Find a doctor</Button></> : <ResourceState state={state}>{doctor => doctor.verified !== true && doctor.verificationStatus !== 'approved' ? <Feedback title="Doctor unavailable">Only verified doctors can receive consultation requests.</Feedback> : <section className="panel stack"><h2>Selected doctor</h2><p>{doctor.fullName}</p><p>Your reason for the visit and appointment preferences will be sent to this doctor. A symptom summary or prediction reference is included only with your consent.</p><ActionForm label="Submit Request" fields={requestFields} submit={values => consultationService.create({...values,doctorId})}><Button variant="outline" to="/patient/doctors">Cancel</Button></ActionForm></section>}</ResourceState>}</div>;
}
const consultationStatus = ['Pending','Accepted','Declined','Cancelled','Completed'];
const patientConsultColumns = [['id','Request ID'],['doctorName','Doctor Name'],['requestedAt','Request Date'],['preferredDate','Preferred Date'],['consultationType','Consultation Type'],statusColumn()];
const doctorConsultColumns = [['id','Request ID'],['patientId','Patient ID'],['patientName','Patient Name'],['reason','Consultation Reason'],['requestedAt','Request Date'],['consultationType','Consultation Type'],statusColumn()];
const patientConsultActions = [{key:'cancel',label:'Cancel request',allowed:row => ['pending','accepted'].includes(String(row.status).toLowerCase())}];
const doctorConsultActions = [{key:'accept',label:'Accept',allowed:row => String(row.status).toLowerCase() === 'pending'},{key:'decline',label:'Decline',fields:[reason],allowed:row => String(row.status).toLowerCase() === 'pending'}];
const consultationFilters = [['search','Search','search'],['status','Status','text',consultationStatus]];
export function Consultations({doctor=false}) {
 return <Collection title="Consultation requests" service={consultationService} columns={doctor ? doctorConsultColumns : patientConsultColumns} filters={consultationFilters} actions={doctor ? doctorConsultActions : patientConsultActions} toolbar={() => !doctor && <Button to="/patient/consultations/new" variant="outline">Request consultation</Button>} detailFields={[...(doctor ? doctorConsultColumns : patientConsultColumns),['symptomSummary','Shared Symptom Summary'],['predictionReference','Shared Prediction Reference']]} />;
}
const appointmentStatus = ['Requested','Confirmed','Rescheduled','Cancelled','Completed'];
export function Schedule({records, label='Appointments'}) {
 const [month,setMonth] = useState(() => new Date().toISOString().slice(0,7));
 const [year, monthNumber] = month.split('-').map(Number);
 const days = month ? new Date(year,monthNumber,0).getDate() : 0;
 const offset = month ? (new Date(year,monthNumber-1,1).getDay() + 6) % 7 : 0;
 const dates = Array.from({length:days},(_,index) => month + '-' + String(index+1).padStart(2,'0'));
 return <section className="stack"><h2>{label} calendar</h2><label className="field">Calendar month<input type="month" value={month} onChange={event => setMonth(event.target.value)} /></label>
 <div className="calendar">{['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map(day => <strong key={day} className="calendar-day">{day}</strong>)}{Array.from({length:offset},(_,index) => <span key={index} aria-hidden="true" />)}{dates.map(date => <article key={date}><time dateTime={date}>{Number(date.slice(-2))}</time>{records.filter(row => row.date?.slice(0,10) === date).map(row => <p key={row.id}>{format(row.time || row.startTime)} {format(row.doctorName || row.patientName || row.consultationType)}</p>)}</article>)}</div></section>;
}
export function Appointments({doctor=false}) {
 const [view,setView] = useState('Upcoming Appointments');
 const [mode,setMode] = useState('List View');
 const [range,setRange] = useState({view:'upcoming'});
 const changeView = value => {setView(value);setRange({view:value === 'Upcoming Appointments' ? 'upcoming' : 'history'});};
 const load = useCallback(signal => appointmentService.list(range,signal),[range]);
 const state = useResource(load,view);
 const columns = [['id','Appointment ID'],[doctor?'patientName':'doctorName',doctor?'Patient Name':'Doctor Name'],['date','Appointment Date'],['time','Appointment Time'],['consultationType','Consultation Type'],statusColumn()];
 const actions = [{key:'confirm',label:'Confirm Appointment',fields:doctor ? [field('meetingUrl','Approved meeting link (online only)','url')] : []},{key:'reschedule',label:'Reschedule',fields:[dateField,timeField]},{key:'cancel',label:'Cancel',fields:[reason]},...(doctor ? [{key:'complete',label:'Mark Completed'}] : [])];
 const meeting = value => safeExternalUrl(value) ? <a href={safeExternalUrl(value)} target="_blank" rel="noreferrer">Open approved meeting link</a> : '—';
 return <div className="stack"><div className="bar"><Tabs options={['Upcoming Appointments','Appointment History']} value={view} onChange={changeView} /><Tabs options={['List View','Calendar View']} value={mode} onChange={setMode} /></div>
 {mode === 'Calendar View' ? <><PageHeader title="Appointments" /><ResourceState state={state}>{data => <Schedule records={items(data)} />}</ResourceState></> :
 <Collection title="Appointments" service={appointmentService} staticParams={range} columns={columns} filters={[[ 'status','Status','text',appointmentStatus]]}
 actions={actions} detailFields={[...columns,['clinicAddress','Clinic address'],['meetingUrl','Approved meeting link',meeting]]}
 createFields={[required('consultationId','Accepted Consultation Reference'),dateField,timeField,consultationType,field('notes','Additional Notes','textarea')]} createLabel="Request Appointment" />}</div>;
}
export function Messages() {
 const [active,setActive] = useState();
 const [search,setSearch] = useState('');
 const list = useCallback(signal => messageService.list({search},signal),[search]);
 const inbox = useResource(list,search);
 const load = useCallback(signal => active ? messageService.detail(active,signal) : Promise.resolve(null),[active]);
 const thread = useResource(load,active || '');
 const {reload} = thread;
 const [readError,setReadError] = useState();
 const authorized = thread.data?.consultationStatus === 'accepted' && thread.data?.permissions?.includes('message');
 const readable = ['accepted','completed'].includes(thread.data?.consultationStatus);
 const unread = thread.data?.unreadCount;
 useEffect(() => {
  if (!active || !readable || !unread) return;
  messageService.read(active).then(reload, setReadError);
 },[active,readable,unread,reload]);
 useEffect(() => active && authorized ? messageService.subscribe(active,reload) : undefined,[active,authorized,reload]);
 return <div className="stack"><PageHeader title="Messages">Conversations are available for authorized, accepted consultations.</PageHeader><div className="message-layout">
 <section className="panel stack"><h2>Conversations</h2><form onSubmit={event => {event.preventDefault();setSearch(new FormData(event.currentTarget).get('search'));}}><label className="field">Search conversations<input name="search" type="search" /></label><Button variant="outline" type="submit">Search</Button></form>
 <ResourceState state={inbox}>{data => {const chats=items(data).filter(row => ['accepted','completed'].includes(row.consultationStatus));return chats.length ? <ul className="threads">{chats.map(row => <li key={row.id}><button onClick={() => setActive(row.id)} aria-pressed={row.id === active}><strong>{row.participantName}</strong><span>{row.lastMessage}</span>{row.unreadCount > 0 && <span>{row.unreadCount} unread</span>}</button></li>)}</ul> : <Feedback title="No conversations">Accepted consultations will appear here when available.</Feedback>;}}</ResourceState></section>
 <section className="panel stack">{!active ? <Feedback title="Select a conversation">Choose an available conversation from the list.</Feedback> : <ResourceState state={thread}>{data => readable ? <><header><h2>{data.participantName}</h2><p>Consultation {format(data.consultationReference)}</p></header><ol className="message-history" aria-label="Message history">{items(data.messages).map(message => <li key={message.id}><strong>{message.senderName}</strong><p>{message.text}</p><time>{message.sentAt}</time>{message.readAt && <span> · Read {message.readAt}</span>}{items(message.attachments).map(attachment => <BusyAction key={attachment.id} onAction={async () => saveFile(await messageService.download(active,attachment.id),attachment.name)}>{'Download ' + attachment.name}</BusyAction>)}</li>)}</ol>{readError && <Feedback kind="error" title="Read receipt unavailable">{readError.message}</Feedback>}{authorized && <ActionForm key={active} label="Send" fields={[required('text','Message','textarea'),field('attachment','Attachment','file',{accept:data.uploadPolicy?.mimeTypes?.join(','),validate:files => !files?.length || Boolean(data.uploadPolicy?.mimeTypes?.includes(files[0].type) && files[0].size <= data.uploadPolicy.maxBytes) || 'This attachment does not meet the service upload policy.'})]} submit={values => messageService.send(active,formatPayload(values))} onSuccess={thread.reload} />}</> : <Feedback title="Messaging unavailable">The service has not authorized messaging for this consultation.</Feedback>}</ResourceState>}</section></div></div>;
}
const recordColumns = [['id','Medical Record ID'],['title','Record Title'],['type','Record Type'],['date','Date'],['consultationId','Related Consultation'],['doctorName','Related Doctor'],statusColumn('sharingStatus','Sharing Status')];
export function MedicalRecords() {
 const policy = useResource(medicalRecordService.uploadPolicy);
 const canUpload = Boolean(policy.data?.mimeTypes?.length && Number.isFinite(policy.data.maxBytes));
 const details = [required('title','Record Title'),required('type','Record Type'),required('date','Date','date'),field('consultationId','Related Consultation')];
 return <Collection title="Medical records" service={medicalRecordService} columns={recordColumns} createLabel="Upload record" canCreate={canUpload} toolbar={() => !policy.loading && !canUpload && <Feedback title="File uploads unavailable">The service has not provided the private file upload policy.</Feedback>} editFields={details} extraDetails={row => <p>Shared with {items(row.shares).map(share => share.doctorId).join(', ') || 'no doctors'}.</p>} createFields={[...details,required('file','Medical File','file',{accept:policy.data?.mimeTypes?.join(','),validate:files => !files?.length || canUpload && Array.from(files).every(file => policy.data.mimeTypes.includes(file.type) && file.size <= policy.data.maxBytes) || 'Select an approved file type within the upload size limit.'})]}
 actions={[{key:'archive',label:'Remove record'},{key:'download',label:'Download',run:async row => saveFile(await medicalRecordService.download(row.id),row.filename || 'medical-record')},{key:'sharing',label:'Manage sharing',fields:[required('doctorId','Doctor ID'),required('permission','Permission','select',{options:['Share','Revoke']}),required('consent','I confirm this change to sharing permissions','checkbox')]}]} />;
}
export function Notifications() {
 return <Collection title="Notifications" service={notificationService} columns={[[ 'title','Notification'],['type','Category'],['date','Date'],statusColumn()]} filters={[[ 'status','Notifications','text',['All','Unread']]]} toolbar={state => state.data?.permissions?.includes('readAll') && <BusyAction onAction={async () => {await notificationService.readAll();state.reload();}}>Mark All as Read</BusyAction>} actions={[{key:'read',label:'Mark as Read'}]} />;
}
