import { useCallback, useState } from 'react';
import { useParams } from 'react-router-dom';
import { doctorService } from '../../services/doctorService';
import { safeExternalUrl } from '../../services/api';
import { useResource } from '../../hooks/useResource';
import { Badge, Button, DataTable, Feedback, PageHeader, Pagination, ResourceState, Tabs, format, items } from '../../components/common/UI';
const filterFields = [['search','Doctor name'],['specialization','Specialization'],['district','District'],['city','City'],['language','Language'],['availability','Availability'],['consultationFee','Maximum consultation fee']];
const verified = doctor => doctor.verified === true || doctor.verificationStatus === 'approved';
export function DoctorCards({ doctors, patient = false }) {
  const available = doctors.filter(verified);
  if (!available.length) return <Feedback title="No verified doctors available">Try another search or check again later.</Feedback>;
  return <div className="doctor-grid">{available.map(doctor => <article className="panel stack" key={doctor.id}>
    {safeExternalUrl(doctor.photoUrl) && <img className="doctor-photo" src={safeExternalUrl(doctor.photoUrl)} alt={doctor.fullName} loading="lazy" width="320" height="240" />}
    <div><Badge>Verified</Badge><h3>{doctor.fullName}</h3><p>{format(doctor.specialization)}</p></div>
    <DoctorFacts doctor={doctor} />
    {doctor.recommendationExplanation && <p>{doctor.recommendationExplanation}</p>}
    <div className="actions"><Button variant="outline" to={(patient ? '/patient/doctors/' : '/doctors/') + encodeURIComponent(doctor.id)}>View Profile</Button>{patient && <Button to={'/patient/consultations/new?doctorId=' + encodeURIComponent(doctor.id)}>Request Consultation</Button>}</div>
  </article>)}</div>;
}
function DoctorFacts({ doctor }) {
  return <dl className="details">{[['qualifications','Qualifications'],['experience','Experience'],['district','District'],['city','City'],['languages','Languages'],['consultationType','Consultation type'],['consultationFee','Consultation fee'],['availability','Availability']].map(([key,label]) => <div key={key}><dt>{label}</dt><dd>{Array.isArray(doctor[key]) && key === 'qualifications' ? doctor[key].map(item => typeof item === 'object' ? item.degree : item).join(', ') || '—' : format(doctor[key])}</dd></div>)}</dl>;
}
export function DoctorDirectory({ patient = false, compact = false }) {
 const [view,setView] = useState(patient ? 'Recommended Doctors' : 'All Verified Doctors');
 const [page,setPage] = useState(1);
 const [filters,setFilters] = useState({});
 const load = useCallback(signal => (view === 'Recommended Doctors' ? doctorService.recommendations : doctorService.directory)({ ...filters, page, ...(compact ? { limit: 3 } : {}) }, signal),[filters,page,view,compact]);
 const state = useResource(load, JSON.stringify([filters,page,view]));
 return <div className="stack">{patient && <><Tabs options={['Recommended Doctors','All Verified Doctors']} value={view} onChange={value => {setView(value);setPage(1);}} /><p>Recommendations may consider specialization, availability, location, experience, language and consultation preferences.</p></>}
 {!compact && <form className="panel stack" onSubmit={event => {event.preventDefault();setPage(1);setFilters(Object.fromEntries(new FormData(event.currentTarget)));}} onReset={() => {setFilters({});setPage(1);}}>
 <div className="form-grid">{filterFields.map(([key,label]) => <label key={key} className="field">{label}<input name={key} type={key === 'consultationFee' ? 'number' : key === 'search' ? 'search' : 'text'} min={key === 'consultationFee' ? 0 : undefined} /></label>)}<label className="field">Consultation type<select name="consultationType"><option value="">Any</option><option>Online</option><option>Physical</option></select></label><label className="field">Sort by<select name="sort"><option value="">Default</option><option value="name">Name</option><option value="fee">Consultation fee</option><option value="experience">Experience</option></select></label></div>
 <div className="actions"><Button type="submit">Search doctors</Button><Button type="reset" variant="outline">Clear Filters</Button></div></form>}
 <ResourceState state={state}>{data => <><DoctorCards doctors={items(data)} patient={patient} />{!compact && <Pagination page={page} pages={data.totalPages} onChange={setPage} />}</>}</ResourceState></div>;
}
export function FindDoctors({patient = false}) { return <section className={patient ? undefined : 'wrap section'}><PageHeader title="Find doctors">Browse verified Ayurvedic practitioners.</PageHeader><DoctorDirectory patient={patient} /></section>; }
export function DoctorProfile({patient = false}) {
 const {doctorId} = useParams();
 const load = useCallback(signal => doctorService.publicProfile(doctorId,signal),[doctorId]);
 const state = useResource(load, doctorId);
 return <section className={patient ? undefined : 'wrap section'}><PageHeader title="Doctor profile" /><ResourceState state={state}>{doctor => verified(doctor) ? <><DoctorCards doctors={[doctor]} patient={false} /><section className="panel stack"><h2>Professional registration</h2><p>{format(doctor.registrationNumber)} · {format(doctor.registeringAuthority)}</p><p>{format(doctor.clinicAddress)}</p><Button to={patient ? '/patient/consultations/new?doctorId=' + encodeURIComponent(doctorId) : '/login'}>{patient ? 'Request Consultation' : 'Login to request a consultation'}</Button></section><ProfileSchedule doctorId={doctorId} /></> : <Feedback title="Profile unavailable">This profile is unavailable in the verified directory.</Feedback>}</ResourceState></section>;
}
function ProfileSchedule({doctorId}) {
 const load = useCallback(signal => doctorService.publicAvailability(doctorId,signal),[doctorId]);
 const state = useResource(load,doctorId);
 return <section className="panel stack"><h2>Availability</h2><p>Times are shown in Asia/Colombo. Appointment requests are subject to confirmation.</p><ResourceState state={state}>{data => <DataTable rows={items(data)} columns={[[ 'date','Date'],['weekday','Weekday'],['startTime','From'],['endTime','Until'],['consultationType','Consultation Type']]} />}</ResourceState></section>;
}
