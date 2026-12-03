import { get, id, resource, download } from './api';
export const medicalRecordService = {
  ...resource('/medical-records'),
  download: key => download('/medical-records/' + id(key) + '/download'),
  uploadPolicy: signal => get('/medical-records/upload-policy', undefined, signal),
};
