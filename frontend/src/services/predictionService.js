import { get, resource } from './api';
export const predictionService = {
  ...resource('/patient/predictions'),
  symptoms: signal => get('/public/symptoms', undefined, signal),
  availability: signal => get('/predictions/availability', undefined, signal),
};
