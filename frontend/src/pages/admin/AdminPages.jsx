import { ActionForm, field } from '../../components/forms/Form';
import { DataTable, Feedback, PageHeader, ResourceState, SummaryCard, items } from '../../components/common/UI';
import { Collection, RecordDetails, reason, statusColumn } from '../../components/tables/Collection';
import { MetricChart } from '../../components/charts/MetricChart';
import { useResource } from '../../hooks/useResource';
import { adminService } from '../../services/adminService';
import { datasetService } from '../../services/datasetService';
import { modelService } from '../../services/modelService';
import { verificationService } from '../../services/verificationService';
import { saveFile } from '../../services/api';
import { Documents } from '../doctor/Verification';
import { required } from '../patient/Care';
const summary = [['totalPatients','Total Patients'],['totalDoctors','Total Doctors'],['verifiedDoctors','Verified Doctors'],['pendingVerifications','Pending Doctor Verifications'],['totalPredictions','Total Predictions'],['totalConsultations','Total Consultation Requests'],['totalAppointments','Total Appointments'],['activeModelStatus','Active ML Model Status']];
const trends = [['patientRegistrations','Patient Registration Trends'],['doctorRegistrations','Doctor Registration Trends'],['consultations','Consultation Trends'],['verificationStatus','Verification Status Distribution'],['predictions','Prediction Activity']];
export function AdminDashboard() {
 const state = useResource(adminService.dashboard);
 return <div className="stack"><PageHeader title="Administration dashboard" /><ResourceState state={state}>{data => <><div className="summary-grid">{summary.map(([key,label]) => <SummaryCard key={key} label={label} value={data.summary?.[key]} />)}</div><div className="dashboard-grid">{trends.map(([key,title]) => <MetricChart key={key} title={title} data={data.charts?.[key]} trend={key !== 'verificationStatus'} />)}</div></>}</ResourceState></div>;
}
const action = (key,label,fields) => ({key,label,fields});
const patientColumns = [['id','Patient ID'],['fullName','Full Name'],['email','Email'],['mobile','Mobile Number'],['registeredAt','Registration Date'],statusColumn('accountStatus','Account Status')];
const doctorColumns = [['id','Doctor ID'],['fullName','Doctor Name'],['registrationNumber','Registration Number'],['specialization','Specialization'],['district','District'],statusColumn('verificationStatus','Verification Status'),statusColumn('accountStatus','Account Status')];
const verificationStatuses = ['Pending','Under Review','Additional Documents Required','Approved','Rejected','Suspended','Revoked'];
export function AdminPatients() { return <Collection title="Patient management" service={adminService.patients} columns={patientColumns} actions={[action('suspend','Suspend Account',[reason]),action('restore','Restore Account',[reason])]} />; }
export function AdminDoctors() { return <Collection title="Doctor management" service={adminService.doctors} columns={doctorColumns} filters={[[ 'search','Search','search'],['district','District'],['verificationStatus','Verification Status','text',verificationStatuses]]} actions={[action('suspend','Suspend Account',[reason]),action('restore','Restore Account',[reason])]} />; }
const decisions = [action('review','Start Review',[reason]),action('approve','Approve',[reason,required('evidence','Official credential-check evidence','textarea')]),action('reject','Reject',[reason]),action('request-documents','Request Additional Documents',[reason]),action('suspend','Suspend',[reason]),action('revoke','Revoke Verification',[reason])];
export function AdminVerification() {
 return <Collection title="Doctor verification" service={verificationService.review} columns={[[ 'id','Verification ID'],['doctorId','Doctor ID'],['fullName','Doctor Name'],['registrationNumber','Registration Number'],['authority','Registering Authority'],['submittedAt','Submitted Date'],statusColumn('verificationStatus','Verification Status')]} filters={[[ 'search','Search','search'],['status','Status','text',verificationStatuses],['date','Submitted Date','date'],['district','District'],['specialization','Specialization']]} actions={decisions} extraDetails={data => <div className="stack"><h3>Personal and professional information</h3><RecordDetails record={data} fields={[[ 'fullName','Full Name'],['email','Email'],['registrationNumber','Registration number'],['authority','Registering authority'],['qualifications','Educational Qualifications'],['clinicAddress','Clinic Address'],['officialVerification','Official Verification Details']]} /><h3>Uploaded documents</h3><Documents documents={items(data.documents)} /><h3>Previous verification decisions</h3><DataTable columns={[[ 'status','Decision'],['reason','Reason'],['date','Date'],['reviewer','Reviewer']]} rows={items(data.history)} /></div>} />;
}
const catalogFields = [required('name','Name'),field('description','Description','textarea')];
const diseaseFields = [...catalogFields,field('symptoms','Associated Symptoms'),field('clinicalReviewStatus','Clinical Review Status','select',{options:['Pending','Reviewed']})];
const symptomFields = [...catalogFields,field('associatedDiseases','Disease Associations')];
const catalog = {
 specializations:{title:'Specialization management',service:adminService.specializations,fields:catalogFields,label:'Specialization'},
 diseases:{title:'Disease management',service:adminService.diseases,fields:diseaseFields,label:'Disease'},
 symptoms:{title:'Symptom management',service:adminService.symptoms,fields:symptomFields,label:'Symptom'},
};
export function Catalog({type}) {
 const config = catalog[type];
 return <Collection title={config.title} service={config.service} description={type === 'diseases' ? 'Clinical information requires professional review before publication.' : undefined} columns={[[ 'name','Name'],['description','Description'],statusColumn(type === 'diseases' ? 'clinicalReviewStatus' : 'status')]} detailFields={config.fields.map(d => [d.name,d.label])} filters={[[ 'search','Search','search'],['status','Status','text',['Active','Archived']]]} createFields={config.fields} createLabel={'Add ' + config.label} editFields={config.fields} actions={[action('archive','Archive ' + config.label,[reason]),action('restore','Restore ' + config.label,[reason])]} />;
}
const datasetColumns = [['id','Dataset ID'],['name','Dataset'],['version','Version'],['uploadedAt','Uploaded'],statusColumn('validationStatus','Validation'),statusColumn('clinicalReviewStatus','Clinical Review')];
const csv = required('file','CSV Dataset','file',{accept:'.csv,text/csv',validate:files => !files?.length || files[0].name.toLowerCase().endsWith('.csv') || 'Select a CSV file.'});
const detailsColumns = pairs => pairs.map(([key,label]) => [key,label]);
export function Datasets() {
 return <Collection title="Dataset management" service={datasetService} columns={datasetColumns} createLabel="Upload Dataset" createFields={[required('name','Dataset Name'),csv]} actions={[action('validate','Validate Dataset'),action('version','Manage Dataset Version',[required('version','Version'),reason])]}
 extraDetails={data => <div className="stack"><h3>Column information</h3><DataTable columns={detailsColumns([['name','Column'],['type','Type'],['missing','Missing Values']])} rows={items(data.columns)} /><h3>Validation report</h3><RecordDetails record={data} fields={[[ 'duplicates','Duplicate Records'],['missingValues','Missing Value Summary'],['validationSummary','Validation Results'],['clinicalReviewStatus','Clinical Review Status']]} /><h3>Dataset preview</h3><DataTable columns={(data.preview?.columns || []).map(key => [key,key])} rows={items(data.preview?.rows)} /><h3>Version history</h3><DataTable columns={detailsColumns([['version','Version'],['date','Date'],['status','Status']])} rows={items(data.versions)} /></div>} />;
}
const modelColumns = [['name','Model Name'],['version','Version'],['datasetVersion','Dataset Version'],['trainingDate','Training Date'],statusColumn('trainingStatus','Training Status'),statusColumn('evaluationStatus','Evaluation Status'),statusColumn('deploymentStatus','Deployment Status'),['active','Active Model']];
export function Models() {
 const activate = {...action('activate','Activate Approved Model',[reason]),allowed:row => row.evaluationStatus === 'approved'};
 return <Collection title="ML model management" description="Random Forest, Support Vector Machine and Logistic Regression appear when the service publishes model records." service={modelService} columns={modelColumns} actions={[action('retrain','Request Retraining',[required('datasetVersion','Dataset Version'),reason]),action('review','Review Model',[reason]),activate]} extraDetails={data => <><h3>Training logs</h3><DataTable columns={[[ 'date','Date'],['message','Message'],['status','Status']]} rows={items(data.trainingLogs)} /></>} />;
}
const metrics = [['accuracy','Accuracy'],['precision','Precision'],['recall','Recall'],['f1','F1-score'],['macroF1','Macro F1-score'],['weightedF1','Weighted F1-score'],['balancedAccuracy','Balanced Accuracy'],['crossValidation','Cross-Validation Score'],['mcc','Matthews Correlation Coefficient'],['trainingTime','Training Time'],['predictionTime','Prediction Time']];
const comparisons = [['accuracy','Model Accuracy Comparison'],['precision','Precision Comparison'],['recall','Recall Comparison'],['f1','F1-score Comparison'],['crossValidation','Cross-Validation Comparison'],['trainingTime','Training Time Comparison'],['predictionTime','Inference Time Comparison']];
export function ModelPerformance() {
 const state = useResource(modelService.performance);
 return <div className="stack"><PageHeader title="Model performance">Metrics are available when evaluated artifacts are published by the API.</PageHeader><ResourceState state={state}>{data => <><DataTable columns={[[ 'name','Model'],...metrics]} rows={items(data.models)} /><div className="dashboard-grid">{comparisons.map(([key,title]) => <MetricChart key={key} title={title} data={data.charts?.[key]} />)}</div><section className="panel stack"><h2>Confusion matrices</h2>{items(data.confusionMatrices).length ? items(data.confusionMatrices).map(matrix => <div key={matrix.model}><h3>{matrix.model}</h3><DataTable columns={[[ 'actual','Actual'],...(matrix.labels || []).map(label => [label,label])]} rows={matrix.rows} /></div>) : <Feedback title="No confusion matrices">No evaluated values are available.</Feedback>}</section></>}</ResourceState></div>;
}
export function AdminConsultations() { return <Collection title="Consultation management" service={adminService.consultations} columns={[[ 'id','Consultation Reference'],['patientId','Patient ID'],['doctorId','Doctor ID'],['consultationType','Consultation Type'],['requestedAt','Request Date'],statusColumn()]} />; }
const reportTypes = ['Patient registrations','Doctor registrations','Doctor verification','Consultations','Appointments','Model performance'];
export function Reports() {
 const columns = [['name','Report'],['type','Type'],['date','Date'],statusColumn()];
 return <Collection title="Reports and analytics" service={adminService.reports} columns={columns} filters={[[ 'type','Report Type','text',reportTypes],['from','Start Date','date'],['to','End Date','date']]} toolbar={state => state.data?.permissions?.includes('export') && <div className="panel"><h2>Export report</h2><ActionForm fields={[required('type','Report Type','select',{options:reportTypes}),field('from','Start Date','date'),field('to','End Date','date',{validate:(value,values) => !value || !values.from || value >= values.from || 'End date must follow start date.'})]} label="Export report" submit={async values => saveFile(await adminService.export(values),'ayurgenix-report.csv')} /></div>} />;
}
export function AuditLogs() { return <Collection title="Audit logs" service={adminService.audit} columns={[[ 'id','Log ID'],['userReference','User Reference'],['role','User Role'],['action','Action'],['resource','Resource'],['date','Date and Time'],statusColumn('result','Result')]} filters={[[ 'search','Search','search'],['role','User Role','text',['patient','doctor','admin']],['action','Action'],['date','Date','date']]} />; }

export function Enquiries() {
 const columns = [['id','Enquiry ID'],['fullName','Name'],['email','Email'],['subject','Subject'],['date','Date'],statusColumn()];
 return <Collection title="Contact enquiries" service={adminService.enquiries} columns={columns} detailFields={[...columns,['message','Message']]} editFields={[required('status','Status','select',{options:['new','in review','resolved']})]} />;
}
