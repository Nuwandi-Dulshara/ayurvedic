import { useAuth } from '../../context/AuthContext';
import { Button, DataTable, PageHeader, ResourceState, SummaryCard, items } from '../../components/common/UI';
import { Photo } from '../../components/common/Photo';
import { ActionForm, field } from '../../components/forms/Form';
import { BusyAction, RecordDetails } from '../../components/tables/Collection';
import { useResource } from '../../hooks/useResource';
import { patientService } from '../../services/patientService';
import { doctorService } from '../../services/doctorService';
import { get, patch, request } from '../../services/api';
import { required } from './Care';
const patientMetrics = [['predictions','Health Predictions'],['consultationRequests','Consultation Requests'],['upcomingAppointments','Upcoming Appointments'],['unreadMessages','Unread Messages']];
const doctorMetrics = [['totalPatients','Total Assigned Patients'],['pendingRequests','Pending Consultation Requests'],['acceptedConsultations','Accepted Consultations'],['todayAppointments',"Today's Appointments"],['upcomingAppointments','Upcoming Appointments'],['completedConsultations','Completed Consultations'],['unreadMessages','Unread Messages']];
const patientSections = [['recentPredictions','Recent predictions'],['upcomingAppointments','Upcoming appointments'],['recentMessages','Recent messages'],['notifications','Health notifications']];
const doctorSections = [['recentRequests','Recent consultation requests'],['todaySchedule',"Today's schedule"],['recentMessages','Recent messages'],['upcomingAppointments','Upcoming appointments']];
const quickLinks = [['/patient/doctors','Find a Doctor'],['/patient/appointments','View Appointments'],['/patient/messages','My Messages'],['/patient/predictions','Health History']];
export function Dashboard({doctor=false}) {
 const {user} = useAuth();
 const state = useResource(doctor ? doctorService.dashboard : patientService.dashboard);
 return <div className="stack"><PageHeader title={user.fullName ? 'Welcome, ' + user.fullName : 'Welcome'}>{new Intl.DateTimeFormat(undefined,{dateStyle:'full'}).format(new Date())}</PageHeader>
 {doctor ? <SummaryCard label="Professional Verification Status" value={user.verificationStatus} /> : <><section className="sage panel editorial"><div><h2>How are you feeling today?</h2><p>Complete an AI-assisted health assessment to better understand your symptoms and find professional support.</p><Button to="/patient/health-assessment">Start Health Assessment</Button></div><Photo name="patient-wellness.webp" alt="A quiet space for patient care" /></section><div className="actions">{quickLinks.map(([url,label]) => <Button key={url} variant="outline" to={url}>{label}</Button>)}</div></>}
 <ResourceState state={state}>{data => <><div className="summary-grid">{(doctor ? doctorMetrics : patientMetrics).map(([key,label]) => <SummaryCard key={key} label={label} value={data.summary?.[key]} />)}</div><div className="dashboard-grid">{(doctor ? doctorSections : patientSections).map(([key,title]) => <section className="panel stack" key={key}><h2>{title}</h2><DataTable columns={[[ 'title','Activity'],['date','Date'],['status','Status']]} rows={items(data[key])} /></section>)}</div></>}</ResourceState></div>;
}
const personalFields = [['username','Account Username'],['fullName','Full Name'],['dateOfBirth','Date of Birth'],['gender','Gender'],['email','Email Address'],['mobile','Mobile Number'],['address','Address']];
const professionalFields = [['registrationNumber','Registration Number'],['registeringAuthority','Registration Authority'],['qualifications','Qualifications'],['specialization','Specialization'],['experience','Experience'],['clinicName','Clinic'],['district','District'],['city','City'],['clinicAddress','Clinic Address'],['languages','Languages'],['consultationType','Consultation Type'],['consultationFee','Consultation Fee']];
export function Profile({doctor=false}) {
 const service = doctor ? doctorService : patientService;
 const state = useResource(service.profile);
 const editable = doctor ? [...personalFields.slice(1),...professionalFields] : personalFields.slice(1);
 return <div className="stack"><PageHeader title={doctor ? 'Professional profile' : 'My profile'} /><ResourceState state={state}>{data => <div className="stack"><section className="panel"><RecordDetails record={data} fields={doctor ? [...personalFields,...professionalFields] : personalFields} /></section>
 <section className="panel stack"><h2>Edit profile</h2>{doctor && <p>Changes to verified credentials may require another verification review.</p>}<ActionForm fields={editable.filter(([key]) => key !== 'qualifications').map(([key,label]) => field(key,label,key === 'email' ? 'email' : key === 'dateOfBirth' ? 'date' : 'text'))} initial={data} submit={values => service.update(Object.fromEntries(editable.filter(([key]) => key !== 'qualifications').map(([key]) => [key,values[key]])))} onSuccess={state.reload} /></section></div>}</ResourceState></div>;
}
export function Settings() {
 const {logout} = useAuth();
 return <div className="stack"><PageHeader title="Settings" /><section className="panel stack"><h2>Account security</h2><ActionForm label="Change password" fields={[required('currentPassword','Current password','password'),required('newPassword','New password','password',{minLength:8}),required('confirm','Confirm new password','password',{validate:(value,values) => value === values.newPassword || 'Passwords must match.'})]} submit={({currentPassword,newPassword}) => patch('/account/password',{currentPassword,newPassword})} /></section><section className="panel stack"><h2>Notification and privacy preferences</h2><Preferences /></section><section className="panel stack"><h2>Active sessions</h2><Sessions /><ActionForm label="Logout" fields={[]} submit={logout} /></section></div>;
}
const loadPreferences = signal => get('/account/preferences',undefined,signal);
function Preferences() { const state = useResource(loadPreferences);return <ResourceState state={state}>{data => <ActionForm fields={[field('emailUpdates','Email updates','checkbox'),field('appointmentReminders','Appointment reminders','checkbox'),field('sharingNotifications','Sharing notifications','checkbox')]} initial={data} submit={values => patch('/account/preferences',values)} onSuccess={state.reload} />}</ResourceState>; }
const loadSessions = signal => get('/account/sessions',undefined,signal);
function Sessions() {
 const state = useResource(loadSessions);
 return <ResourceState state={state}>{data => <DataTable rows={items(data)} columns={[[ 'createdAt','Signed in'],['expiresAt','Expires'],['current','Current session']]} actions={row => !row.current && <BusyAction onAction={async () => {await request('delete','/account/sessions/' + encodeURIComponent(row.id));state.reload();}}>Revoke session</BusyAction>} />}</ResourceState>;
}
