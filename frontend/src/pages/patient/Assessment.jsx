import { useCallback } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Button, DataTable, Feedback, PageHeader, ResourceState, items } from '../../components/common/UI';
import { Wizard, field } from '../../components/forms/Form';
import { Collection, RecordDetails, statusColumn } from '../../components/tables/Collection';
import { useResource } from '../../hooks/useResource';
import { disclaimer } from '../../constants/publicContent';
import { predictionService } from '../../services/predictionService';
import { gender } from '../auth/AuthPages';
const text = (name,label) => field(name,label,'textarea');
export function assessmentPayload(values) {
 const {mainSymptoms,additionalSymptoms,pregnancyStatus,consent,...context} = values;
 return { modelInput:{Symptoms:[mainSymptoms,additionalSymptoms].map(value => value?.trim()).filter(Boolean).join('; ')}, safetyScreening:{pregnancyStatus}, context, ...(consent === true ? {consent} : {}) };
}
export function Assessment() {
 const navigate = useNavigate();
 const catalog = useResource(predictionService.symptoms);
 const availability = useResource(predictionService.availability);
 const suggestions = items(catalog.data).map(value => typeof value === 'string' ? value : value.name).filter(Boolean);
 const steps = [
 {title:'Personal information',fields:[field('age','Age','number',{required:true,min:0,max:130,validate:value => Number.isInteger(Number(value)) || 'Enter an age in whole years.'}),field('gender','Gender','select',{required:true,options:gender}),field('pregnancyStatus','Pregnancy Status','select',{required:true,options:['Pregnant','Not Pregnant','Unsure','Not Applicable']})]},
 {title:'Symptoms',fields:[field('mainSymptoms','Main Symptoms','text',{required:true,suggestions,help:'Search for a symptom or type a description if it is not listed.'}),text('additionalSymptoms','Additional Symptoms'),field('severity','Symptom Severity','select',{options:['Mild','Moderate','Severe','Unsure']}),field('duration','Symptom Duration')]},
 {title:'Medical information',fields:[text('existingDiseases','Existing Diseases'),text('medicalHistory','Medical History'),text('currentMedications','Current Medications'),text('allergies','Allergies'),text('familyHistory','Family History')]},
 {title:'Lifestyle information',fields:[field('sleep','Sleep Patterns'),field('stress','Stress Levels'),field('activity','Physical Activity'),field('diet','Dietary Habits'),field('occupation','Occupation'),text('lifestyle','Lifestyle Information')]},
 {title:'Additional information',fields:[text('environment','Environmental Factors'),text('seasonal','Seasonal Changes'),text('other','Other Concerns'),field('consent','I consent to saving this assessment and processing the submitted symptoms','checkbox',{required:true})]},
 ];
 return <div className="stack"><PageHeader title="AI health assessment">Describe your symptoms and review your answers before submission.</PageHeader><Feedback title="Medical disclaimer">{disclaimer}</Feedback>{availability.data?.available === false && <Feedback title="Prediction unavailable">{availability.data.reason} You can save your assessment to your history.</Feedback>}<div className="panel"><Wizard steps={steps} label={availability.data?.available === false ? 'Save assessment' : 'Predict'} pendingLabel="Waiting for the assessment service…" submit={async values => {
   const data = await predictionService.create(assessmentPayload(values));
   if (data?.emergencyWarning && data.id == null) throw new Error('Urgent safety warning: ' + data.emergencyWarning);
   if (data?.id == null) throw new Error(predictionMessage(data?.status));
   navigate('/patient/predictions/' + encodeURIComponent(data.id));
 }} /></div></div>;
}
const messages = {
 model_unavailable:'The prediction model is unavailable.', invalid_input:'Review your symptom description and try again.', insufficient_evidence:'The service found insufficient evidence to suggest a condition.', unsupported_symptoms:'The submitted symptoms are outside the supported scope.', low_confidence:'The service could not make a reliable suggestion.', conflicting_results:'The models returned conflicting results.', processing:'The service is still processing the assessment.',
};
const predictionMessage = status => messages[status] || 'No assessment result is available.';
const predictionColumns = [['id','Prediction ID'],['assessmentDate','Assessment Date'],['symptoms','Main Symptoms'],statusColumn('status','Result Status'),['possibleCondition','Possible Condition']];
const predFilters = [['search','Search','search'],['date','Assessment date','date'],['status','Result status','text',Object.keys(messages)]];
export function PredictionHistory() { return <Collection title="Prediction history" service={predictionService} columns={predictionColumns} filters={predFilters} extraDetails={row => <Button to={'/patient/predictions/' + encodeURIComponent(row.id)}>View full assessment</Button>} />; }
export function PredictionResult() {
 const {predictionId} = useParams();
 const load = useCallback(signal => predictionService.detail(predictionId,signal),[predictionId]);
 const state = useResource(load,predictionId);
 return <div className="stack"><PageHeader title="Assessment result" /><ResourceState state={state}>{data => <div className="stack">
 {data.emergencyWarning && <Feedback kind="error" title="Urgent safety warning">{data.emergencyWarning}</Feedback>}
 <Feedback title="Medical disclaimer">{disclaimer}</Feedback>
 {messages[data.status] && <Feedback title="Assessment status">{predictionMessage(data.status)}</Feedback>}
 {data.status === 'processing' && <Button variant="outline" onClick={state.reload}>Check status</Button>}
 <section className="panel stack"><h2>AI-assisted assessment</h2><RecordDetails record={data} fields={[[ 'id','Prediction Reference'],['assessmentDate','Assessment Date'],['symptoms','Patient-Submitted Symptoms'],['possibleConditions','Possible Health Conditions'],['modelAgreement','Model Agreement']]} />
 <h3>Model comparison</h3><DataTable columns={[[ 'model','Model'],['outcome','Returned result']]} rows={items(data.modelResults)} /></section>
 <section className="panel stack"><h2>Dataset knowledge base</h2><RecordDetails record={data.knowledgeBase || {}} fields={[[ 'relatedSymptoms','Related Symptoms'],['doshas','Associated Doshas'],['prakriti','Prakriti Information'],['investigations','General Investigation Information']]} /></section>
 <section className="panel stack"><h2>Doctor-reviewed information</h2><RecordDetails record={data.reviewedGuidance || {}} fields={[[ 'lifestyle','Lifestyle Guidance'],['diet','Dietary Guidance'],['prevention','Prevention Information'],['specialization','Recommended Doctor Specialization']]} /></section></div>}</ResourceState>
 <div className="actions"><Button to="/patient/doctors">Find a Suitable Doctor</Button><Button variant="outline" to="/patient/predictions">View Prediction History</Button><Button variant="outline" to="/patient/health-assessment">Start New Assessment</Button></div></div>;
}
