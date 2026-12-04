import { useState } from 'react';
import { PageHeader, ResourceState, Tabs, items } from '../../components/common/UI';
import { Collection, reason, statusColumn } from '../../components/tables/Collection';
import { field } from '../../components/forms/Form';
import { useResource } from '../../hooks/useResource';
import { doctorService } from '../../services/doctorService';
import { medicalRecordService } from '../../services/medicalRecordService';
import { saveFile } from '../../services/api';
import { required, consultationType, Schedule } from '../patient/Care';
const patientColumns = [['id','Patient ID'],['fullName','Patient Name'],['sharedHealthInformation','Shared Health Information'],['lastConsultation','Last Consultation'],['upcomingAppointment','Upcoming Appointment']];
const patientDetails = [...patientColumns,['sharedSymptoms','Shared Symptoms'],['sharedPredictions','Shared Prediction Results'],['sharedMedicalHistory','Shared Medical History'],['consultationHistory','Consultation History'],['appointmentHistory','Appointment History'],['notes','Doctor Medical Notes']];
export function DoctorPatients() {
 return <Collection title="My patients" description="Patients who have granted access appear here." service={doctorService.patients} columns={patientColumns} detailFields={patientDetails} />;
}
export function DoctorRecords() {
 return <Collection title="Patient health records" service={doctorService.records} columns={[[ 'id','Record ID'],['patientName','Patient'],['title','Record Title'],['date','Date'],statusColumn('sharingStatus','Sharing Status')]} detailFields={[[ 'title','Record Title'],['type','Record Type'],['patientName','Patient'],['consultationId','Consultation'],['description','Shared information']]} actions={[{key:'download',label:'Download record',run:async row => saveFile(await medicalRecordService.download(row.id),row.filename || 'medical-record') }]} />;
}
const availabilityFields = [required('date','Available Date','date'),field('weekday','Weekly Availability','select',{options:['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']}),required('startTime','Start Time','time'),required('endTime','End Time','time',{validate:(end,values) => !values.startTime || end > values.startTime || 'End time must be after start time.'}),required('appointmentDuration','Appointment Duration (minutes)','number',{min:1}),consultationType];
const availabilityColumns = [['date','Date'],['weekday','Weekly Availability'],['startTime','Start'],['endTime','End'],['appointmentDuration','Minutes'],['consultationType','Consultation Type'],statusColumn()];
const availabilityActions = [{key:'remove',label:'Remove Availability'},{key:'block',label:'Block Time Slot',fields:[reason]},{key:'unblock',label:'Unblock Time Slot'}];
const loadAvailability = signal => doctorService.availability.list({},signal);
export function Availability() {
 const [view,setView] = useState('Weekly Availability');
 const state = useResource(loadAvailability);
 return <div className="stack"><Tabs options={['Weekly Availability','Calendar View','Unavailable Dates']} value={view} onChange={setView} />
 {view === 'Calendar View' ? <><PageHeader title="Availability management" /><ResourceState state={state}>{data => <Schedule records={items(data)} label="Availability" />}</ResourceState></> : view === 'Unavailable Dates' ?
 <Collection title="Unavailable dates" service={doctorService.availability} columns={availabilityColumns} staticParams={unavailable} filters={[]} createLabel="Block date" createFields={[required('date','Unavailable Date','date'),reason]} actions={availabilityActions} /> :
 <Collection title="Availability management" service={doctorService.availability} columns={availabilityColumns} createLabel="Add Availability" createFields={availabilityFields} editFields={availabilityFields} actions={availabilityActions} />}</div>;
}
const unavailable = {status:'blocked'};
const noteFields = [required('patientId','Patient'),required('consultationId','Related Consultation'),required('assessmentDate','Assessment Date','date'),required('notes','Clinical Notes','textarea'),field('followUp','Follow-Up Recommendations','textarea')];
export function MedicalNotes() {
 return <Collection title="Medical notes" description="Doctor-authored notes are kept separate from AI-assisted assessment results." service={doctorService.notes} columns={[[ 'id','Note ID'],['patientName','Patient'],['consultationId','Consultation'],['assessmentDate','Assessment Date']]} detailFields={noteFields.map(d => [d.name,d.label])} createFields={noteFields} createLabel="Add medical note" editFields={noteFields} />;
}
